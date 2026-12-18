# MEDIFUND AI

Real-time hospital finance, medicine stock, and procurement monitoring dashboard for a
medical funding MVP. Scope is strictly **Finance, Medicine, and Procurement** (no
contracts, utilities, or payroll).

All monetary values in the CSVs, code, dashboard, and tests are stored in **PKR
Millions** (`Rs. Million` / `Rs. M`; e.g. `100.0` = Rs. 100 million).

## Canonical specification

See [`MEDIFUND_AI_Implementation_Roadmap.md`](MEDIFUND_AI_Implementation_Roadmap.md)
for the complete Milestones 1–6 specification, safety rules, and test gates.

For the five-step judge demo, see [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md).

## What is implemented

- **M1 — Loader & validation:** deterministic CSV loading, schema/enum validation,
  duplicate PO/invoice rejection, and PKR-million canonical columns.
- **M2 — Accounting & stock engine:** non-duplicating commitment accounting
  (`Paid + Unpaid Bills + Open Orders`, `Cancelled` excluded), Unpaid-to-Paid
  exposure invariance, and stock-days calculation.
- **M3 — Alerts:** deterministic budget/stock status thresholds, urgency-ordered
  management alerts, deduplication, and `ALL CLEAR` fallback.
- **M4 — Dashboard:** vibrant Streamlit UI with gradient hero/KPI cards, color-coded
  alert banners, Altair exposure/commitment charts, status-pill summary table, and
  medicine stock-runway cards.
- **M5 — Live operations:** Add Purchase Order with validation, Mark Unpaid Bill as
  Paid, Decision & Validation Audit Log, session reset to seed data, and CSV exports.
- **M6 — Optional AI brief:** advisory-only executive brief over pre-computed
  aggregates, English/Urdu display toggle, safety guardrails, and instant
  deterministic rule-based fallback. **Core M1–M5 controls have zero AI dependency.**

## Project structure

```text
medi_fund/
├── data/
│   ├── finance.csv
│   ├── procurement_orders.csv
│   └── medicine_stock.csv
├── src/
│   ├── __init__.py
│   ├── ai_brief.py
│   ├── alerts.py
│   ├── calculator.py
│   ├── engine.py
│   └── loader.py
├── tests/
│   ├── test_engine.py
│   ├── test_m1_loader.py
│   ├── test_m2_calculator.py
│   ├── test_m3_alerts.py
│   ├── test_m5_e2e.py
│   └── test_m6_ai_guard.py
├── app.py
├── DEMO_RUNBOOK.md
├── MEDIFUND_AI_Implementation_Roadmap.md
├── README.md
├── requirements.txt
└── .gitignore
```

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On macOS/Linux, create the virtual environment with `python3 -m venv .venv` and
replace `.venv\Scripts\python.exe` with `.venv/bin/python`.

## Test and compile checks

Run the full deterministic + headless UI test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Compile-check the application and all source modules:

```powershell
.\.venv\Scripts\python.exe -m py_compile app.py src\__init__.py src\ai_brief.py src\alerts.py src\calculator.py src\engine.py src\loader.py
```

## Run the dashboard

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed by Streamlit (normally `http://localhost:8501`).

## Optional AI executive brief

The dashboard works fully offline out of the box. With no AI configuration, the
executive brief panel uses the deterministic rule-based template (English or Urdu)
and displays the badge **“AI Advisory Only — Human Approval Required”**.

To enable optional API-backed narrative generation, set a feature flag and key in
your local shell only (never commit keys):

```powershell
$env:MEDIFUND_AI_ENABLED = "true"
$env:MEDIFUND_AI_API_KEY = "<your-api-key>"
# Optional for OpenAI-compatible/Gemini-compatible endpoints:
# $env:MEDIFUND_AI_API_URL = "https://api.openai.com/v1/chat/completions"
# $env:MEDIFUND_AI_MODEL = "gpt-4o-mini"
# $env:MEDIFUND_AI_TIMEOUT = "3.0"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

`OPENAI_API_KEY` and `GEMINI_API_KEY` are also recognized as fallback key variable
names. If the provider is offline, times out, or returns an invalid/empty response,
the brief falls back automatically to deterministic templates. AI output never
mutates budgets, exposure percentages, statuses, stock days, orders, or the audit
log; human approval is required for every action.
