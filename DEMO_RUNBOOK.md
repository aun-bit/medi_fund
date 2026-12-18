# MEDIFUND AI — 5-Step Judge Demo Runbook

**Scope:** Finance, Medicine, and Procurement only. **Units:** all monetary values are
in PKR Millions (`Rs. Million` / `Rs. M`).

## Start

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the dashboard in the browser. Every live action below should refresh in under
5 seconds. The **Decision & Validation Audit Log** appears near the bottom of the
dashboard.

## The 5-step judge script

### Step 1 — Baseline: MED-001 at 95% Orange

- Look at the **Department Budget Summary** table and the horizontal exposure chart.
- **MED-001 (Essential Medicines):** revised budget `Rs. 100.00M`; Paid `Rs. 60.00M`
  (PO-101) + Unpaid Bills `Rs. 20.00M` (PO-102) + Open Orders `Rs. 15.00M` (PO-103)
  = **Budget Exposure `Rs. 95.00M` / `95.00%` / Orange**.
- Confirm the **ORANGE — Essential Medicines (MED-001)** alert banner says
  `Rs. 5.00M uncommitted`.
- Baseline KPI cards should show Total Revised Budget `Rs. 230.00M`, Total Exposure
  `Rs. 205.00M`, Total Uncommitted Funds `Rs. 25.00M`, and 1 Critical Low-Stock Item.

### Step 2 — Add PO-104 (Rs. 10.00M) → 105% Red

- In the sidebar **Add New Purchase Order** form, keep/enter:
  - **PO ID:** `PO-104`
  - **Account Code:** `MED-001`
  - **Item Name:** `Emergency Medicine Batch`
  - **Vendor:** `Alpha Pharma`
  - **Invoice ID:** leave blank (optional; any non-empty value must be unique)
  - **Bill Status:** `Open Order`
  - **Order Value (Rs. Million):** `10.00`
- Click **Submit Open Order**.
- Expected result:
  - MED-001 Budget Exposure becomes **`Rs. 105.00M` / `105.00%` / Red** (still Orange
    before submit, Red immediately after).
  - A **RED — Essential Medicines (MED-001)** alert appears with a
    **`Rs. 5.00M` shortfall/overcommitment** and escalation action.
  - Audit log records `ADD_PO` / `PO-104` / `ACCEPTED`.
  - Last Successful Update timestamp refreshes.

### Step 3 — Verify the 3-day Critical Low-Stock alert

- In **Medicine Stock Runway**, locate **ITEM-01 — Emergency Oxygen / Insulin**
  (`MED-001`, `Critical` tier).
- Confirm usable stock `300` units ÷ average daily consumption `100` =
  **`3.0` stock days remaining**, shown with a red/critical progress bar and
  **Critical Low Stock** pill.
- Confirm the **CRITICAL STOCK — Emergency Oxygen / Insulin (ITEM-01)** alert banner
  shows `3.0 stock days remaining` and the immediate resupply/escalation action.
- Confirm the KPI card shows **Critical Low-Stock Items: 1**.

### Step 4 — Mark Unpaid Bill PO-102 as Paid → exposure stays 105%

- In the sidebar **Mark Unpaid Bill as Paid** form, select **`PO-102`**
  (`Unpaid Bill`, `Rs. 20.00M`).
- Click **Mark as Paid**.
- Expected result:
  - PO-102 status changes to **Paid**, with `paid_amount_pkr` = `Rs. 20.00M`.
  - MED-001 bucket shift: Paid `60.00 → 80.00`, Unpaid Bills `20.00 → 0.00`,
    Open Orders remains `25.00` (15.00 original + 10.00 PO-104).
  - **Total Budget Exposure remains exactly `Rs. 105.00M` / `105.00%` / Red** —
    paying an existing unpaid bill moves exposure between buckets without increasing
    total exposure or double-counting.
  - Audit log adds `MARK_PAID` / `PO-102` / `ACCEPTED` with the note that total
    `Budget_Exposure` is unchanged.

### Step 5 — Reset to Seed Data

- Click **Reset to Seed Data** in the sidebar.
- Expected result:
  - Orders, finance, and stock data reload from the canonical `data/*.csv` seeds;
    PO-104 is gone and PO-102 is back to `Unpaid Bill`.
  - Session **Decision & Validation Audit Log is cleared** (shows the empty-state
    message).
  - Filter/search controls reset (`Department/Account Filter = All`,
    search and status filters reset).
  - MED-001 returns to **`95.00%` / Orange**, Total Exposure returns to
    `Rs. 205.00M`, and Last Successful Update refreshes.
  - The demo can now be repeated from Step 1.

## Offline fallback note

- The dashboard is **fully functional offline**: M1–M5 accounting, alerts, live
  mutations, reset flow, and CSV exports are 100% deterministic and never require
  AI or internet access.
- The **Optional AI Executive Brief** panel always shows the badge
  **“AI Advisory Only — Human Approval Required”**.
- With no `MEDIFUND_AI_ENABLED`/API key configured, or if the optional provider is
  unreachable/times out, it automatically uses the deterministic English/Urdu
  rule-based template. The source badge reads **Deterministic Rule-Based Fallback**.
- AI narrative is advisory only and cannot modify budgets, exposure percentages,
  alert statuses, stock days, orders, or approve/pay purchase orders.
