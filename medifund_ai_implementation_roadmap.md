# MEDIFUND AI Platform — Complete Engineering Roadmap & Milestone Specification

> **Purpose:** This document is a complete, self-contained technical specification and milestone-based build guide for **MEDIFUND AI**, a real-time hospital financial monitoring, commitment accounting, and patient welfare prioritization web platform scoped strictly to **Finance**, **Medicine**, and **Procurement**. It is structured for direct use with AI coding agents (such as **OpenCode**) so **every single milestone includes both implementation tasks AND automated/manual verification tests** before moving forward.

## 1. System Overview & Core Principles

**MEDIFUND AI** connects three hospital departments—**Finance**, **Medicine**, and **Procurement**—into a colorful, executive-grade live web dashboard that shows true available funds, active commitments, stock-depletion risk, and human-in-the-loop recommendations.

### Non-Negotiable Architectural Rules

1. **Zero AI Dependency in Core Phases (Milestones 1–5):** Data ingestion, schema validation, non-duplicating commitment accounting, stock-day forecasting, alert thresholds, API/state persistence, and the colorful dashboard **must work 100% deterministically without AI**. AI narration/explanations are added in **Milestone 6** behind a feature flag with automatic rule-based template fallbacks.
2. **Strict 3-Department Scope Lock:** Only **Finance**, **Medicine**, and **Procurement** exist in schemas, APIs, tests, and UI. Contracts, utilities, payroll, and wards are excluded from the MVP.
3. **Deterministic Accounting & Zero Double-Counting:** Exact financial math and alert triggers MUST use tested arithmetic—never AI guesses. Moving a record from `Open Order` → `Unpaid Bill` → `Paid` shifts buckets without increasing total exposure; `Cancelled` orders are excluded.
4. **Human-in-the-Loop Governance:** MEDIFUND AI never auto-approves purchases, edits budgets, or releases payments. Clinical staff confirm medicine priority tiers (`Critical`, `High`, `Routine`, `Deferrable`).
5. **Explicit Units & Edge-Case Safety:** All numeric monetary columns (`*_pkr`) store **PKR millions** (e.g., `100.0` = Rs. 100 million) and display `(Rs. Million)` in every table, chart, and alert. Zero/missing budgets map to `Review` (never divide-by-zero); zero/missing consumption maps to `No Consumption Data`.

## 2. Recommended Tech Stack

| Layer | Technology | Purpose |
| ----- | ---------- | ------- |
| **Frontend & Dashboard** | Streamlit + Custom CSS/Plotly/Altair *(or Next.js + Tailwind CSS)* | Vibrant, colorful multi-card executive dashboard, responsive charts, modals, and live forms |
| **Core Engine & Validation** | Python 3.10+ + Pandas | Deterministic CSV/JSON normalization, duplicate checks, commitment math, stock-day forecasting |
| **Testing Framework** | `pytest` | Mandatory automated tests at **every single milestone** |
| **Database / Persistence** | CSV seed files + SQLite/PostgreSQL (optional) | Audit log of PO additions, bill transitions, and management decisions |
| **AI Layer (Milestone 6)** | Gemini API / OpenAI-compatible client (optional) | Plain-language executive briefs & risk summaries with rule-based fallback |

## 3. Standardized CSV Schemas & Normalization Specification

### Seed Datasets (`data/`)

1. **`finance.csv`**: `account_code`, `head_of_account`, `revised_budget_pkr`, `cash_released_pkr`, `prior_year_liability_pkr`, `last_updated`
2. **`procurement_orders.csv`**: `po_id`, `account_code`, `item_name`, `vendor`, `order_value_pkr`, `invoice_id`, `bill_status`, `paid_amount_pkr`, `order_date`
   * Allowed `bill_status`: `Open Order`, `Unpaid Bill`, `Paid`, `Cancelled`
   * Consistency rule: `Paid` requires `paid_amount_pkr == order_value_pkr`; non-`Paid` requires `paid_amount_pkr == 0.0`.
3. **`medicine_stock.csv`**: `item_id`, `item_name`, `account_code`, `usable_stock_units`, `avg_daily_consumption`, `expiry_date`, `priority_tier`
   * Allowed `priority_tier`: `Critical`, `High`, `Routine`, `Deferrable`

### Validation & Quarantine Rules

* **Hard Reject (`ValueError`):** Missing required columns, blank/duplicate `po_id`, duplicate **non-empty** `invoice_id` (blank/null `invoice_id` ignored), unknown `account_code` in orders OR stock, unknown `bill_status`, negative/non-numeric amounts, or `paid_amount_pkr` mismatch.
* **Non-Blocking Flags:** Zero/missing `revised_budget_pkr` → `Status = "Review"`; zero/missing `avg_daily_consumption` → `Stock_Status = "No Consumption Data"`.

## 4. Database / Persistence Schema (SQL / PostgreSQL)

