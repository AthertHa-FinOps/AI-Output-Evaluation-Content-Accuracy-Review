# Local response review workbench

Review the supplied evidence, enter your own first decision and optionally compare it with the proposed reference. The app runs on your computer, uses Python's standard library and needs no API key, external service or package installation.

## Run

From the repository root with Python 3.12 (the CI version):

```bash
python ai-evaluation/local-review/app.py
```

Open http://127.0.0.1:8766/ in a browser. Press Ctrl+C in the terminal when you finish.

By default, the database is `~/.response-review-portfolio/reviews.sqlite3`, outside the repository. Use a separate database for practice or demonstrations:

```bash
python ai-evaluation/local-review/app.py --db ./demo.sqlite3 --port 8767
```

## Review flow

1. Filter by exercise ID, set, language or review state. The inventory has 47 single cases and 14 pairs (61 fictional exercises: the original 53, including the separate Mexican Spanish variant, plus eight CRM operations cases).
2. Read the source, task and response. Enter the verdict, source evidence, rationale and its language. Individual cases use the 0–2 rubric; privacy also permits N/A. For Business operations, choose APPROVE, REJECT or ESCALATE for the simulated recommendation, not a real business action. Pair preferences use A, B, TIE or NEITHER.
3. Save the first review. The database records the original exercise snapshot, entered values and UTC timestamp. First reviews cannot be overwritten through the app.
4. For the 40 original exercises, reveal the AI-assisted reference after saving. The 13 additional practice exercises have no supplied answer key. Business operations cases display the deterministic CRM rule check after the first decision; this is not a human rating. Add follow-up notes for later corrections or disagreements.
5. Export local records as JSON, with first decisions and follow-ups kept separate.

The local database starts empty. It does not import or modify the historical [owner review](../OWNER_REVIEW_WORKSHEET.md), exercise datasets or CSV templates. Historical ADV-01 remains the only documented personal first-pass judgment in the repository; local submissions are not automatically attributed to Hans Atherton. The interface cannot establish reviewer identity, independence, annotation accuracy or inter-rater agreement. References are hidden until a local first review is saved; they are publicly inspectable in the repository, so this is not a blind benchmark.

See the [integration guide](OPERATIONS_INTEGRATION.md) for source provenance and a complete invoice-review walkthrough.

## Technical notes

The HTTP server binds only to IPv4 loopback, validates the Host and Origin when supplied, and requires a per-session form token for writes. Inputs are bounded and validated, HTML values escaped, SQLite queries parameterized, and responses prohibit scripts, framing and caching. SQLite triggers protect first records and follow-ups from updates and deletes. This is a single-user practice tool, not a production annotation system. It has no login, database encryption or external identity checks; do not enter confidential or identifiable customer material. Keep exports private unless you explicitly decide to publish them.

The implementation adapts the earlier CRM portfolio's standard-library HTTP server, SQLite review trail, input validation and responsive review queue approach. It uses only this repository's fictional source material.

## Verify

```bash
python -m unittest discover -s ai-evaluation/local-review/tests -v
python ai-evaluation/scripts/check_workbench_browser.py
```

The first command uses temporary databases and tests the queue, reference gating, validation, first review, append-only follow-ups, export, request security and source-file integrity. The second requires preinstalled Chrome and ChromeDriver, as used by the existing GitHub-hosted Ubuntu runner. Both use fictional test submissions, never personal reviews.
