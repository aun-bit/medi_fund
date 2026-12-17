# MEDIFUND AI — OpenCode MVP Build & Testing Specification (Canonical)

**Canonical Location:** `medi_fund/OPENCODE_MVP_PLAN.md` *(Delete any duplicate copy outside the repo root to avoid drift and reference this file from `README.md`.)*

**Target Agent:** OpenCode (CLI / Coding Agent)

**Project Scope:** Finance • Medicine • Procurement *(Strictly NO Contracts, Utilities, or Payroll)*

**Tech Stack:** Python 3.10+, Pandas, Streamlit *(native Streamlit charts only—no Matplotlib/Plotly needed)*, Pytest

**Core Rule:** Deterministic Python math for all financial calculations and alerts. AI is strictly optional for plain-language summaries (with rule-based template fallbacks).

**Unit Convention (STRICT):** All numeric monetary values in CSVs, code, and formulas are stored in **PKR Millions** (e.g., `100.0` = Rs. 100 million). Every dashboard table, KPI, chart label, and alert banner **must** explicitly display `(Rs. Million)` or `Rs. X.XM`.

---

## 📁 Required Project Structure

Standardize the workspace inside the `medi_fund` repo root so imports (`from src...`) and `python -m pytest -v` work reliably without extra packaging:

```text
medi_fund/
├── data/
│   ├── finance.csv
│   ├── procurement_orders.csv
│   └── medicine_stock.csv
├── src/
│   ├── __init__.py
│   ├── loader.py          # CSV loading & strict ValueError validation
│   ├── engine.py          # Non-duplicating commitment accounting & stock-days math
│   └── alerts.py          # Color alert rules, stock flags, & summary templates
├── tests/
│   └── test_engine.py     # Automated pytest suite verifying all business & edge-case rules
├── app.py                 # Single-file Streamlit dashboard
├── requirements.txt       # pandas, streamlit, pytest
├── OPENCODE_MVP_PLAN.md   # This canonical specification
└── README.md              # Links to OPENCODE_MVP_PLAN.md and run instructions
```

---

## 🗄️ Exact CSV Schemas & Seed Data (PKR Millions)

### 1. `data/finance.csv`

Columns: `account_code,head_of_account,revised_budget_pkr_m,cash_released_pkr_m,prior_year_liability_pkr_m,last_updated`

```csv
account_code,head_of_account,revised_budget_pkr_m,cash_released_pkr_m,prior_year_liability_pkr_m,last_updated
MED-001,Essential Medicines,100.0,85.0,0.0,2026-12-17
MED-002,General Medicines,80.0,70.0,0.0,2026-12-17
EMG-003,Emergency Consumables,50.0,45.0,0.0,2026-12-17
```

### 2. `data/procurement_orders.csv`

Columns: `po_id,account_code,item_name,vendor,order_value_pkr_m,invoice_id,bill_status,paid_amount_pkr_m,order_date`

* **Allowed `bill_status` values (enforced):** `Open Order`, `Unpaid Bill`, `Paid`, `Cancelled`
* **`paid_amount_pkr_m` consistency rule:** Must equal `order_value_pkr_m` when `bill_status == "Paid"`, and `0.0` for `Open Order`, `Unpaid Bill`, and `Cancelled`.
* **`invoice_id` rule:** May be blank/null for `Open Order` or `Cancelled`; duplicate checks **ignore** null/empty `invoice_id` values.

Seed data *(Essential Medicines = Rs. 60.0M Paid + Rs. 20.0M Unpaid + Rs. 15.0M Open = Rs. 95.0M / 95.0% Orange)*:

```csv
po_id,account_code,item_name,vendor,order_value_pkr_m,invoice_id,bill_status,paid_amount_pkr_m,order_date
PO-101,MED-001,IV Antibiotics Batch A,Alpha Pharma,60.0,INV-501,Paid,60.0,2026-11-01
PO-102,MED-001,Emergency Insulin Supply,Beta Meds,20.0,INV-502,Unpaid Bill,0.0,2026-11-20
PO-103,MED-001,Cardiac Emergency Kits,Gamma Health,15.0,,Open Order,0.0,2026-12-10
PO-201,MED-002,Analgesics & Antipyretics,Alpha Pharma,40.0,INV-503,Paid,40.0,2026-11-05
PO-202,MED-002,Oral Rehydration Salts,Delta Care,10.0,INV-504,Unpaid Bill,0.0,2026-11-25
PO-203,MED-002,Vitamin Supplements,Beta Meds,15.0,,Open Order,0.0,2026-12-12
PO-301,EMG-003,Oxygen Cylinders Refill,OxyCorp,30.0,INV-505,Paid,30.0,2026-11-10
PO-302,EMG-003,Sterile Gauze & Bandages,Gamma Health,8.0,INV-506,Unpaid Bill,0.0,2026-11-28
PO-303,EMG-003,Surgical Gloves,Delta Care,7.0,,Open Order,0.0,2026-12-14
```

