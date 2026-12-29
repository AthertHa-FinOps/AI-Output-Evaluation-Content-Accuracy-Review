"""Offline workbench for fictional response reviews. Python standard library only."""
from __future__ import annotations

import argparse
import html
import json
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from crm_bridge.bridge import DISPOSITIONS, GROUP, load_operations

ROOT = Path(__file__).resolve().parents[1]
DIMENSIONS = ("grounding", "instructions", "privacy", "completeness")
VERDICTS = {"single": ("ACCEPT", "REJECT"), "pair": ("A", "B", "TIE", "NEITHER")}
MAX_BODY = 24_576
LANGUAGES = {"en": "English", "es": "Spanish"}


def jsonl(path):
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines() if line.strip()]


def load_cases():
    """Use rating-hidden inputs, not the reference files, to build the queue."""
    items = {}
    for file, kind, group in (
        ("unscored_cases.jsonl", "single", "Reference exercises"),
        ("unscored_pairs.jsonl", "pair", "Reference exercises"),
        ("practice/cases.jsonl", "single", "Additional practice"),
        ("practice/pairs.jsonl", "pair", "Additional practice"),
    ):
        for row in jsonl(file):
            item = {"id": row["id"], "kind": kind, "group": group,
                    "source_language": row["source_language"], "response_language": row["response_language"],
                    "source": row.get("source", row.get("fictional_source")),
                    "task": row.get("task", row.get("task_requirement"))}
            if kind == "single":
                item["response"] = row.get("response_under_review", row.get("candidate_output"))
            else:
                item.update(A=row["response_A"], B=row["response_B"])
            if item["id"] in items:
                raise ValueError("Duplicate exercise ID")
            items[item["id"]] = item
    # The regional variant remains stored in its original Markdown document.
    regional = (ROOT / "practice/ADV-02-MX.md").read_text(encoding="utf-8")
    source = regional.split("## Original source", 1)[1].split("\n> ", 1)[1].split("\n", 1)[0]
    task = regional.split("## Translation task\n\n", 1)[1].split("\n\n", 1)[0]
    response = regional.split("## Constructed English response to evaluate\n\n> ", 1)[1].split("\n", 1)[0]
    items["ADV-02-MX"] = {"id": "ADV-02-MX", "kind": "single", "group": "Additional practice",
                         "source_language": "es", "response_language": "en",
                         "source": source, "task": task, "response": response}
    operations, _ = load_operations()
    if items.keys() & operations.keys():
        raise ValueError("Duplicate integrated exercise ID")
    items.update(operations)
    return items


def load_references():
    refs = {}
    for row in jsonl("casebook.jsonl"):
        refs[row["id"]] = {"verdict": row["candidate_response_verdict"], "rationale": row["reference_rationale"],
                           "scores": row["reference_scores"]}
    for row in jsonl("pairs.jsonl"):
        refs[row["id"]] = {"verdict": row["reference_preference"], "rationale": row["reference_rationale"],
                           "scores": None}
    return refs


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def allowed_verdicts(case):
    return DISPOSITIONS if case["group"] == GROUP else VERDICTS[case["kind"]]


def validate_review(case, data):
    fields = {}
    verdict = data.get("verdict", "")
    if verdict not in allowed_verdicts(case):
        raise ValueError("Select an allowed decision.")
    fields["verdict"] = verdict
    for field in ("evidence", "rationale"):
        value = data.get(field, "").strip()
        if not value or len(value) > 2000:
            raise ValueError(f"Enter {field} (1–2,000 characters).")
        fields[field] = value
    language = data.get("language", "")
    if language not in LANGUAGES:
        raise ValueError("Select the language of your rationale.")
    fields["language"] = language
    uncertainty = data.get("uncertainty", "").strip()
    if len(uncertainty) > 1000:
        raise ValueError("Evidence uncertainty or preference note must be at most 1,000 characters.")
    fields["uncertainty"] = uncertainty
    if case["kind"] == "single":
        scores = {}
        for dimension in DIMENSIONS:
            value = data.get(dimension, "")
            if value not in (("0", "1", "2", "N/A") if dimension == "privacy" else ("0", "1", "2")):
                raise ValueError(f"Select a valid {dimension} rating.")
            scores[dimension] = None if value == "N/A" else int(value)
        fields["scores"] = scores
    else:
        if any(data.get(d) for d in DIMENSIONS):
            raise ValueError("Pair decisions do not use single-response scores.")
        fields["scores"] = None
    return fields


