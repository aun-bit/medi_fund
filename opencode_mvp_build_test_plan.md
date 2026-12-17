# MEDIFUND AI — OpenCode MVP Build & Testing Specification

**Target Agent:** OpenCode (CLI / Coding Agent)  
**Project Scope:** Finance • Medicine • Procurement (Strictly NO Contracts, Utilities, or Payroll)  
**Tech Stack:** Python 3.10+, Pandas, Streamlit, Matplotlib/Plotly (optional), Pytest  
**Core Rule:** Deterministic Python math for all financial calculations and alerts. AI is strictly optional for plain-language summaries (with rule-based template fallbacks).

---

## 📁 Required Project Structure

OpenCode should generate the following minimal, clean directory layout:

```text
medifund_ai/
├── data/
│   ├── finance.csv
│   ├── procurement_orders.csv
│   └── medicine_stock.csv
├── src/
│   ├── __init__.py
│   ├── loader.py          # CSV loading & data validation
│   ├── engine.py          # Non-duplicating commitment accounting & stock-days math
│   └── alerts.py          # Color alert rules, low-stock flags, & summary templates
├── tests/
│   └── test_engine.py     # Automated pytest suite verifying all business rules
├── app.py                 # Single-file Streamlit dashboard
└── requirements.txt       # pandas, streamlit, pytest
```

---

## 🗄️ Exact CSV Schemas (Milestone 1 Baseline)

### 1. `data/finance.csv`
Columns: `account_code,head_of_account,revised_budget_pkr,cash_released_pkr,prior_year_liability_pkr,last_updated`

Seed Data (amounts in PKR / Rs. Million for easy demo readability, or full PKR—keep consistent across all files; below uses **Rs. Million**):
```csv
account_code,head_of_account,revised_budget_pkr,cash_released_pkr,prior_year_liability_pkr,last_updated
MED-001,Essential Medicines,100.0,85.0,0.0,2026-12-17
MED-002,General Medicines,80.0,70.0,0.0,2026-12-17
EMG-003,Emergency Consumables,50.0,45.0,0.0,2026-12-17
```

### 2. `data/procurement_orders.csv`
Columns: `po_id,account_code,item_name,vendor,order_value_pkr,invoice_id,bill_status,paid_amount_pkr,order_date`  
Valid `bill_status` values: `Open Order`, `Unpaid Bill`, `Paid`, `Cancelled`

