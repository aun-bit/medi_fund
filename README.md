# MEDIFUND AI

Finance, Medicine & Procurement monitoring dashboard for a medical funding MVP.
Scope is strictly **finance, medicine, and procurement** (no contracts, utilities, or payroll).

All monetary values in CSVs, code, and formulas are stored in **PKR Millions**
(e.g., `100.0` = Rs. 100 million).

## Canonical specification

See [`OPENCODE_MVP_PLAN.md`](OPENCODE_MVP_PLAN.md) for the full build, validation,
alert, and testing specification.

## Project structure

```text
medi_fund/
├── data/
│   ├── finance.csv
│   ├── procurement_orders.csv
│   └── medicine_stock.csv
├── src/
│   ├── __init__.py
│   ├── loader.py
│   ├── engine.py
│   └── alerts.py
├── tests/
│   └── test_engine.py
├── app.py
├── requirements.txt
├── OPENCODE_MVP_PLAN.md
└── README.md
```

## Quick start (Windows / cross-platform)

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m pytest -v
python -m py_compile app.py src/loader.py src/engine.py src/alerts.py
streamlit run app.py
```

The test suite is expected to pass all 11 tests from the spec.
