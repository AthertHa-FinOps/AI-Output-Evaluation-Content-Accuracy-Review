"""Browser smoke check using the same standard-library WebDriver approach as the CRM portfolio.
Requires already-installed Chrome and ChromeDriver. Synthetic test decisions stay temporary.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "local-review"))
from app import Workbench, make_server

ELEMENT_KEY = "element-6066-11e4-a52e-4f735466cecf"


class Browser:
    def __init__(self, origin):
        self.origin = origin
        self.http = build_opener(ProxyHandler({}))
        self.session_id = None

    def request(self, method, path, payload=None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(self.origin + path, data=data, method=method,
                          headers={"Content-Type": "application/json; charset=utf-8"})
        try:
            with self.http.open(request, timeout=30) as response:
                return json.load(response)["value"]
        except HTTPError as error:
            detail = error.read().decode("utf-8", "replace")
            raise RuntimeError(f"WebDriver {method} {path}: {detail}") from error

    def command(self, method, path, payload=None):
        return self.request(method, "/session/" + self.session_id + path, payload)

    def start(self, chrome, profile):
        args = ["--headless=new", "--disable-dev-shm-usage", "--disable-background-networking",
                "--no-first-run", "--no-default-browser-check",
                "--window-size=1440,1050", "--user-data-dir=" + str(profile)]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.append("--no-sandbox")
        value = self.request("POST", "/session", {"capabilities": {"alwaysMatch": {
            "browserName": "chrome",
            "goog:chromeOptions": {"binary": chrome, "args": args},
            "timeouts": {"implicit": 3000, "pageLoad": 15000, "script": 10000}
        }}})
        self.session_id = value["sessionId"]
        print("Chrome version:", value["capabilities"].get("browserVersion", "unknown"))

    def close(self):
        if self.session_id:
            self.command("DELETE", "")
            self.session_id = None

    def open(self, url):
        self.command("POST", "/url", {"url": url})

    def script(self, source, *args):
        return self.command("POST", "/execute/sync", {"script": source, "args": list(args)})

    def element(self, css):
        return self.command("POST", "/element", {"using": "css selector", "value": css})[ELEMENT_KEY]

    def click(self, css):
        element = self.element(css)
        self.command("POST", "/element/" + element + "/click", {})

    def enter(self, css, value):
        element = self.element(css)
        self.command("POST", "/element/" + element + "/clear", {})
        self.command("POST", "/element/" + element + "/value", {"text": value})

    def text(self, css):
        return self.command("GET", "/element/" + self.element(css) + "/text")

    def wait_for_text(self, css, expected, timeout=10):
        """Wait for the new document and expected rendered text after navigation."""
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            try:
                last = self.script(
                    "const e=document.querySelector(arguments[0]); "
                    "return document.readyState==='complete' && e ? e.innerText : null;", css)
                if last is not None and expected in last:
                    return last
            except RuntimeError as error:
                # Navigation can temporarily invalidate the current document.
                if not any(token in str(error) for token in
                           ("stale element reference", "execution context", "target frame detached")):
                    raise
            time.sleep(0.1)
        raise AssertionError(f"Timed out waiting for {expected!r} in {css!r}; last text: {last!r}")

    def screenshot(self, directory, filename):
        if directory is None:
            return
        self.script("window.scrollTo(0, 0);")
        png = base64.b64decode(self.command("GET", "/screenshot"), validate=True)
        assert png.startswith(b"\x89PNG\r\n\x1a\n"), "Chrome did not return a PNG"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / filename).write_bytes(png)

    def width(self, pixels, height):
        self.command("POST", "/goog/cdp/execute", {
            "cmd": "Emulation.setDeviceMetricsOverride",
            "params": {"width": pixels, "height": height, "deviceScaleFactor": 1, "mobile": False}
        })


def available_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_ready(browser, process):
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError("ChromeDriver exited before starting")
        try:
            if browser.request("GET", "/status").get("ready"):
                return
        except (URLError, OSError):
            pass
        time.sleep(0.2)
    raise RuntimeError("ChromeDriver did not become ready")


def layout(browser, width, columns=None):
    # Page may contain an intentional horizontal scrollbar only inside .table-wrap.
    result = browser.script("""
        const root = document.documentElement;
        const heading = document.querySelector('h1');
        const stats = document.querySelector('.stats');
        const visible = e => !!e && e.getBoundingClientRect().width > 0 &&
          e.getBoundingClientRect().height > 0 &&
          getComputedStyle(e).visibility === 'visible';
        const oversized = [...document.querySelectorAll('header, nav, main, .card, .stat, input, select, textarea, button')]
          .filter(e => !e.closest('.table-wrap') && visible(e))
          .filter(e => { const r=e.getBoundingClientRect(); return r.left < -1 || r.right > root.clientWidth + 1; })
          .map(e => e.tagName + '.' + e.className);
        return {width: innerWidth, client: root.clientWidth, scroll: root.scrollWidth,
          heading: visible(heading), oversized,
          columns: stats && getComputedStyle(stats).gridTemplateColumns.split(' ').length,
          tables: [...document.querySelectorAll('.table-wrap')].every(e => {
            const t=e.querySelector('table');
            return !!t && visible(t) && ['auto','scroll'].includes(getComputedStyle(e).overflowX);
          })};
    """)
    assert result["width"] == width, result
    assert result["scroll"] <= result["client"] + 1, result
    assert result["heading"] and result["tables"] and not result["oversized"], result
    if columns is not None:
        assert result["columns"] == columns, result
    print(f"PASS: {width}px viewport, no horizontal page overflow")



def test_workflow(browser, origin, screenshots):
    browser.width(1440, 1050)
    browser.open(origin + "/")
    metrics = browser.script("""
        return Object.fromEntries([...document.querySelectorAll('.stat')].map(e =>
            [e.querySelector('span').innerText, e.querySelector('b').innerText]));
    """)
    assert metrics == {"Fictional exercises": "61", "Single responses": "47", "A/B comparisons": "14",
                       "Local reviews saved": "0"}, metrics
    layout(browser, 1440, columns=4)
    browser.screenshot(screenshots, "01-review-queue.png")
    browser.enter('input[name="q"]', "ADV-03")
    browser.click('form.filters button')
    browser.wait_for_text("main", "1 matching exercises")
    browser.click("tbody a")
    browser.wait_for_text("h1", "ADV-03")
    assert "Estimada señora Ramírez" in browser.text("main")
    assert "Proposed reference (" not in browser.text("main")
    layout(browser, 1440)
    browser.screenshot(screenshots, "02-spanish-practice.png")
    for name, val in (("verdict", "REJECT"), ("grounding", "0"), ("instructions", "1"),
                      ("privacy", "N/A"), ("completeness", "1"), ("language", "es")):
        browser.click(f'select[name="{name}"] option[value="{val}"]')
    browser.enter('textarea[name="evidence"]', "TEST synthetic source")
    browser.enter('textarea[name="rationale"]', "TEST fixture: revisión")
    browser.click('form.form button')
    browser.wait_for_text("main", "Saved first review")
    assert "No supplied answer key" in browser.text("main")
    browser.enter('textarea[name="note"]', "TEST synthetic correction")
    browser.click('form.form button')
    browser.wait_for_text(".history", "TEST synthetic correction")
    print("PASS: Chrome filter, Spanish review, save first decision, append note")
    browser.width(390, 844)
    browser.open(origin + "/")
    browser.wait_for_text("main", "61 matching exercises")
    layout(browser, 390, columns=2)
    browser.enter('input[name="q"]', "PAIR-01")
    browser.click('form.filters button')
    browser.wait_for_text("main", "2 matching exercises")
    browser.click('a[href="/case?id=PAIR-01"]')
    browser.wait_for_text("h1", "PAIR-01")
    assert "Response A" in browser.text("main") and "Response B" in browser.text("main")
    layout(browser, 390)
    browser.screenshot(screenshots, "03-mobile-pair.png")
    print("PASS: Chrome mobile filter and pair review")
    browser.open(origin + "/?group=Business+operations")
    browser.wait_for_text("main", "8 matching exercises")
    browser.click('a[href="/case?id=OPS-INV-02"]')
    browser.wait_for_text("h1", "OPS-INV-02")
    assert "CRM evidence provenance" in browser.text("main")
    assert "Business rule check (not human approval)" not in browser.text("main")
    layout(browser, 390)
    browser.screenshot(screenshots, "04-operations-case.png")
    for name, val in (("verdict", "ESCALATE"), ("grounding", "0"), ("instructions", "1"),
                      ("privacy", "N/A"), ("completeness", "1"), ("language", "en")):
        browser.click(f'select[name="{name}"] option[value="{val}"]')
    browser.enter('textarea[name="evidence"]', "TEST fixture: source discrepancy")
    browser.enter('textarea[name="rationale"]', "TEST simulated escalation")
    browser.click('form.form button')
    browser.wait_for_text("main", "Business rule check (not human approval)")
    assert "CONFLICT_AMOUNT_CENTS" in browser.text("main")
    layout(browser, 390)
    browser.screenshot(screenshots, "05-operations-rule-check.png")
    print("PASS: integrated operations review, saved escalation and gated rule check")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    chrome = shutil.which("google-chrome") or shutil.which("google-chrome-stable") or shutil.which("chromium")
    driver = shutil.which("chromedriver")
    if driver is None and os.environ.get("CHROMEWEBDRIVER"):
        candidate = Path(os.environ["CHROMEWEBDRIVER"]) / "chromedriver"
        driver = str(candidate) if candidate.is_file() else None
    if not chrome or not driver:
        parser.exit(1, "Preinstalled Chrome and ChromeDriver are required; no installation attempted.\n")
    with tempfile.TemporaryDirectory(prefix="response-browser-") as temporary:
        tmp = Path(temporary)
        app = Workbench(tmp / "test.sqlite3")
        with make_server(app) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            port = available_port()
            browser = Browser(f"http://127.0.0.1:{port}")
            with (tmp / "chromedriver.log").open("w+") as log:
                process = subprocess.Popen([driver, f"--port={port}"], stdout=log, stderr=subprocess.STDOUT)
                try:
                    wait_ready(browser, process)
                    browser.start(chrome, tmp / "profile")
                    test_workflow(browser, f"http://127.0.0.1:{server.server_address[1]}", args.screenshots)
                    assert set(app.saved()) == {"ADV-03", "OPS-INV-02"}
                    assert app.get_review("OPS-INV-02")["first_review"]["verdict"] == "ESCALATE"
                    assert len(app.get_review("ADV-03")["followups"]) == 1
                    print("PASS: browser test review persisted in temporary database only")
                except Exception:
                    log.seek(0)
                    print(log.read(), file=sys.stderr)
                    raise
                finally:
                    with contextlib.suppress(Exception):
                        browser.close()
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
                    server.shutdown()
                    worker.join(timeout=5)


if __name__ == "__main__":
    main()