### 3. `data/medicine_stock.csv`

Columns: `item_id,item_name,account_code,usable_stock_units,avg_daily_consumption,expiry_date,priority_tier`

* **Allowed `priority_tier` values (enforced):** `Critical`, `High`, `Routine`, `Deferrable`

Seed data *(includes **3.0 stock days** for Critical item `ITEM-01`)*:

```csv
item_id,item_name,account_code,usable_stock_units,avg_daily_consumption,expiry_date,priority_tier
ITEM-01,Emergency Oxygen / Insulin,MED-001,300,100,2027-06-30,Critical
ITEM-02,IV Antibiotics Batch A,MED-001,1200,150,2027-08-15,High
ITEM-03,Analgesics & Antipyretics,MED-002,2500,100,2027-12-01,Routine
ITEM-04,Sterile Gauze & Bandages,EMG-003,400,80,2027-09-10,High
```

---

## 🔒 Validation & Error Contract (Explicit)

All validation functions in `src/loader.py` and mutation functions in `src/engine.py` follow one consistent contract: **raise `ValueError` with a clear, user-readable message on invalid data**. Never silently swallow bad rows.

1. **Required columns check:** Missing any required column in any CSV raises `ValueError("Missing required columns: ...")`.
2. **Referential integrity:** Both `procurement_orders.account_code` **and** `medicine_stock.account_code` must exist in `finance.account_code`; otherwise raise `ValueError`.
3. **Duplicates:**
   * Duplicate `po_id` → raise `ValueError`.
   * Duplicate non-empty `invoice_id` (strip whitespace; ignore `NaN` and `""`) → raise `ValueError`.
   * Duplicate `item_id` in `medicine_stock.csv` → raise `ValueError`.
4. **Numeric & status checks:**
   * `order_value_pkr_m` must be numeric and `> 0`; `paid_amount_pkr_m` must be numeric and `>= 0`.
   * `bill_status` must be in `{"Open Order", "Unpaid Bill", "Paid", "Cancelled"}`.
   * `paid_amount_pkr_m` must equal `order_value_pkr_m` when `bill_status == "Paid"` and `0.0` otherwise.
   * `usable_stock_units` and `avg_daily_consumption` must be numeric and `>= 0`.
   * `order_date`, `expiry_date`, and `last_updated` must parse as valid ISO dates (`YYYY-MM-DD`).
5. **Zero/missing budget:** Allowed in `finance.csv` so the engine can demonstrate safe handling (`Exposure_Pct = None`, status = `"Review"`) without dividing by zero.

---

## 🚀 MVP Milestones & OpenCode Instructions

### Milestone 1: Project Scaffold, Data Files & Requirements

* **Tasks:** Create `requirements.txt` (`pandas`, `streamlit`, `pytest`), `src/__init__.py`, `data/*.csv` with the exact schemas above, and a brief `README.md` referencing `OPENCODE_MVP_PLAN.md`.
* **Test Gate:** Dependencies install cleanly via `python -m pip install -r requirements.txt` and all 3 CSVs load without column errors.

### Milestone 2: Data Loader & Validation (`src/loader.py`)

* **Functions:**
  * `load_data(data_dir: str = "data") -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]`
  * `validate_finance(finance_df: pd.DataFrame) -> pd.DataFrame` *(raises `ValueError` on missing columns/duplicate `account_code`/invalid dates; allows zero/NaN budget for Review flagging)*
  * `validate_orders(orders_df: pd.DataFrame, valid_account_codes: set[str]) -> pd.DataFrame` *(enforces all schema, status, paid-amount, non-empty invoice duplicate, and PO duplicate rules)*
  * `validate_stock(stock_df: pd.DataFrame, valid_account_codes: set[str]) -> pd.DataFrame` *(enforces required columns, duplicate `item_id`, allowed `priority_tier`, numeric non-negative values, and valid `account_code`)*