```sql
CREATE TABLE finance_accounts (
  account_code TEXT PRIMARY KEY,
  head_of_account TEXT NOT NULL,
  revised_budget_pkr NUMERIC(12,2) NOT NULL CHECK (revised_budget_pkr >= 0),
  cash_released_pkr NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (cash_released_pkr >= 0),
  prior_year_liability_pkr NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (prior_year_liability_pkr >= 0),
  last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE procurement_orders (
  po_id TEXT PRIMARY KEY,
  account_code TEXT NOT NULL REFERENCES finance_accounts(account_code),
  item_name TEXT NOT NULL,
  vendor TEXT NOT NULL,
  order_value_pkr NUMERIC(12,2) NOT NULL CHECK (order_value_pkr >= 0),
  invoice_id TEXT,
  bill_status TEXT NOT NULL CHECK (bill_status IN ('Open Order', 'Unpaid Bill', 'Paid', 'Cancelled')),
  paid_amount_pkr NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (paid_amount_pkr >= 0),
  order_date DATE NOT NULL
);

CREATE TABLE medicine_stock (
  item_id TEXT PRIMARY KEY,
  item_name TEXT NOT NULL,
  account_code TEXT NOT NULL REFERENCES finance_accounts(account_code),
  usable_stock_units NUMERIC(12,2) NOT NULL CHECK (usable_stock_units >= 0),
  avg_daily_consumption NUMERIC(12,2) NOT NULL CHECK (avg_daily_consumption >= 0),
  expiry_date DATE NOT NULL,
  priority_tier TEXT NOT NULL CHECK (priority_tier IN ('Critical', 'High', 'Routine', 'Deferrable'))
);

CREATE TABLE decision_audit_log (
  id SERIAL PRIMARY KEY,
  action_type TEXT NOT NULL,
  reference_id TEXT NOT NULL,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

## 5. Step-by-Step Build Milestones (With Testing on EVERY Milestone)

### Milestone 1: Project Scaffold, Seed Data & Schema Loader
**Goal:** Set up the canonical `medifund_ai/` layout, 3 seed CSVs, and strict validation loader (`src/loader.py`).

**Tasks:**
1. Create `data/finance.csv`, `data/procurement_orders.csv`, and `data/medicine_stock.csv` scoped strictly to Finance, Medicine, and Procurement.
2. Implement `validate_finance`, `validate_orders`, `validate_stock`, and `load_data` raising `ValueError` on bad schemas, duplicates, unknown `account_code`s, or `paid_amount_pkr` mismatches.
3. Ignore empty/null `invoice_id` during duplicate-invoice checks.

**Milestone 1 Tests & Verification:**
* **Automated (`pytest`):** `test_load_seed_data_valid`, `test_missing_column_raises`, `test_duplicate_po_rejected`, `test_duplicate_nonempty_invoice_rejected`, `test_blank_invoices_allowed`, `test_stock_unknown_account_rejected`, `test_paid_amount_mismatch_rejected`.
* **Command:** `python -m pytest tests/test_m1_loader.py -v`
* **Pass Gate:** 100% pass with zero warnings on seed CSVs.

---

### Milestone 2: Deterministic Commitment Accounting & Stock Engine
**Goal:** Build `src/calculator.py` with non-duplicating exposure formulas, `Cancelled` exclusion, `transition_bill_to_paid` guards, and stock-day forecasting.

**Tasks:**
1. Implement `compute_budget_summary(finance_df, orders_df)` using `Paid + Unpaid_Bills + Open_Orders` (excluding `Cancelled`).
2. Implement `compute_stock_days(stock_df)` returning `Stock_Days` and `Stock_Status` (`Critical Low Stock`, `Low Stock`, `Adequate`, `No Consumption Data`).
3. Implement `add_purchase_order` and `transition_bill_to_paid` (rejecting missing, `Paid`, `Cancelled`, or `Open Order` POs).

**Milestone 2 Tests & Verification:**
* **Automated (`pytest`):** `test_med001_seed_95_orange`, `test_add_po_triggers_105_red`, `test_unpaid_to_paid_preserves_exposure`, `test_transition_rejects_non_unpaid`, `test_cancelled_excluded`, `test_zero_budget_review`, `test_zero_consumption_no_data`, `test_critical_stock_3_days`.
* **Command:** `python -m pytest tests/test_m2_calculator.py -v`
* **Pass Gate:** Exact match on `MED-001` (`95.0%`, `Orange`), `ITEM-01` (`3.0` days), and zero-exposure-change payment transition.

---

### Milestone 3: Alert Rules & Management Summary Engine
**Goal:** Build `src/alerts.py` generating prioritized, deduplicated, human-readable alerts for budget stress and critical stock risk.

**Tasks:**
1. Map exposure percentages: Green `<80%`, Amber `80–89.99%`, Orange `90–99.99%`, Red `>=100%`, Review for missing/zero budget.
2. Generate `CRITICAL STOCK` alerts for `priority_tier == "Critical"` with `Stock_Days <= 5.0` and `DATA FLAG` for zero/missing consumption on `Critical` items.
3. Implement `generate_management_summary(summary_df, stock_df) -> list[str]`.

**Milestone 3 Tests & Verification:**
* **Automated (`pytest`):** `test_orange_and_critical_alerts_present`, `test_red_alert_shows_shortfall`, `test_all_clear_when_healthy`, `test_no_duplicate_alerts`.
* **Command:** `python -m pytest tests/test_m3_alerts.py -v`
* **Pass Gate:** Every alert includes unit `(Rs. ...M)` and actionable review guidance.

---

### Milestone 4: Vibrant, Colorful Web Dashboard UI
**Goal:** Build a visually rich, high-contrast, colorful executive web dashboard (gradients, elevated KPI cards, department badges, interactive bar & stacked charts, color-coded status pills, stock-days progress bars, and CSV/JSON export).

**Tasks:**
1. Design a cohesive **Clinical FinTech palette**: Electric Cobalt (`#2563EB`), Emerald Mint (`#10B981`), Amber Gold (`#F59E0B`), Sunset Coral (`#F97316`), Crimson Alert (`#EF4444`), and Violet Accent (`#7C3AED`) on a crisp soft-slate canvas.
2. Render KPI hero cards, Horizontal Budget Exposure chart (with `100%` dashed threshold line), Department Commitment Breakdown chart, and Medicine Stock Runway cards.
3. Add Department filter chips (`All`, `Finance`, `Medicine`, `Procurement`), search/filter on POs, and downloadable audit report export.

