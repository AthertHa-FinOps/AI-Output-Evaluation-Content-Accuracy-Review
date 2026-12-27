# Portfolio verification and remaining gaps

**Reviewed:** November 4, 2026. This file describes the repository's evidence boundaries. It is not a report of independently completed professional annotation.

## Contents and status

| Material | Amount | Status |
|---|---:|---|
| Original single-response cases | 30 | Fictional responses and AI-assisted reference ratings |
| Original A/B comparisons | 10 | Fictional pairs and AI-assisted reference preferences |
| Spanish-source cases / original pairs | 5 / 2 | Short illustrative English responses |
| Additional harder individual / pair exercises | 8 / 4 | Unscored fictional tasks; no answer keys |
| Personal review-log rows prepared | 52 | ADV-01 first-pass judgment recorded November 4, 2026; dimension scores added after assistant feedback; 51 other rows remain uncompleted |
| Captured runs of named models | 0 recorded | [Protocol and empty log](ai-evaluation/REAL_OUTPUT_REVIEW_PROTOCOL.md) provided |
| Supporting reconciliation | 14 source and 14 export records; 10 flagged exceptions | Reproducible fictional processing example |

A prepared form, file or worked reference example is not proof that the applicant performed independent grading. No model accuracy rate, annotator agreement rate, real-company case processing or paid AI evaluation task is claimed.

## Technical verification

The repository CI checks the existing reference-case schema, the 10 pair records, unscored copies, the additional practice-set structure, blank-or-filled review-log field validity, internal Markdown links and six reconciliation unit tests. It also regenerates reconciliation outputs and checks that the committed files match.

The validators **cannot establish** the truth of every subjective reference judgment, quality of English–Spanish translations, independent skill, production throughput, or model-system performance. Review the [GitHub Actions run history](.github/workflows/portfolio-checks.yml) for the final merged commit's actual result.

## Local workbench verification (December 2026)

The [review workbench](ai-evaluation/local-review/README.md) reuses the existing case and pair files, including the separate regional variant. It has 53 fictional exercises (39 singles, 14 pairs). The original November evidence remains unchanged. The application stores first decisions, case snapshots and UTC timestamps in a local SQLite database, appends corrections, and exports a JSON evidence bundle. It does not alter the historical review log.

The eight local integration tests exercise reference gating, source integrity, persistent first decisions, append-only notes, language filtering, input validation, JSON export and request security. CI also exercises the workflow and desktop and narrow layouts in Chrome using a temporary database. Test reviews are synthetic fixtures; the tests do not assess annotation quality.

Security review: loopback binding, bounded UTF-8 forms, Host and Origin checks, a per-process write token, parameterized SQL, HTML escaping, response security headers and ignored local database files. The app is not encrypted or multi-user, and does not establish identity. Publication of exports is a separate reviewer decision.

## Writing and source integrity

The public README now uses **response under review** rather than calling the fictional output a job candidate. A consistent term, **reference rating**, describes the AI-assisted proposed decision. The repository's older field names (`candidate_output`, `reference_decision`) remain in machine-readable files for backward compatibility and are explained in the [rubric](ai-evaluation/rubric.md). The four legacy insufficient-evidence cases describe fact uncertainty and do not mean that cautious responses failed.

The new practice tasks include formal address in Spanish, Chilean vocabulary, unfulfilled conditions, near-tie preference judgments, format violations and unnecessary refusals. ADV-01 now has one recorded personal first-pass judgment. The remaining practice tasks, including the separate [Mexican Spanish variant](ai-evaluation/practice/ADV-02-MX.md), have no personal judgments recorded. Writing original Spanish explanations and reviewing unseen model outputs remain actual work for the applicant.

## Recruiter fit and limitations

This is relevant supporting material for AI Response Evaluator, LLM text annotation, bilingual response rating, factual-accuracy review, junior response QA and training-data quality review. The processing-reconciliation exercise connects more directly to document accuracy and back-office QA work. Senior evaluator QA, calibration management or production evaluation engineering require additional evidence.

For a stronger submission, complete the [six-review practice plan](ai-evaluation/INDEPENDENT_REVIEW_SPRINT.md) with dated first decisions and original Spanish rationales. Then, with permission, capture and evaluate responses from a named model. Keep each first decision and subsequent correction; do not present a generated or retrospective response as if it had been independently graded.

[Main README](README.md) · [Reviewer role guide](RECRUITER_OVERVIEW.md) · [Authorship and scope](EVIDENCE_AND_OWNERSHIP.md)