* **Test Gate:** Invalid columns, unknown statuses, duplicate PO/invoice IDs, and bad `account_code` in orders or stock all raise `ValueError`.

### Milestone 3: Core Calculation Engine (`src/engine.py`)

* **Formulas (Exact):**
  * Exclude rows where `bill_status == "Cancelled"`. Raise `ValueError` if an unknown `bill_status` is encountered.
  * `Paid = sum(order_value_pkr_m where bill_status == "Paid")`
  * `Unpaid_Bills = sum(order_value_pkr_m where bill_status == "Unpaid Bill")`
  * `Open_Orders = sum(order_value_pkr_m where bill_status == "Open Order")`
  * `Budget_Exposure = Paid + Unpaid_Bills + Open_Orders`
  * `Uncommitted_Budget = revised_budget_pkr_m - Budget_Exposure`
  * `Exposure_Pct = (Budget_Exposure / revised_budget_pkr_m) * 100` *(If budget is `NaN` or `<= 0`, set `Exposure_Pct = None` — never divide by zero.)*
  * `Stock_Days = usable_stock_units / avg_daily_consumption` *(If consumption is `NaN` or `<= 0`, set `Stock_Days = None` — never divide by zero.)*
* **Functions:**
  1. `calculate_budget_summary(finance_df, orders_df) -> pd.DataFrame`
  2. `calculate_stock_risk(stock_df) -> pd.DataFrame` *(sorted ascending by `Stock_Days`, with `None` values placed last)*
  3. `add_purchase_order(orders_df, new_po_dict, valid_account_codes) -> pd.DataFrame` *(validates via `validate_orders` before appending; raises `ValueError` on duplicate `po_id`, duplicate non-empty `invoice_id`, missing fields, invalid status, or bad `account_code`)*
  4. `transition_bill_to_paid(orders_df, po_id) -> pd.DataFrame` *(preconditions: `po_id` must exist **and** have `bill_status == "Unpaid Bill"`; otherwise raise `ValueError`. On success, sets `bill_status = "Paid"` and `paid_amount_pkr_m = order_value_pkr_m`.)*

### Milestone 4: Alert Rules & Summary Generator (`src/alerts.py`)

* **Budget Alert Thresholds (`Status`):**
  * `Exposure_Pct is None` → `Review` (`Missing or zero budget`)
  * `Exposure_Pct < 80` → `Green` (`Routine monitoring`)
  * `80 <= Exposure_Pct < 90` → `Amber` (`Review upcoming procurement needs`)
  * `90 <= Exposure_Pct < 100` → `Orange` (`Notify Finance and department head`)
  * `Exposure_Pct == 100` → `Red` (`Budget exhausted — escalate before new commitments`)
  * `Exposure_Pct > 100` → `Red` (`Budget exceeded — immediate escalation required`)
* **Stock Risk Status (`Stock_Status`):**
  * `Stock_Days is None` → `No Consumption Data` *(neutral gray badge; if `priority_tier == "Critical"`, append `"(Review)"`)*
  * `priority_tier == "Critical"` and `Stock_Days <= 5.0` → `Critical Stock Alert` *(red badge)*
  * Otherwise → `Adequate` *(green badge)*
* **Management Summary Rules:**
  * `generate_management_summary(summary_df, stock_df) -> list[str]` returns deduplicated plain-language recommendations ordered by urgency:
    1. `Red` budget accounts (include Rs. million overcommitment or exhaustion)
    2. `Critical Stock Alert` items (include exact `Stock_Days`)
    3. `Orange` and `Review` budget accounts
    4. If none triggered, return `["All accounts and essential medicine stock are within normal thresholds."]`

### Milestone 5: Streamlit Dashboard (`app.py`)

* **Required UI Components:**
  1. **Header & Timestamp:** Title *"MEDIFUND AI — Finance, Medicine & Procurement Monitor (Rs. Million)"* + `last_updated_at` timestamp (initialized on CSV load and updated on every successful form mutation).
  2. **Top KPI Row:** Total Revised Budget (Rs. M), Total Exposure (Rs. M), Uncommitted Budget (Rs. M), Critical Stock Alerts count.
  3. **Alert Banners:** Color-coded banners for `Red`, `Orange`, `Review`, and `Critical Stock Alert`.
  4. **Budget Summary Table & Native Bar Chart:** Show `Head of Account`, `Budget (Rs. M)`, `Paid`, `Unpaid Bills`, `Open Orders`, `Exposure %`, `Status`; render exposure using native `st.bar_chart` (no external charting dependency required).
  5. **Medicine Stock-Days Table:** Sorted lowest days remaining first; clearly label `No Consumption Data` and highlight `Critical Stock Alert` rows.
  6. **Interactive Sidebar Controls (with `try/except ValueError` UI error handling):**
     * **Add New Purchase Order Form** → calls `add_purchase_order()`; displays `st.error(str(e))` on invalid/duplicate submission without mutating state.
     * **Mark Unpaid Bill as Paid Form** → dropdown of `Unpaid Bill` PO IDs calling `transition_bill_to_paid()`; displays `st.error(str(e))` on invalid state.
     * **Reset Demo Data Button** → reloads original CSVs and updates `last_updated_at`.
  7. **Management Recommendations Panel:** Renders `generate_management_summary()`.