Seed Data (ensuring **Essential Medicines = Rs. 60M Paid + Rs. 20M Unpaid + Rs. 15M Open = Rs. 95M / 95% Orange** initially):
```csv
po_id,account_code,item_name,vendor,order_value_pkr,invoice_id,bill_status,paid_amount_pkr,order_date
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
Valid `priority_tier` values: `Critical`, `High`, `Routine`, `Deferrable`

Seed Data (including **3.0 days stock** for a Critical item):
```csv
item_id,item_name,account_code,usable_stock_units,avg_daily_consumption,expiry_date,priority_tier
ITEM-01,Emergency Oxygen / Insulin,MED-001,300,100,2027-06-30,Critical
ITEM-02,IV Antibiotics Batch A,MED-001,1200,150,2027-08-15,High
ITEM-03,Analgesics & Antipyretics,MED-002,2500,100,2027-12-01,Routine
ITEM-04,Sterile Gauze & Bandages,EMG-003,400,80,2027-09-10,High
```

---

## 🚀 MVP Milestones & OpenCode Instructions

### Milestone 1: Project Scaffold, Data Files & Requirements
* **Goal:** Set up repository structure, `requirements.txt`, and exact seed CSVs.
* **Tasks:**
  1. Create `requirements.txt` with `pandas`, `streamlit`, and `pytest`.
  2. Create `data/finance.csv`, `data/procurement_orders.csv`, and `data/medicine_stock.csv` using the exact schemas and seed data above.
* **Verification / Test Gate:**
  * Run `pip install -r requirements.txt` cleanly.
  * Confirm all 3 CSVs load via `pandas.read_csv()` without null header errors.

---

### Milestone 2: Data Loader & Validation (`src/loader.py`)
* **Goal:** Safely load CSVs and reject bad/duplicate records before calculations run.
* **Tasks:**
  1. Implement `load_data(data_dir="data")` returning `(finance_df, orders_df, stock_df)`.
  2. Implement `validate_orders(orders_df, valid_account_codes)` that checks and flags:
     * Missing or unknown `account_code`
     * Duplicate `po_id`
     * Duplicate non-empty `invoice_id`
  3. Implement `validate_finance(finance_df)` that flags zero or missing `revised_budget_pkr`.
* **Verification / Test Gate (`pytest`):**
  * Duplicate `po_id` or duplicate `invoice_id` raises a validation error or returns a flagged error list.
  * Missing/unknown `account_code` is caught and flagged.

---

### Milestone 3: Core Calculation Engine (`src/engine.py`)
* **Goal:** Implement deterministic, non-duplicating commitment accounting and medicine stock-days math.
* **Formulas (Exact):**
  * Exclude rows where `bill_status == "Cancelled"`.
  * `Paid = sum(order_value_pkr where bill_status == "Paid")`
  * `Unpaid_Bills = sum(order_value_pkr where bill_status == "Unpaid Bill")`
  * `Open_Orders = sum(order_value_pkr where bill_status == "Open Order")`
  * `Budget_Exposure = Paid + Unpaid_Bills + Open_Orders`
  * `Uncommitted_Budget = revised_budget_pkr - Budget_Exposure`
  * `Exposure_Pct = (Budget_Exposure / revised_budget_pkr) * 100` *(If budget <= 0 or NaN, set `Exposure_Pct = None` and flag `"Review Budget"`—NEVER divide by zero.)*
  * `Stock_Days = usable_stock_units / avg_daily_consumption` *(If consumption <= 0 or NaN, set `Stock_Days = None` and flag `"No Consumption Data"`.)*
* **Functions to Implement:**
  1. `calculate_budget_summary(finance_df, orders_df) -> pd.DataFrame`
  2. `calculate_stock_risk(stock_df) -> pd.DataFrame` (sorted ascending by `Stock_Days`)
  3. `add_purchase_order(orders_df, new_po_dict) -> pd.DataFrame` (rejects duplicate `po_id` / `invoice_id`)
  4. `transition_bill_to_paid(orders_df, po_id) -> pd.DataFrame` (moves `Unpaid Bill` → `Paid`, sets `paid_amount_pkr = order_value_pkr`)
* **Verification / Test Gate (`pytest`):**
  * Baseline `MED-001`: Budget `100.0`, Paid `60.0`, Unpaid `20.0`, Open `15.0` → Exposure `95.0` (`95.0%`), Uncommitted `5.0`.
  * Adding a new `10.0` Open Order to `MED-001` → Exposure `105.0` (`105.0%`), Uncommitted `-5.0`.
  * Transitioning `PO-102` (`20.0`, `Unpaid Bill` → `Paid`) → Paid becomes `80.0`, Unpaid becomes `0.0`, **Total Exposure remains `95.0`**.
  * `ITEM-01` (`300` units, `100/day`) → `Stock_Days == 3.0`.
  * Zero budget account → does not raise `ZeroDivisionError`; returns flagged status.

---

### Milestone 4: Alert Rules & Plain-Language Summary (`src/alerts.py`)
* **Goal:** Assign status colors and generate clear, rule-based management recommendations.
* **Alert Thresholds:**
  * `Exposure_Pct < 80` → `Green` (`Routine monitoring`)
  * `80 <= Exposure_Pct < 90` → `Amber` (`Review upcoming procurement needs`)
  * `90 <= Exposure_Pct < 100` → `Orange` (`Notify Finance and department head`)
  * `Exposure_Pct >= 100` → `Red` (`Escalate immediately; distinguish 100% exhausted from >100% exceeded`)
  * `Exposure_Pct is None` → `Review` (`Missing or zero budget`)
* **Stock Risk Rules:**
  * `priority_tier == "Critical"` and `Stock_Days <= 5.0` → `Critical Stock Alert`
* **Summary Generator:**
  * Implement `generate_management_summary(summary_df, stock_df) -> list[str]` returning concise, human-readable alert banners (e.g., combining `MED-001` 105% Red alert with `ITEM-01` 3.0 days stock remaining).

---

### Milestone 5: Streamlit Dashboard (`app.py`)
* **Goal:** Build a clean, single-file interactive dashboard for the live judge demo.
* **Required UI Components:**
  1. **Header & Timestamp:** Title *"MEDIFUND AI — Finance, Medicine & Procurement Monitor"* + last successful update timestamp.
  2. **Top KPI Row:** Total Revised Budget, Total Exposure, Uncommitted Budget, Critical Stock Alerts count.
  3. **Alert Banners:** Color-coded banners for any `Red` / `Orange` accounts and `Critical` low-stock medicines.
  4. **Budget Summary Table & Bar Chart:** Table showing `Head of Account`, `Budget`, `Paid`, `Unpaid Bills`, `Open Orders`, `Exposure %`, `Status`; horizontal/vertical bar chart with a dashed `100%` budget line.
  5. **Medicine Stock-Days Table:** Sorted lowest days remaining first, highlighting `<= 5.0` days in red.
  6. **Interactive Sidebar / Forms (Live Demo Controls):**
     * **Add New Purchase Order Form:** Select account code, item name, vendor, order value, PO ID → appends to `st.session_state.orders_df` (validates duplicates) and refreshes dashboard immediately.
     * **Mark Unpaid Bill as Paid Form:** Select an existing `Unpaid Bill` PO ID → calls `transition_bill_to_paid()` and proves total exposure stays unchanged.
     * **Reset Demo Data Button:** Reloads original CSVs cleanly.
  7. **Management Recommendations Panel:** Displays plain-language guidance from `generate_management_summary()`.

---

## 🧪 Automated Test Suite (`tests/test_engine.py`)

OpenCode **must** create and run `pytest -v` and verify **100% pass** on the following test cases:

1. `test_baseline_med001_exposure`: Assert `MED-001` exposure is `95.0`, uncommitted is `5.0`, exposure % is `95.0`, and status is `Orange`.
2. `test_add_po_triggers_red_alert`: Add a `10.0` Open Order to `MED-001`; assert exposure becomes `105.0`, exposure % is `105.0`, uncommitted is `-5.0`, and status is `Red`.
3. `test_duplicate_po_and_invoice_rejected`: Attempt adding an existing `po_id` (`PO-101`) or `invoice_id` (`INV-501`); assert duplicate is rejected and total exposure does not change.
4. `test_unpaid_to_paid_preserves_total_exposure`: Transition `PO-102` (`20.0`) from `Unpaid Bill` to `Paid`; assert `Paid` increases by `20.0`, `Unpaid` decreases by `20.0`, and **Total Exposure stays exactly `95.0`**.
5. `test_medicine_stock_days_and_critical_flag`: Assert `ITEM-01` has `3.0` stock days remaining and is flagged as a `Critical Stock Alert`.
6. `test_zero_budget_no_division_by_zero`: Pass an account with `revised_budget_pkr = 0.0`; assert no exception is raised and status is `Review`.
7. `test_zero_consumption_no_division_by_zero`: Pass a medicine with `avg_daily_consumption = 0`; assert no exception is raised and stock status is `No Consumption Data`.

---

## ✅ Final Verification Commands for OpenCode

Run these commands in order before declaring the MVP complete:

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run automated tests (must show 7 passed, 0 failed)
pytest -v

# 3. Smoke-test Streamlit app launch (no syntax/import errors)
python -m py_compile app.py src/loader.py src/engine.py src/alerts.py

# 4. Run the live dashboard
streamlit run app.py
```

---

## 🎤 5-Step Judge Demo Checklist (Once App Runs)
1. Show **Essential Medicines (`MED-001`)** at Rs. 100M budget, Rs. 95M exposed (**95% — Orange**).
2. Submit a new **Rs. 10M PO** via the sidebar form.
3. Show the dashboard update instantly to **105% (Red)** with a **Rs. 5M overcommitment** warning.
4. Point to **Emergency Oxygen / Insulin (`ITEM-01`)** showing **3.0 stock days remaining** with the Critical alert banner.
5. Transition **`PO-102` (Rs. 20M Unpaid Bill)** to **Paid** and prove total budget exposure does **not** increase.