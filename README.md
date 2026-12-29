# Business operations and AI response review | English and Spanish

Hans Atherton · Stouffville, Ontario, Canada · English / Spanish · [LinkedIn](https://www.linkedin.com/in/hans-atherton-82638234/)

A source-based response review and data quality portfolio. The exercises cover factual grounding, instruction compliance, completeness, privacy and English–Spanish meaning. The separate Python reconciliation example flags discrepancies in fictional processing records. The integrated workbench also runs the pinned CRM portfolio's invoice, document and onboarding checks.

## Try the local reviewer workbench

Run the following from the repository root using Python 3.12:

```bash
python ai-evaluation/local-review/app.py
```

Open http://127.0.0.1:8766/. The [workbench](ai-evaluation/local-review/README.md) provides a review queue of 61 fictional exercises (53 existing response-review exercises and eight CRM operations cases), rubric-based scoring, A/B comparisons, source evidence and rationale fields, and a local SQLite review history. First decisions are retained separately from later notes. A JSON export preserves the original task, entered decision and timestamp. No model API or external packages are required.

These are reference-hidden exercises, not a blind benchmark. The local database starts empty; the app does not create or claim personal ratings on anyone's behalf.

## Business operations review

Filter the workbench to **Business operations** and open OPS-INV-02. Compare the source and observed invoice fields, record a decision on the simulated recommendation and inspect the rule check after saving. The [integration guide](ai-evaluation/local-review/OPERATIONS_INTEGRATION.md) explains the pinned CRM source, evidence limits and test coverage. The [CRM portfolio](https://github.com/AthertHa-FinOps/crm-automation-data-quality-portfolio) remains independently available.

## Inspect three examples

| Example | Evidence | What to check |
|---|---|---|
| [EV-04: missing adjustment](ai-evaluation/WORKED_EXAMPLES.md) | CAD 90 and CAD 10 in source; fictional answer says CAD 90 | Arithmetic and completeness |
| [PAIR-09: approval still pending](ai-evaluation/PAIRED_COMPARISONS.md) | *El pago está pendiente de aprobación* | Whether a translation preserves pending approval |
| [EX-006: amount discrepancy](back-office-case-study/README.md) | CAD 14,200 in source versus CAD 12,400 in processing export | Reconcile amounts without changing inputs |

EV-04 and PAIR-09 have AI-assisted reference decisions. EX-006 is an output from a fictional dataset processed by the reconciliation script.

## Evidence and testing

| Material | Status |
|---|---|
| [Original casebook](ai-evaluation/README.md) | 30 fictional individual responses and 10 A/B pairs with proposed reference ratings |
| [Scoring rubric](ai-evaluation/rubric.md) | Four dimensions and separate response acceptability versus underlying evidence |
| [Additional practice](ai-evaluation/practice/README.md) | Eight individual tasks and four pairs, plus a [Mexican Spanish variant](ai-evaluation/practice/ADV-02-MX.md), with no supplied ratings |
| [Personal review record](ai-evaluation/OWNER_REVIEW_WORKSHEET.md) | One dated first-pass judgment, ADV-01, November 4, 2026; dimension scores supplied after feedback |
| [Record reconciliation](back-office-case-study/README.md) | Two fictional 14-row files, ten open exceptions and six automated unit tests |
| [Technical audit](PORTFOLIO_AUDIT.md) | Data checks, workbench tests and limitations |

The response examples and original proposed ratings were constructed with AI assistance; they are not captured outputs of named models or independently completed annotation jobs. No live model runs, reviewer-agreement rates or paid AI annotation assignments are recorded. The [practice plan](ai-evaluation/INDEPENDENT_REVIEW_SPRINT.md) and [model-output capture protocol](ai-evaluation/REAL_OUTPUT_REVIEW_PROTOCOL.md) set out the next steps.

## Related professional experience

In my paid real estate work since 2012, I review legally binding agreements, amendments, identification and financial records. I investigate inconsistent information and coordinate corrections with clients, lawyers, lenders and other parties. Earlier, as a Project Analyst (Contract) at HOOPP (2005–2008), I checked pension accounts and recalculated benefits during migration-related defect remediation. This experience is relevant to document and financial-record review; it is not paid AI annotation.

[Recruiter role guide](RECRUITER_OVERVIEW.md) · [Evidence and authorship](EVIDENCE_AND_OWNERSHIP.md) · [Two-minute walkthrough](DEMO_WALKTHROUGH.md)

<details>
<summary>Reproduce the automated checks</summary>

```bash
python ai-evaluation/scripts/validate_examples.py
python ai-evaluation/scripts/prepare_review_inputs.py --check
python ai-evaluation/scripts/validate_practice.py
python ai-evaluation/scripts/check_links.py
python -m unittest discover -s ai-evaluation/local-review/tests -v
python ai-evaluation/scripts/check_workbench_browser.py
cd back-office-case-study
python -m unittest discover -s tests -v
python scripts/reconcile.py
```

The browser check requires preinstalled Chrome and ChromeDriver. The [GitHub Actions workflow](.github/workflows/portfolio-checks.yml) checks the original data, internal links, synthetic reconciliation results and local review flow. Passing tests confirms specified program behavior, not personal evaluator performance.

</details>