---

## 🧪 Automated Test Suite (`tests/test_engine.py`)

OpenCode **must** create and run `python -m pytest -v` from the `medi_fund/` root and verify **100% pass** on all 11 tests:

1. `test_baseline_med001_exposure`: `calculate_budget_summary` returns `MED-001` exposure `95.0`, uncommitted `5.0`, exposure % `95.0`, status `Orange`.
2. `test_add_po_triggers_red_alert`: `add_purchase_order` adds a `10.0` Open Order to `MED-001` → exposure `105.0`, exposure % `105.0`, uncommitted `-5.0`, status `Red`.
3. `test_duplicate_po_and_invoice_rejected`: `add_purchase_order` raises `ValueError` for duplicate `po_id` (`PO-101`) and duplicate non-empty `invoice_id` (`INV-501`), while allowing blank `invoice_id` on new Open Orders.
4. `test_unpaid_to_paid_preserves_total_exposure`: `transition_bill_to_paid` moves `PO-102` (`20.0`) from `Unpaid Bill` to `Paid` → `Paid` becomes `80.0`, `Unpaid` becomes `0.0`, **total exposure stays `95.0`**.
5. `test_transition_rejects_non_unpaid_po`: `transition_bill_to_paid` raises `ValueError` when called with a missing PO, an already `Paid` PO (`PO-101`), an `Open Order` (`PO-103`), or a `Cancelled` PO.
6. `test_cancelled_orders_excluded`: A `Cancelled` order does not contribute to `Paid`, `Unpaid_Bills`, `Open_Orders`, or `Budget_Exposure`.
7. `test_invalid_status_and_missing_column_rejected`: `validate_orders` raises `ValueError` for an unknown `bill_status` or missing required column.
8. `test_stock_account_validation`: `validate_stock` raises `ValueError` when `medicine_stock.account_code` is not in `finance.account_code`.
9. `test_medicine_stock_days_and_critical_flag`: `calculate_stock_risk` computes `ITEM-01` = `3.0` stock days and flags `Critical Stock Alert`.
10. `test_zero_budget_no_division_by_zero`: Account with `revised_budget_pkr_m = 0.0` produces `Exposure_Pct = None` and status `Review` with no exception.
11. `test_zero_consumption_and_summary_output`: Medicine with `avg_daily_consumption = 0` produces `Stock_Days = None` and `No Consumption Data` (no exception), and `generate_management_summary` includes `Red`/`Critical Stock Alert` messages without duplicates.

---

## ✅ Final Verification Commands (Windows / Cross-Platform)

Run from the `medi_fund/` repo root:

```powershell
# 1. Create and activate virtual environment (recommended on Windows)
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
python -m pip install -r requirements.txt

# 3. Run automated test suite (must show 11 passed, 0 failed)
python -m pytest -v

# 4. Syntax/import smoke check
python -m py_compile app.py src/loader.py src/engine.py src/alerts.py

# 5. Launch live web dashboard
streamlit run app.py
```

---

## 🎤 5-Step Judge Demo Checklist

1. Show **Essential Medicines (`MED-001`)** at Rs. 100.0M budget, Rs. 95.0M exposed (**95.0% — Orange**).
2. Submit a new **Rs. 10.0M PO** via the sidebar form.
3. Show the dashboard update instantly to **105.0% (Red)** with a **Rs. 5.0M overcommitment** warning.
4. Point to **Emergency Oxygen / Insulin (`ITEM-01`)** showing **3.0 stock days remaining** with the `Critical Stock Alert` banner.
5. Transition **`PO-102` (Rs. 20.0M Unpaid Bill)** to **Paid** and prove total budget exposure does **not** increase.