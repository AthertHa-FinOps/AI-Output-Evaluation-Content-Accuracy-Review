"""Tests use temporary databases and synthetic form submissions, never personal judgments."""
import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ROOT, Workbench, make_server, load_cases, validate_review


def sample(**kwargs):
    return {"verdict": "ACCEPT", "evidence": "TEST fixture — not a personal decision",
            "rationale": "TEST <script>alert(1)</script> & español",
            "language": "es", "uncertainty": "", "grounding": "2",
            "instructions": "2", "privacy": "N/A", "completeness": "2", **kwargs}


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.sqlite3"
        self.app = Workbench(self.db)
        self.server = make_server(self.app)
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.worker.join)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.http = build_opener(ProxyHandler({}))

    def request(self, path, data=None, headers=None):
        if data is not None:
            data = urlencode(data, doseq=True).encode()
        req = Request(self.base + path, data=data, headers=headers or {})
        try:
            with self.http.open(req, timeout=5) as response:
                return response.status, response.headers, response.read().decode()
        except HTTPError as exc:
            return exc.code, exc.headers, exc.read().decode()

    def submit(self, case_id="EV-01", **fields):
        data = sample(**fields)
        return self.request("/first", {"token": self.app.token, "id": case_id, **data})

    def test_queue_inventory_and_references_hidden(self):
        cases = load_cases()
        self.assertEqual(len(cases), 61)
        self.assertEqual(sum(c["kind"] == "single" for c in cases.values()), 47)
        self.assertEqual(sum(c["kind"] == "pair" for c in cases.values()), 14)
        self.assertEqual(len(self.app.references), 40)
        status, headers, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("61 matching exercises", body)
        self.assertIn("Local reviews saved</span><b>0", body)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Referrer-Policy"], "same-origin")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(json.loads(self.request("/export")[2])["reviews"], [])
        for identifier, ref in self.app.references.items():
            with self.subTest(identifier=identifier):
                body = self.request("/case?id=" + identifier + "&reference=1")[2]
                self.assertNotIn("Proposed reference (AI-assisted", body)
                self.assertNotIn(ref["rationale"], body)

    def test_integrated_operations_inventory_and_controls(self):
        from crm_bridge.bridge import CRM_COMMIT, GROUP, verify_snapshot
        verify_snapshot()
        expected = {
            "OPS-INV-01": [], "OPS-INV-02": ["CONFLICT_AMOUNT_CENTS"],
            "OPS-INV-03": ["POTENTIAL_DUPLICATE_INVOICE"],
            "OPS-INV-04": ["POTENTIAL_DUPLICATE_INVOICE"],
            "OPS-DOC-01": ["CONFLICT_VERSION"],
            "OPS-DOC-02": ["CONFLICT_SIGNATURE_PRESENT"],
            "OPS-ONB-01": ["MISSING_IDENTITY_EVIDENCE_REF", "CONFLICT_FUNDS_EXPLANATION_RECORDED"],
            "OPS-ONB-02": [],
        }
        self.assertEqual(set(self.app.operations_controls), set(expected))
        self.assertEqual({k for k, c in self.app.cases.items() if c["group"] == GROUP}, set(expected))
        body = self.request("/?group=Business+operations")[2]
        self.assertIn("8 matching exercises", body)
        self.assertNotIn("EV-01", body)
        for key, flags in expected.items():
            with self.subTest(key=key):
                self.assertEqual(self.app.operations_controls[key]["flags"], flags)
                self.assertEqual(self.app.cases[key]["provenance"]["commit"], CRM_COMMIT)
                body = self.request("/case?id=" + key + "&reference=1")[2]
                self.assertNotIn("Business rule check (not human approval)", body)
                self.assertIn("Supplied simulated recommendation", body)
                self.assertIn("CRM evidence provenance", body)
        self.assertEqual(self.app.saved(), {})

    def test_operations_decisions_are_local_and_rule_comparison_is_gated(self):
        key = "OPS-INV-02"
        self.assertEqual(self.submit(key)[0], 400)
        status, _, body = self.submit(key, verdict="ESCALATE", rationale="TEST invoice mismatch")
        self.assertEqual(status, 200)
        self.assertIn("Saved first review", body)
        self.assertIn("Business rule check (not human approval)", body)
        self.assertIn("CONFLICT_AMOUNT_CENTS", body)
        self.assertIn("REVIEW_DISAGREEMENT", body)
        self.assertEqual(self.submit(key, verdict="REJECT")[0], 400)
        self.assertEqual(self.submit("EV-01", verdict="ESCALATE")[0], 400)
        self.assertEqual(self.submit("OPS-INV-01", verdict="APPROVE")[0], 200)
        self.assertEqual(self.submit("OPS-DOC-02", verdict="REJECT")[0], 200)
        self.assertEqual(self.request("/followup", {"token": self.app.token, "id": key,
                                                   "note": "TEST later evidence request"})[0], 200)
        exported = json.loads(self.request("/export")[2])["reviews"]
        record = next(r for r in exported if r["case"]["id"] == key)
        self.assertEqual(record["first_review"]["verdict"], "ESCALATE")
        self.assertEqual(record["case"], self.app.cases[key])
        self.assertEqual(record["followups"][0]["note"], "TEST later evidence request")
        self.app.cases[key] = {**self.app.cases[key], "source": "Changed source"}
        self.assertIn("current rule check is withheld", self.request("/case?id=" + key)[2])

    def test_operations_snapshot_unchanged(self):
        from crm_bridge.operations_review import FIXTURE
        before = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
        self.submit("OPS-INV-02", verdict="REJECT")
        self.request("/export")
        self.assertEqual(hashlib.sha256(FIXTURE.read_bytes()).hexdigest(), before)

    def test_language_filter_and_mexican_variant(self):
        expected = sum("es" in (c["source_language"], c["response_language"])
                       and c["group"] == "Additional practice" for c in self.app.cases.values())
        body = self.request("/?group=Additional+practice&language=es")[2]
        self.assertIn(f"{expected} matching exercises", body)
        self.assertIn("ADV-02-MX", body)
        self.assertNotIn("EV-01", body)
        detail = self.request("/case?id=ADV-02-MX")[2]
        self.assertIn("apartamos la refacción", detail)
        self.assertIn("Your payment has cleared", detail)
        self.assertIn('lang="es"', detail)

    def test_store_first_and_reveal_only_after_save(self):
        status, _, body = self.submit()
        self.assertEqual(status, 200)
        self.assertIn("Saved first review", body)
        self.assertIn("TEST &lt;script&gt;alert(1)&lt;/script&gt; &amp; español", body)
        self.assertNotIn("TEST <script>", body)
        ref = self.request("/case?id=EV-01&reference=1")[2]
        self.assertIn("Proposed reference (AI-assisted", ref)
        self.assertIn(self.app.references["EV-01"]["rationale"], ref)
        self.assertIn("1 matching exercises", self.request("/?state=saved")[2])
        self.assertEqual(self.submit(rationale="Replacement")[0], 400)
        self.assertEqual(Workbench(self.db).get_review("EV-01")["first_review"]["rationale"], sample()["rationale"])

    def test_followup_is_append_only_and_snapshot_export(self):
        followup = {"token": self.app.token, "id": "EV-01", "note": "TEST later note"}
        self.assertEqual(self.request("/followup", followup)[0], 400)
        self.submit()
        self.assertEqual(self.request("/followup", followup)[0], 200)
        self.assertEqual(self.request("/followup", dict(followup, note="TEST second note"))[0], 200)
        with sqlite3.connect(self.db) as db:
            for sql in ("UPDATE first_reviews SET review_json='{}'", "DELETE FROM first_reviews",
                        "DELETE FROM followups", "UPDATE followups SET note='replaced'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
        _, headers, data = self.request("/export")
        self.assertIn("attachment", headers["Content-Disposition"])
        record = json.loads(data)["reviews"][0]
        self.assertEqual(record["case"], self.app.cases["EV-01"])
        self.assertEqual(record["first_review"]["scores"]["privacy"], None)
        self.assertEqual([r["note"] for r in record["followups"]], ["TEST later note", "TEST second note"])
        self.assertEqual(record["first_review"]["rationale"], sample()["rationale"])

    def test_validation(self):
        for fields in ({"verdict": "A"}, {"privacy": ""}, {"grounding": "N/A"}, {"instructions": "3"},
                       {"evidence": " "}, {"rationale": "x" * 2001}, {"language": "fr"}):
            with self.subTest(fields=fields):
                self.assertEqual(self.submit(**fields)[0], 400)
        self.assertEqual(self.app.saved(), {})
        self.assertEqual(self.request("/case?id=missing")[0], 404)
        self.assertEqual(self.request("/first", {"token": self.app.token, "id": "missing"})[0], 404)

    def test_pairs_and_practice_have_no_key(self):
        data = {"token": self.app.token, "id": "ADV-PAIR-01", "verdict": "TIE",
                "evidence": "TEST source note", "rationale": "TEST evaluación", "language": "es"}
        self.assertEqual(self.request("/first", dict(data, grounding="2"))[0], 400)
        self.assertEqual(self.request("/first", data)[0], 200)
        body = self.request("/case?id=ADV-PAIR-01&reference=1")[2]
        self.assertIn("No supplied answer key", body)
        self.assertIsNone(self.app.get_review("ADV-PAIR-01")["first_review"]["scores"])

    def test_request_security(self):
        status, _, _ = self.request("/", headers={"Host": "example.invalid"})
        self.assertEqual(status, 403)
        data = {"token": self.app.token, "id": "EV-01", **sample()}
        self.assertEqual(self.request("/first", data, {"Origin": "https://example.invalid"})[0], 403)
        self.assertEqual(self.request("/first", data, {"Origin": "null"})[0], 403)
        self.assertEqual(self.request("/first", dict(data, token="bad"))[0], 403)
        self.assertEqual(self.request("/first", dict(data, token=[self.app.token, self.app.token]))[0], 400)
        self.assertEqual(self.request("/first", dict(data, rationale="x"*25000))[0], 400)
        self.assertEqual(self.request("/first", data, {"Content-Type": "application/json"})[0], 415)
        self.assertEqual(self.app.saved(), {})
        self.assertEqual(self.request("/first", data, {"Origin": self.base})[0], 200)

    def test_inputs_unchanged_after_review(self):
        paths = sorted([*ROOT.glob("*.jsonl"), *ROOT.glob("*.csv"), *ROOT.glob("practice/*")])
        digest = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
        before = digest()
        self.submit(case_id="ADV-03")
        self.request("/export")
        self.assertEqual(before, digest())


if __name__ == "__main__":
    unittest.main()
