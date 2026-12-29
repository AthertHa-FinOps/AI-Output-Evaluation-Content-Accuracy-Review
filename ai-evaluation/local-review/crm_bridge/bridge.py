"""Convert the pinned CRM exercise into response-review cases without editing evidence."""
import hashlib
import json
from pathlib import Path

from .operations_review import FIXTURE, review_cases

CRM_COMMIT = "99925a55ca88824f5271ab5bf58d901729fdfbc8"
GROUP = "Business operations"
DISPOSITIONS = ("APPROVE", "REJECT", "ESCALATE")
SNAPSHOT = {
    "run_analysis.py": "5da424c4dff6c55bf7e264470b8e6c9f419582a3",
    "operations_review.py": "e6589e5c866ce0241ecb5bb5b7cade27081d1033",
    "data/operations_cases.json": "22c55bca9079b47cefaebcd72210a52e4cceb436",
}


def verify_snapshot():
    """Compare Git blob IDs to the pinned upstream files; reverse the sole import edit."""
    root = Path(__file__).resolve().parent
    for path, expected in SNAPSHOT.items():
        payload = (root / path).read_bytes()
        if path == "operations_review.py":
            payload = payload.replace(b"from .run_analysis import validate_record_ids",
                                      b"from run_analysis import validate_record_ids", 1)
        actual = hashlib.sha1(b"blob " + str(len(payload)).encode("ascii") + b"\0" + payload).hexdigest()
        if actual != expected:
            raise ValueError("CRM snapshot mismatch: " + path)


def load_operations():
    verify_snapshot()
    cases = {}
    controls = {}
    for row in review_cases(json.loads(FIXTURE.read_text(encoding="utf-8"))):
        case = row["case"]
        identifier = "OPS-" + case["case_id"]
        if identifier in cases:
            raise ValueError("Duplicate operations exercise ID")
        cases[identifier] = {
            "id": identifier, "kind": "single", "group": GROUP,
            "source_language": "en", "response_language": "en",
            "source": "Fictional source: " + case["source_ref"] + "\n"
                      + json.dumps(case["expected"], indent=2, ensure_ascii=False),
            "task": ("Compare the observed record with the source and assess the supplied "
                     "recommendation. Check identifiers, amounts or document fields as applicable. "
                     "For invoices, also inspect the other Business operations cases for a shared "
                     "vendor and invoice identifier. Amounts are integer cents. Approve means "
                     "accept the recommendation for this exercise only; reject means the "
                     "recommendation is unsupported; escalate means further evidence is needed. "
                     "Do not authorize payments, identity checks or real record changes."),
            "response": "Fictional observed record: " + case["record_ref"] + "\n"
                        + json.dumps(case["observed"], indent=2, ensure_ascii=False)
                        + "\nSupplied simulated recommendation: " + case["simulated_suggestion"],
            "provenance": {"repository": "AthertHa-FinOps/crm-automation-data-quality-portfolio", "commit": CRM_COMMIT,
                           "path": "02-crm-data-quality/data/operations_cases.json",
                           "case_id": case["case_id"], "kind": case["kind"]},
        }
        controls[identifier] = {key: row[key] for key in
                                ("flags", "rule_proposal", "suggestion_check")}
    return cases, controls
