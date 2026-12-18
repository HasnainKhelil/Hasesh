# Hasesh

[![Checks](https://github.com/HasnainKhelil/Hasesh/actions/workflows/check.yml/badge.svg)](https://github.com/HasnainKhelil/Hasesh/actions/workflows/check.yml)
![Python](https://img.shields.io/badge/Python-3.11%E2%80%933.13-193451)
![License](https://img.shields.io/badge/MIT-Offline%20first-00796B)

**Find the one-unit error before it reaches a seven-year valuation.**

Hasesh takes labelled financial statements through historical review, scenario modelling and a formula-linked Excel workbook. It runs locally without an LLM, API key or subscription.

[Windows & sample reports](https://github.com/HasnainKhelil/Hasesh/releases) · [Try the peer set](peers.csv) · [Inspect the calculations](src/fin_statement_parser/models.py) · [Limitations](DISCLAIMER.md)

## Try a review

| Open | What to look for |
| --- | --- |
| [Four companies](peers.csv) | 164 facts for Aster, Birch, Cedar and Elm. Select Aster as target. |
| [Hidden mismatch](mismatch.csv) | A one-unit difference blocks projection. A comment cannot override the imbalance. |
| [IFRS transition](transition.csv) | Four changed lines. Operating profit moves from 170 to 180 while net income remains 120. |
| [PDF table](messy.pdf) | Parentheses, a dash, thousands separators, page and bounding-box evidence. |
| [Issuer Q](issuer.csv) | Two balance sheets and income extracts in millions. Historical review fixture only. |

The public benchmark is a manually transcribed, issuer-masked subset of [this SEC annual filing](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm) filed November 1, 2024. Both years are dated to that filing. Hashes identify the supplied CSV. The other examples are synthetic. Recreate them with **python fixtures.py**.

## Desktop

Use the Windows x64 installer from Releases, or install from a checkout with Python 3.11+ and Tk.

~~~sh
python -m pip install ".[pdf,xbrl,data]"
hasesh
~~~

Choose **Load four-company demo**, review facts and enter your reviewer name. Double-click a driver to change its value. Choose **Build projections** and inspect the valuation chart. **Validate & export** writes Excel, PDF, JSON and YAML side by side. Use a fresh output name per review.

## CLI

~~~sh
finparse select --ticker Aster --peers Birch,Cedar,Elm --standard IFRS_IAS1 --out workspace.yaml
finparse extract peers.csv --workspace workspace.yaml --out normalized.parquet --audit qa.json
finparse review-queue --run workspace.yaml
finparse model run --workspace workspace.yaml --assumptions base.yaml --models all --reviewer Analyst --out model.xlsx
finparse model qa --workbook model.xlsx
~~~

Set **entity**, **account**, **amount**, **year** in long CSV or use Account with FY2025 and FY2026 columns. Include **start**, **end**, **filed**, **currency**, **scale**, **standard** and **version** for dated imports. A missing filing date defaults to period end, so always supply the filing date for backtesting. Use positive cost magnitudes, signed cash flows and matching share units. The demo provides the required projection fields. Partial filings remain useful for extraction and review. Use **finparse compare-restatements --entity Aster --fy 2026** on a transition workspace.

## What links

| Module | Review focus |
| --- | --- |
| Three statements | Working capital, PP&E, NOL, financing, retained earnings, cash and balance checks |
| DCF | Mid-year toggle, Hamada beta, dual terminals, implied assumptions, reverse CAGR and seeded sensitivities |
| Buyout | Sources and uses, revolving debt, A/B loans, notes, PIK, sweep, covenants, MOIC, IRR and creation bridge |
| Peers | Dilution, trading multiples, quartiles and outliers |
| Plan | Annual targets, 18-month phasing, actuals and optional signed-rate bridge from [variance.csv](variance.csv) |

Use **mode: average_balance** to enable iterative interest. Drivers are decimal strings. Optional top-level settings include **as_of**, **weights** (12 integers), **actuals** (monthly EBITDA), **adjust** (yes) and **variance** (CLI CSV path). A bridge efficiency input is the independently measured cost effect removed from price. Keep the budget scope aligned with actuals.

[Architecture, tests and service guide](ARCHITECTURE.md) · [MIT license](LICENSE)

**Research preview.** Use trusted files and review mappings before reliance. PDF extraction requires selectable text or a supplied adapter. XBRL support covers a subset of monetary facts from XML, well-formed inline XHTML and JSON. Complex dimensional contexts and mixed periods require preprocessing. No automatic group consolidation, scanned-document OCR, regulatory validation, hosted service or audit assurance is included.