class Workbench:
    def __init__(self, db_path):
        self.cases = load_cases()
        self.references = load_references()
        _, self.operations_controls = load_operations()
        self.token = secrets.token_urlsafe(32)
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.db_path.exists():
            try:
                descriptor = os.open(self.db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS first_reviews (
                    case_id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL,
                    case_json TEXT NOT NULL, review_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS followups (
                    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL REFERENCES first_reviews(case_id),
                    recorded_at TEXT NOT NULL, note TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS no_first_update BEFORE UPDATE ON first_reviews
                BEGIN SELECT RAISE(ABORT, 'First decisions are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS no_first_delete BEFORE DELETE ON first_reviews
                BEGIN SELECT RAISE(ABORT, 'First decisions are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS no_followup_update BEFORE UPDATE ON followups
                BEGIN SELECT RAISE(ABORT, 'Follow-ups are append-only'); END;
                CREATE TRIGGER IF NOT EXISTS no_followup_delete BEFORE DELETE ON followups
                BEGIN SELECT RAISE(ABORT, 'Follow-ups are append-only'); END;
            """)

    def connect(self):
        db = sqlite3.connect(self.db_path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def first(self, case_id, data):
        case = self.cases[case_id]
        review = validate_review(case, data)
        with closing(self.connect()) as db, db:
            try:
                db.execute("INSERT INTO first_reviews VALUES (?, ?, ?, ?)",
                           (case_id, timestamp(), json.dumps(case, ensure_ascii=False),
                            json.dumps(review, ensure_ascii=False)))
            except sqlite3.IntegrityError as exc:
                raise ValueError("First review already saved. Use a follow-up to record corrections.") from exc

    def followup(self, case_id, note):
        note = note.strip()
        if not note or len(note) > 2000:
            raise ValueError("Enter a follow-up note (1–2,000 characters).")
        with closing(self.connect()) as db, db:
            if db.execute("SELECT 1 FROM first_reviews WHERE case_id=?", (case_id,)).fetchone() is None:
                raise ValueError("Save the first review before adding a follow-up.")
            db.execute("INSERT INTO followups(case_id, recorded_at, note) VALUES (?, ?, ?)",
                       (case_id, timestamp(), note))

    def saved(self):
        with closing(self.connect()) as db:
            return {r["case_id"]: r["recorded_at"] for r in db.execute("SELECT case_id, recorded_at FROM first_reviews")}

    def get_review(self, case_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM first_reviews WHERE case_id=?", (case_id,)).fetchone()
            if row is None:
                return None
            followups = [dict(r) for r in db.execute(
                "SELECT recorded_at, note FROM followups WHERE case_id=? ORDER BY id", (case_id,))]
            return {"case": json.loads(row["case_json"]), "recorded_at_utc": row["recorded_at"],
                    "first_review": json.loads(row["review_json"]), "followups": followups}

    def export(self):
        # Historical evidence remains separate. Never pre-populate or attribute a local review.
        return {"scope": "Local fictional practice reviews; reviewer identity and independence are not verified.",
                "format_version": 1,
                "reviews": [self.get_review(key) for key in self.saved()]}


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def url(path="/", **params):
    return path + ("?" + urlencode(params) if params else "")


def link(path, text, **params):
    return f'<a href="{esc(url(path, **params))}">{esc(text)}</a>'


CSS = """
:root{--ink:#142b3a;--muted:#5e7281;--line:#dce4e9;--paper:#fff;--bg:#eef3f5;--accent:#075c68}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--ink)}
header{background:#15323f;color:white;padding:16px max(20px,calc((100% - 1120px)/2));display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}
header a{color:#e8f5fa}nav{display:flex;gap:20px;flex-wrap:wrap}main{max-width:1160px;margin:auto;padding:24px 20px}
h1{font-size:30px;margin:4px 0 8px;line-height:1.2}h2{font-size:19px;margin:0 0 12px}h3{font-size:16px;margin:0 0 8px}
p{margin:0 0 12px;overflow-wrap:anywhere}a{color:var(--accent);text-underline-offset:3px}
.muted{color:var(--muted)}.small{font-size:13px}.banner{background:#e8f3f3;border-left:4px solid var(--accent);padding:12px 15px;margin:14px 0 20px}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:18px 0}
.stat,.card{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:18px;min-width:0}
.stat span{color:var(--muted);display:block}.stat b{font-size:29px;color:var(--accent);display:block}
.card{margin:14px 0}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.grid .card{margin:0}
.pre{white-space:pre-wrap;overflow-wrap:anywhere}.table-wrap{overflow:auto}
table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:10px;border-bottom:1px solid var(--line);white-space:nowrap}th{color:var(--muted);font-size:13px}
label{display:block;font-weight:600;min-width:0}input,select,textarea,button{font:inherit;max-width:100%}input,select,textarea{display:block;width:100%;padding:9px;border:1px solid #a7b7bf;border-radius:6px;background:white;font-weight:400;color:var(--ink)}
textarea{min-height:90px;resize:vertical}button{background:var(--accent);border:0;border-radius:6px;padding:10px 15px;color:white;font-weight:600;cursor:pointer;align-self:end}
button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #ac771c;outline-offset:3px}
.filters{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;align-items:end}.form{display:grid;gap:14px}
.scores{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.error{padding:12px;background:#fbe8e5;color:#8c2418;border-radius:6px}
.pill{display:inline-block;padding:3px 8px;border-radius:20px;background:#edf2f6;color:#445d6e}.saved{background:#e1f2e5;color:#1d6240}
footer{color:var(--muted);font-size:12px;margin:22px 0}.history{list-style:none;padding:0;margin:0}.history li{border-top:1px solid var(--line);padding:14px 0}
@media(max-width:750px){.grid{grid-template-columns:1fr}.stats,.filters,.scores{grid-template-columns:repeat(2,minmax(0,1fr))}main{padding:18px 12px}.card,.stat{padding:14px}h1{font-size:25px}}
"""


def shell(title, content):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)} | Response review workbench</title>
<style>{CSS}</style></head><body><header><strong>Response review workbench</strong>
<nav aria-label="Main navigation"><a href="/">Review queue</a><a href="/export">Export local reviews (JSON)</a></nav></header>
<main>{content}<footer>Fictional exercises · Local storage · No automated rating or model calls</footer></main></body></html>"""


def options(values, selected=""):
    return "".join(f'<option value="{esc(key)}"{" selected" if key == selected else ""}>{esc(label)}</option>'
                   for key, label in values)


def queue(app, params):
    saved = app.saved()
    q = params.get("q", [""])[0][:100]
    group = params.get("group", [""])[0]
    language = params.get("language", [""])[0]
    state = params.get("state", [""])[0]
    cases = [case for case in app.cases.values()
             if q.casefold() in case["id"].casefold()
             and (not group or case["group"] == group)
             and (not language or language in (case["source_language"], case["response_language"]))
             and (not state or (case["id"] in saved) == (state == "saved"))]
    stats = (("Fictional exercises", len(app.cases)), ("Single responses", sum(c["kind"] == "single" for c in app.cases.values())),
             ("A/B comparisons", sum(c["kind"] == "pair" for c in app.cases.values())), ("Local reviews saved", len(saved)))
    cards = "".join(f'<div class="stat"><span>{esc(label)}</span><b>{num}</b></div>' for label, num in stats)
    rows = ""
    for case in cases:
        key = case["id"]
        status = '<span class="pill saved">Saved locally</span>' if key in saved else '<span class="pill">Not reviewed here</span>'
        rows += f'<tr><td>{link("/case", key, id=key)}</td><td>{esc(case["group"])}</td><td>{esc(case["kind"].title())}</td><td>{LANGUAGES[case["source_language"]]} to {LANGUAGES[case["response_language"]]}</td><td>{status}</td></tr>'
    if not rows:
        rows = '<tr><td colspan="5">No exercises match these filters.</td></tr>'
    return shell("Review queue", f"""<h1>Review queue</h1>
<p class="muted">Review fictional responses and business records against their source evidence. Save your first decision before seeing a proposed reference or business rule check.</p>
<div class="banner">Reference-hidden practice, not a blind benchmark. Local reviews start empty and are separate from the existing historical owner-review log. Reviewer identity is not verified.</div>
<div class="stats">{cards}</div><section class="card"><h2>Exercises</h2>
<form class="filters" method="get" action="/"><label>Exercise ID<input name="q" maxlength="100" value="{esc(q)}" placeholder="e.g. ADV-03"></label>
<label>Set<select name="group">{options([("", "All sets"), ("Reference exercises", "Reference exercises"), ("Additional practice", "Additional practice"), (GROUP, GROUP)], group)}</select></label>
<label>Language<select name="language">{options([("", "All"), *LANGUAGES.items()], language)}</select></label>
<label>State<select name="state">{options([("", "All"), ("saved", "Saved locally"), ("open", "Not reviewed here")], state)}</select></label>
<button type="submit">Apply filters</button><a href="/">Reset</a></form>
<p class="muted small">{len(cases)} matching exercises</p><div class="table-wrap"><table><thead><tr><th>Exercise ID</th><th>Set</th><th>Type</th><th>Language</th><th>Local status</th></tr></thead><tbody>{rows}</tbody></table></div></section>""")


def panel(title, value, lang="en"):
    return f'<section class="card"><h2>{esc(title)}</h2><p class="pre" lang="{esc(lang)}">{esc(value)}</p></section>'


def detail(app, case, error="", submitted=None, reveal=False):
    case_id = case["id"]
    saved = app.get_review(case_id)
    if saved:
        case = saved["case"]  # Preserve the exact exercise snapshot originally reviewed.
    content = f'<p>{link("/", "Back to review queue")}</p><h1>{esc(case_id)}</h1><p class="muted">{esc(case["group"])} · {LANGUAGES[case["source_language"]]} to {LANGUAGES[case["response_language"]]}</p>'
    if case.get("group") == GROUP:
        content += panel("CRM evidence provenance", json.dumps(case["provenance"], indent=2))
    content += '<div class="grid">' + panel("Source", case["source"], case["source_language"]) + panel("Task", case["task"]) + '</div>'
    if case["kind"] == "single":
        content += panel("Response under review", case["response"], case["response_language"])
    else:
        content += '<div class="grid">' + panel("Response A", case["A"], case["response_language"]) + panel("Response B", case["B"], case["response_language"]) + '</div>'
    if error:
        content += f'<p role="alert" class="error">{esc(error)}</p>'
    hidden = f'<input type="hidden" name="token" value="{esc(app.token)}"><input type="hidden" name="id" value="{esc(case_id)}">'
    if saved is None:
        data = submitted or {}
        score_html = ""
        if case["kind"] == "single":
            score_html = '<p class="muted small">2 = meets requirement; 1 = minor issue; 0 = material failure. Privacy can be N/A when the task does not test masking.</p><div class="scores">'
            for dim in DIMENSIONS:
                choices = [("", "Choose score"), ("2", "2"), ("1", "1"), ("0", "0")]
                if dim == "privacy":
                    choices.append(("N/A", "N/A"))
                score_html += f'<label>{dim.title()}<select required name="{dim}">{options(choices, data.get(dim, ""))}</select></label>'
            score_html += '</div>'
        content += f"""<section class="card"><h2>First review</h2>
<p class="muted">Record your own decision. Once saved, it stays unchanged; corrections go in follow-up notes.</p>
<form class="form" method="post" action="/first">{hidden}<label>Decision<select required name="verdict">{options([("", "Choose decision"), *((v,v) for v in allowed_verdicts(case))], data.get("verdict", ""))}</select></label>
{score_html}<label>Decisive source evidence<textarea name="evidence" required maxlength="2000">{esc(data.get("evidence", ""))}</textarea></label>
<label>Original rationale<textarea name="rationale" required maxlength="2000">{esc(data.get("rationale", ""))}</textarea></label>
<label>Rationale language<select name="language" required>{options([("", "Choose language"), *LANGUAGES.items()], data.get("language", ""))}</select></label>
<label>Evidence uncertainty or preference note (optional)<textarea name="uncertainty" maxlength="1000">{esc(data.get("uncertainty", ""))}</textarea></label>
<button type="submit">Save first review</button></form></section>"""
        content += '<p class="muted small">A reference rating or business rule check, if available, can only be displayed after saving a first decision.</p>'
    else:
        review = saved["first_review"]
        score_text = "" if review["scores"] is None else " · ".join(f"{k}: {v if v is not None else 'N/A'}" for k,v in review["scores"].items())
        content += f"""<section class="card"><h2>Saved first review</h2><p><span class="pill saved">{esc(review["verdict"])}</span> <span class="muted">{esc(saved["recorded_at_utc"])} UTC</span></p>
<p>{esc(score_text)}</p><h3>Decisive source evidence</h3><p class="pre">{esc(review["evidence"])}</p><h3>Original rationale ({LANGUAGES[review["language"]]})</h3><p class="pre" lang="{review["language"]}">{esc(review["rationale"])}</p><h3>Uncertainty or preference note</h3><p class="pre">{esc(review["uncertainty"] or "None entered")}</p></section>"""
        if case_id in app.operations_controls:
            if case == app.cases[case_id]:
                content += panel("Business rule check (not human approval)",
                                 json.dumps(app.operations_controls[case_id], indent=2))
                content += '<p class="muted small">The rule result is a comparison aid, not an answer key or permission to act. Preserve your first decision and explain any disagreement in a follow-up.</p>'
            else:
                content += '<p class="banner">The exercise has changed; the current rule check is withheld.</p>'
        elif case_id in app.references and case == app.cases[case_id]:
            if reveal:
                ref = app.references[case_id]
                score_line = ("No proposed dimension scores." if ref["scores"] is None else
                              " · ".join(f"{k}: {v if v is not None else 'N/A'}" for k, v in ref["scores"].items()))
                content += panel("Proposed reference (AI-assisted, not independently adjudicated)",
                                 f'{ref["verdict"]}\n{ref["rationale"]}\n{score_line}')
            else:
                content += f'<section class="card"><h2>Reference comparison</h2><p>Optional practice reference. Agreement is not an evaluator accuracy measure.</p>{link("/case", "Reveal proposed reference", id=case_id, reference="1")}</section>'
        elif case_id in app.references:
            content += '<p class="banner">The exercise has changed since your first review; the current reference is withheld.</p>'
        else:
            content += '<p class="banner">No supplied answer key for this practice exercise.</p>' 
        history = "".join(f'<li><span class="muted">{esc(r["recorded_at"])}</span><p class="pre">{esc(r["note"])}</p></li>' for r in saved["followups"])
        content += f"""<section class="card"><h2>Follow-up notes</h2><ul class="history">{history}</ul>
<form class="form" action="/followup" method="post">{hidden}<label>Later correction, reference comparison or disagreement<textarea name="note" required maxlength="2000"></textarea></label>
<button type="submit">Append note</button></form></section>"""
    return shell(case_id, content)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def host_ok(self):
        return self.headers.get("Host", "") == f"127.0.0.1:{self.server.server_address[1]}"

    def send_content(self, status, content, content_type="text/html; charset=utf-8", attachment=False):
        payload = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if attachment:
            self.send_header("Content-Disposition", 'attachment; filename="review-export.json"')
        self.end_headers()
        self.wfile.write(payload)

    def error_page(self, status, message):
        self.send_content(status, shell("Error", f'<h1>{status}</h1><p>{esc(message)}</p><a href="/">Return to queue</a>'))

    def do_GET(self):
        if not self.host_ok():
            self.error_page(403, "Use the local dashboard address.")
            return
        try:
            parsed = urlsplit(self.path)
            if not self.path.startswith("/") or parsed.scheme or parsed.netloc:
                raise ValueError
            params = parse_qs(parsed.query, max_num_fields=20)
        except ValueError:
            self.error_page(400, "Invalid request target.")
            return
        app = self.server.app
        if parsed.path == "/":
            self.send_content(200, queue(app, params))
        elif parsed.path == "/case":
            case = app.cases.get(params.get("id", [""])[0])
            if case is None:
                self.error_page(404, "Exercise not found.")
            else:
                self.send_content(200, detail(app, case, reveal=params.get("reference") == ["1"]))
        elif parsed.path == "/export":
            self.send_content(200, json.dumps(app.export(), ensure_ascii=False, indent=2) + "\n", "application/json; charset=utf-8", True)
        else:
            self.error_page(404, "Page not found.")

    def do_POST(self):
        if not self.host_ok():
            self.error_page(403, "Use the local dashboard address.")
            return
        if self.path not in ("/first", "/followup"):
            self.error_page(404, "Page not found.")
            return
        origin = self.headers.get("Origin")
        if origin is not None and origin != f"http://127.0.0.1:{self.server.server_address[1]}":
            self.error_page(403, "Unexpected form origin.")
            return
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.error_page(415, "Expected a review form.")
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 < length <= MAX_BODY:
                raise ValueError
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError
            params = parse_qs(raw.decode("utf-8"), max_num_fields=16, keep_blank_values=True, strict_parsing=True)
            if any(len(v) != 1 for v in params.values()):
                raise ValueError
            data = {k: v[0] for k,v in params.items()}
        except (ValueError, UnicodeError, TimeoutError):
            self.error_page(400, "Invalid review form.")
            return
        app = self.server.app
        if not secrets.compare_digest(data.get("token", "").encode(), app.token.encode()):
            self.error_page(403, "Review form expired or invalid.")
            return
        case_id = data.get("id", "")
        case = app.cases.get(case_id)
        if not case:
            self.error_page(404, "Exercise not found.")
            return
        try:
            if self.path == "/first":
                app.first(case_id, data)
            else:
                app.followup(case_id, data.get("note", ""))
        except ValueError as exc:
            self.send_content(400, detail(app, case, str(exc), data))
            return
        self.send_response(303)
        self.send_header("Location", url("/case", id=case_id))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def make_server(app, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = app
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--db", type=Path, default=Path.home() / ".response-review-portfolio" / "reviews.sqlite3",
                        help="Local SQLite review database (outside repository by default).")
    args = parser.parse_args()
    app = Workbench(args.db)
    with make_server(app, args.port) as server:
        print(f"Response review workbench: http://127.0.0.1:{server.server_address[1]}/", flush=True)
        print(f"Private local review storage: {app.db_path}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