**Milestone 4 Tests & Verification:**
* **Automated (UI/Render check):** Verify zero console/runtime errors, all 3 departments rendered, `(Rs. Million)` unit labels present, and `100%` threshold marker visible.
* **Manual/Visual Gate:** Desktop (`1440px`) and mobile (`390px`) screenshot check confirming contrast, legibility, and no overlapping cards.

---

### Milestone 5: Interactive Mutations, Audit Trail & End-to-End Integration
**Goal:** Wire live PO creation, `Unpaid Bill` → `Paid` state transitions, validation error toasts, timestamp updates, and session audit logging into the dashboard.

**Tasks:**
1. Connect "Add New Purchase Order" form with client + server validation (rejecting duplicate `po_id` or `invoice_id` with clear error banners).
2. Connect "Mark Unpaid Bill as Paid" control and record every action in `decision_audit_log` / session history.
3. Verify sub-5-second refresh after accepted mutations and provide a 1-click "Reset to Seed Data" demo button.

**Milestone 5 Tests & Verification:**
* **Automated (`pytest` + E2E):** `test_full_demo_flow_95_to_105_to_paid`, `test_ui_duplicate_invoice_shows_error`, `test_reset_restores_seed_state`.
* **Command:** `python -m pytest -v`
* **Pass Gate:** All 5 judge-demo steps succeed live in under 5 seconds per action.

---

### Milestone 6: Optional AI Executive Briefs & Safety Guardrails
**Goal:** Add an optional AI summary drawer/panel that explains verified metrics in plain English (plus bilingual English/Urdu toggle) while strictly enforcing deterministic math and fallback templates.

**Tasks:**
1. Pass only pre-computed `summary_df` and `stock_df` aggregates to the optional AI summarizer; never allow AI to mutate balances or approve orders.
2. Provide instant rule-based template fallback when offline or no API key is set.
3. Add a visible "AI Advisory Only — Human Approval Required" disclaimer badge.

**Milestone 6 Tests & Verification:**
* **Automated (`pytest`):** `test_fallback_summary_without_api_key`, `test_ai_cannot_override_status_or_exposure`.
* **Command:** `python -m pytest tests/test_m6_ai_guard.py -v`
* **Pass Gate:** Works identically offline and online; zero math drift.

## 6. Prompt Template for Giving This Roadmap to OpenCode

```text
Read MEDIFUND_AI_Implementation_Roadmap.md completely. Build MEDIFUND AI strictly scoped to Finance, Medicine, and Procurement in milestone order (Milestones 1 through 6).

Rules:
1. Keep Milestones 1–5 100% deterministic with zero AI dependency.
2. Enforce PKR-million numeric units, non-duplicating commitment accounting, Cancelled exclusion, and ValueError validation contracts.
3. Run and pass the milestone's pytest/verification suite BEFORE starting the next milestone.
4. Make the web dashboard visually vibrant and colorful (gradient KPI cards, color-coded status badges, interactive charts, stock-runway bars, and audit log).
5. Start with Milestone 1, create tests/test_m1_loader.py, run python -m pytest tests/test_m1_loader.py -v, and wait for my confirmation before Milestone 2.
```