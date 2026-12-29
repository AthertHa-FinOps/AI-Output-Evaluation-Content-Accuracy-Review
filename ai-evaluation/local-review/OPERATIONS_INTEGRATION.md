# Integrated business operations review

The local response reviewer now includes the eight fictional invoice, document and onboarding cases from the [CRM portfolio](https://github.com/AthertHa-FinOps/crm-automation-data-quality-portfolio/blob/99925a55ca88824f5271ab5bf58d901729fdfbc8/02-crm-data-quality/OPERATIONS_REVIEW.md). The original 53 response-review exercises remain available.

Run `python ai-evaluation/local-review/app.py` from the repository root. Select **Business operations** in the set filter. Open OPS-INV-02, compare the source amount with the observed record and assess the supplied recommendation. Save an approve, reject or escalate decision, the supporting evidence and your rationale. The workbench then displays the deterministic CRM rule result. Use a follow-up note to record a later correction or disagreement; your original decision stays unchanged.

Approval means acceptance of a simulated recommendation, not authorization to pay an invoice or change a record. Escalation records the need for further evidence. The queue does not generate live AI outputs, make actual payments or verify identities. Local review history and JSON export preserve the original fictional case and the entered decision, including its source commit. They do not establish reviewer identity or independent performance.

## Evidence and maintenance

The bridge uses the CRM commit [`99925a55ca88`](https://github.com/AthertHa-FinOps/crm-automation-data-quality-portfolio/commit/99925a55ca88824f5271ab5bf58d901729fdfbc8) as a fixed input. The [snapshot](crm_bridge/) includes the original review script, its record-ID validation dependency and the eight-case fixture. Only the review script's import is adjusted for the package namespace. The adapter verifies the upstream Git blob IDs before loading. No network request or second repository checkout is needed at runtime. A future source update needs an explicit snapshot refresh and regression testing; there is no automatic synchronization.

The [test suite](tests/test_workbench.py) checks the original review flow, all eight imported cases, source integrity, decision validation, rule-result gating and local persistence. The [browser check](../scripts/check_workbench_browser.py) covers the integrated review flow in addition to the original response review. Test submissions use temporary databases.

The exercise connects document extraction, invoice reconciliation, exception processing and automated recommendation review. It supports interview discussion about quality controls and human oversight; it is not evidence of paid annotation, regulatory investigations or completed personal reviews.
