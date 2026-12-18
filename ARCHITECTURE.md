# Architecture

```mermaid
flowchart LR
 A[1 Entity and policy] --> B[2 Dated source facts]
 B --> C{Identity and mapping checks}
 C -->|Correction| B
 C -->|Accepted| D[3 Reviewer and drivers]
 D --> E[4 Ordered graph]
 E --> F[5 Validation and export]
 E --> G[Three statements and schedules]
 G --> H[DCF]
 G --> I[Buyout]
 G --> J[Budget]
 B --> K[Peer set]
 K --> L[Valuation summary]
 H --> L
 I --> L
 L --> F
 J --> F
```

## Boundaries

- schema.py holds strict Pydantic facts, dated snapshots, Money and WorkflowRun. Value is expressed in units. Scale records the original magnitude.
- ingest.py accepts row adapters. Label matching never supplies amounts. Unrecognized and fuzzy matches require review. The callback returns a Suggestion with the complete original label as its quote. It receives no numbers and cannot supply totals.
- review.py keys versions by entity, period end, publication day and presentation. Pass an as_of cutoff for point-in-time selection. Provide exact dates, especially for non-calendar fiscal years. Historical comparatives are stored separately. Correct missing or duplicated source lines and import again.
- models.py evaluates a fixed expression vocabulary using Decimal. Identifiers beginning with p_ refer to the previous year and h_ to opening balances. No user expressions are evaluated. The operating balance sheet rolls changes into historical balances, holding other items constant. There is no cash plug. Opening balance interest is acyclic. Average balance iterates up to 100 times with a 1e-12 debt threshold.
- The buyout is a separate acquisition capital structure sharing operating drivers. Preferred, pensions, leases, non-operating assets, minority and associates enter the DCF equity bridge. Debt tranches are multiples of opening EBITDA. Financing fees and the step-up amortize over seven years. Promote applies above funded equity. Annual exit IRRs exclude interim distributions.
- excel.py translates the same expressions into cell references. Native formula blocks recalculate. Source snapshots, peer inputs, monthly phasing, ratio and stress reports reflect the exported run. Regenerate after edits. FAST-inspired conventions only.
- storage.py writes JSON, JSONL and optional Parquet. Decimal strings preserve source precision. Pass a SQLAlchemy URL and WorkflowRun to persist. tables.Base.metadata is the Alembic target. PostgreSQL is optional and separate from local run directories.

## Reproduce

Run the CLI example, archive its source, configuration, run YAMLs and JSON, then compare the model_hash on replay. Re-review time changes sign-off metadata. Check formula and input hashes before recalculation. A spreadsheet editor may rewrite formulas during save. The independent LibreOffice test inspects error cells and verifies every forecast against the Python graph on a temporary copy.

## Test coverage

Run pytest, ruff check, mypy --strict src, then python recalculate.py with LibreOffice installed. CI repeats the parser and projection tests on Python 3.11–3.13 and builds the Docker image on 3.12. For local API testing use uvicorn fin_statement_parser.api:app. The interactive schema is at /docs. POST /v1/extract accepts CSV as a JSON string and selection metadata as query parameters. Submit the resulting run key and reviewer with a configuration object to POST /v1/models/run. Poll /v1/jobs/{run} before requesting QA or Excel.
