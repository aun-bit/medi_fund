# MEDIFUND AI — Executive Summary

Generated: 2026-12-18T21:42:55+00:00  
Scope: Pakistan-only healthcare capacity, FY 2026-27 budget/cash-release reconciliation, inventory and procurement evaluation  
Audited source reports: `reports/budget_audit.json`, `reports/ops_analytics.json`  
Units: PKR millions for budget, release, commitment, expenditure, payable and vendor bid values; PKR for SKU stock values; rates in percent.

## Executive Snapshot

### Finance, Ledger & Payables

| Metric | Value | Source Report | Verification |
| :--- | ---: | :--- | :---: |
| Approved Budget (Rs. M) | 669.8000 | `budget_audit.json` | PASS |
| Revised Budget (Rs. M) | 684.6000 | `budget_audit.json` | PASS |
| Cash Releases (Rs. M) | 434.0100 | `budget_audit.json` | PASS |
| Cash Release / Revised Budget Ratio | 63.40% | `budget_audit.json` | PASS |
| Release Lag (Rs. M) | 250.5900 | `budget_audit.json` | PASS |
| Release Lag (%) | 36.60% | `budget_audit.json` | PASS |
| Monthly Ledger Releases (Rs. M) | 434.0095 | `budget_audit.json` | PASS |
| Committed (Rs. M) | 399.8486 | `budget_audit.json` | PASS |
| Actual Expenditure (Rs. M) | 362.6477 | `budget_audit.json` | PASS |
| Uncommitted Release (Rs. M) | 34.1609 | `budget_audit.json` | PASS |
| Commitment Overrun Rows | 51 | `budget_audit.json` | PASS |
| Commitment Overrun Amount (Rs. M) | 2.8268 | `budget_audit.json` | PASS |
| PO Value (Rs. M) | 1441.2400 | `budget_audit.json` | PASS |
| Paid (Rs. M) | 887.3000 | `budget_audit.json` | PASS |
| Payable Exposure (Rs. M) | 553.9400 | `budget_audit.json` | PASS |
| Facilities | 50 | `budget_audit.json` | PASS |
| Purchase Orders | 200 | `budget_audit.json` | PASS |
| Payable POs | 127 | `budget_audit.json` | PASS |

### Supply Chain

| Metric | Value | Source Report | Verification |
| :--- | ---: | :--- | :---: |
| SKUs Monitored | 50 | `ops_analytics.json` | PASS |
| Reorder-Point Alert SKUs | 14 | `ops_analytics.json` | PASS |
| Stock Movement Rows | 1,800 | `ops_analytics.json` | PASS |
| Total Qty Ordered | 209,712 | `ops_analytics.json` | PASS |
| Total Stock Movement Value (PKR) | 295,013,840.00 | `ops_analytics.json` | PASS |
| Delivered Movements | 1,240 | `ops_analytics.json` | PASS |
| In Transit Movements | 266 | `ops_analytics.json` | PASS |
| Pending Release Movements | 294 | `ops_analytics.json` | PASS |

### Healthcare Capacity

| Metric | Value | Source Report | Verification |
| :--- | ---: | :--- | :---: |
| Facilities | 50 | `ops_analytics.json` | PASS |
| Districts | 15 | `ops_analytics.json` | PASS |
| Total Visits | 1,500 | `ops_analytics.json` | PASS |
| ICU Required Visits | 71 | `ops_analytics.json` | PASS |
| ICU Required Rate | 4.73% | `ops_analytics.json` | PASS |
| 30-Day Readmissions | 95 | `ops_analytics.json` | PASS |
| 30-Day Readmission Rate | 6.33% | `ops_analytics.json` | PASS |
| Vehari District Visits | 240 | `ops_analytics.json` | PASS |
| Vehari District ICU Required | 6 | `ops_analytics.json` | PASS |
| Vehari District 30-Day Readmissions | 11 | `ops_analytics.json` | PASS |
| Mailsi Tehsil Visits | 120 | `ops_analytics.json` | PASS |
| Mailsi Tehsil ICU Required | 3 | `ops_analytics.json` | PASS |
| Mailsi Tehsil 30-Day Readmissions | 4 | `ops_analytics.json` | PASS |

### Procurement

| Metric | Value | Source Report | Verification |
| :--- | ---: | :--- | :---: |
| Vendors | 20 | `ops_analytics.json` | PASS |
| Total Bids | 50 | `ops_analytics.json` | PASS |
| Responsive Bids | 32 | `ops_analytics.json` | PASS |
| Non-Responsive Bids | 18 | `ops_analytics.json` | PASS |
| Responsive Rate | 64.00% | `ops_analytics.json` | PASS |
| Total Bid Value (Rs. M) | 4,208.53 | `ops_analytics.json` | PASS |
| Responsive Bid Value (Rs. M) | 2,627.31 | `ops_analytics.json` | PASS |
| Non-Responsive Bid Value (Rs. M) | 1,581.22 | `ops_analytics.json` | PASS |
| Knockdown Pass | 45 | `ops_analytics.json` | PASS |
| Knockdown Fail | 5 | `ops_analytics.json` | PASS |
| Average Technical Score | 64.30 | `ops_analytics.json` | PASS |

### Data Quality & Reconciliation

| Metric | Value | Source Report | Verification |
| :--- | ---: | :--- | :---: |
| Master Facility Allow-List IDs | 50 | `ops_analytics.json` | PASS |
| Master SKU Allow-List IDs | 50 | `ops_analytics.json` | PASS |
| Master Bid Allow-List IDs | 50 | `ops_analytics.json` | PASS |
| FK Orphan Rows | 0 | `ops_analytics.json` | PASS |
| Budget Reconciliation Checks (Passed / Total) | 21/21 (PASS) | `budget_audit.json` | PASS |
| Ops Analytics Reconciliation Checks (Passed / Total) | 23/23 (PASS) | `ops_analytics.json` | PASS |
| Budget Reconciliation Tolerance (Rs. M) | 0.01 | `budget_audit.json` | PASS |
| All FK Checks Match Master Allow-Lists | PASS | `ops_analytics.json` | PASS |

## Budget, Ledger & Payables by Account Code

| Account | Revised (Rs. M) | Cash Releases (Rs. M) | Cash/Revised (%) | Ledger Releases (Rs. M) | Committed (Rs. M) | Actual Expenditure (Rs. M) | Uncommitted (Rs. M) | Payable Exposure (Rs. M) | Flags |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| A03927 | 658.8000 | 412.6200 | 62.63% | 412.6196 | 380.8419 | 345.4212 | 31.7777 | 349.5700 | RELEASE_LAG, COMMITMENT_OVERRUN, PAYABLE_EXPOSURE |
| A03305 | 2.5000 | 2.3400 | 93.60% | 2.3399 | 2.1896 | 1.9685 | 0.1503 | 24.3600 | RELEASE_LAG, COMMITMENT_OVERRUN, PAYABLE_EXPOSURE |
| A03942 | 23.3000 | 19.0500 | 81.76% | 19.0500 | 16.8171 | 15.2580 | 2.2329 | 180.0100 | RELEASE_LAG, COMMITMENT_OVERRUN, PAYABLE_EXPOSURE |

## Supply-Chain Top At-Risk SKUs

| Rank | SKU | Item | Category | Stock | Reorder Point | Shortfall (%) | Lead Days | Total Qty Ordered | Movement Value (PKR) |
| ---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | PK-SKU-028 | Diagnostics Item 28 | Diagnostics | 81 | 400 | 79.75% | 30 | 5,063 | 4,303,550.00 |
| 2 | PK-SKU-041 | Essential Medicines Item 41 | Essential Medicines | 149 | 400 | 62.75% | 30 | 4,257 | 1,915,650.00 |
| 3 | PK-SKU-048 | Diagnostics Item 48 | Diagnostics | 159 | 400 | 60.25% | 14 | 4,572 | 14,630,400.00 |
| 4 | PK-SKU-004 | Surgical Supplies Item 4 | Surgical Supplies | 84 | 200 | 58.00% | 21 | 3,788 | 3,219,800.00 |
| 5 | PK-SKU-007 | IV & Fluids Item 7 | IV & Fluids | 100 | 200 | 50.00% | 30 | 4,838 | 7,740,800.00 |
| 6 | PK-SKU-010 | Generator & Stores Item 10 | Generator & Stores | 110 | 200 | 45.00% | 21 | 4,322 | 3,673,700.00 |
| 7 | PK-SKU-017 | IV & Fluids Item 17 | IV & Fluids | 223 | 400 | 44.25% | 30 | 4,601 | 2,070,450.00 |
| 8 | PK-SKU-031 | Essential Medicines Item 31 | Essential Medicines | 132 | 200 | 34.00% | 7 | 4,168 | 500,160.00 |
| 9 | PK-SKU-033 | Diagnostics Item 33 | Diagnostics | 135 | 200 | 32.50% | 7 | 3,860 | 3,281,000.00 |
| 10 | PK-SKU-009 | Surgical Supplies Item 9 | Surgical Supplies | 290 | 400 | 27.50% | 7 | 4,059 | 487,080.00 |

## Capacity Callouts: Vehari & Mailsi

| Scope | Facilities | Visits | ICU Required | ICU Rate (%) | 30-Day Readmitted | Readmission Rate (%) | Total Beds | ICU Beds | Oxygen Units |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Vehari District | 8 | 240 | 6 | 2.50% | 11 | 4.58% | 1,680 | 125 | 1,192 |
| Mailsi Tehsil | 4 | 120 | 3 | 2.50% | 4 | 3.33% | 730 | 53 | 554 |
| Vehari Tehsil | 4 | 120 | 3 | 2.50% | 7 | 5.83% | 950 | 72 | 638 |

## Procurement: Lot 1 & Lot 2 Bid Summary

| Lot | Bids | Responsive | Non-Responsive | Responsive (%) | Total Bid (Rs. M) | Responsive Bid (Rs. M) | Non-Responsive Bid (Rs. M) | Avg Technical Score | Knockdown Pass | Knockdown Fail |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lot 1 - Security | 25 | 16 | 9 | 64.00% | 2,004.34 | 1,182.81 | 821.53 | 70.56 | 25 | 0 |
| Lot 2 - Janitorial | 25 | 16 | 9 | 64.00% | 2,204.19 | 1,444.50 | 759.69 | 58.04 | 20 | 5 |

## Account Flags & Reconciliation

- Release-lag accounts: A03927, A03305, A03942
- Commitment-overrun accounts: A03927, A03305, A03942
- Payable-exposure accounts: A03927, A03305, A03942
- Foreign-key integrity: PASS (0 orphan rows against `data/master/` allow-lists).
- Budget reconciliation: PASS (21/21 checks passed; tolerance ±0.01 Rs. M).
- Ops analytics reconciliation: PASS (23/23 checks passed).
- Every numeric headline figure in this summary is read directly from the audited JSON reports and listed in the verification register below; full-cell traceability is in `executive_summary_verification.json`.

## Hand-Off & Fixture Separation

- Audited records remain in schema-locked `data/clean/` canonical CSVs with master allow-lists in `data/master/`.
- Synthetic fixtures are generated only in temporary pytest directories at test runtime and are never written into `data/clean/`; the hand-off bundle isolates them under `synthetic_fixtures/`.
- `scripts/build_handoff_bundle.py` creates `reports/medifund_handoff_bundle.zip` with a SHA-256 `MANIFEST.json` classifying every bundled file as audited data, derived report, pipeline code, test code, or synthetic-fixture documentation.

## Figure Verification Register (Headline Figures)

| ID | Metric | Value | Source Report | JSON Path | Status |
| :--- | :--- | ---: | :--- | :--- | :---: |
| `budget_audit.totals.approved_budget_pkr_million` | Approved Budget (Rs. M) | 669.8000 | `reports/budget_audit.json` | `totals.approved_budget_pkr_million` | PASS |
| `budget_audit.totals.revised_budget_pkr_million` | Revised Budget (Rs. M) | 684.6000 | `reports/budget_audit.json` | `totals.revised_budget_pkr_million` | PASS |
| `budget_audit.totals.cash_releases_pkr_million` | Cash Releases (Rs. M) | 434.0100 | `reports/budget_audit.json` | `totals.cash_releases_pkr_million` | PASS |
| `budget_audit.totals.cash_release_to_revised_ratio` | Cash Release / Revised Budget Ratio | 63.40% | `reports/budget_audit.json` | `totals.cash_release_to_revised_ratio` | PASS |
| `budget_audit.totals.release_lag_pkr_million` | Release Lag (Rs. M) | 250.5900 | `reports/budget_audit.json` | `totals.release_lag_pkr_million` | PASS |
| `budget_audit.totals.release_lag_pct` | Release Lag (%) | 36.60% | `reports/budget_audit.json` | `totals.release_lag_pct` | PASS |
| `budget_audit.totals.monthly_release_pkr_million` | Monthly Ledger Releases (Rs. M) | 434.0095 | `reports/budget_audit.json` | `totals.monthly_release_pkr_million` | PASS |
| `budget_audit.totals.committed_pkr_million` | Committed (Rs. M) | 399.8486 | `reports/budget_audit.json` | `totals.committed_pkr_million` | PASS |
| `budget_audit.totals.actual_expenditure_pkr_million` | Actual Expenditure (Rs. M) | 362.6477 | `reports/budget_audit.json` | `totals.actual_expenditure_pkr_million` | PASS |
| `budget_audit.totals.uncommitted_release_pkr_million` | Uncommitted Release (Rs. M) | 34.1609 | `reports/budget_audit.json` | `totals.uncommitted_release_pkr_million` | PASS |
| `budget_audit.totals.commitment_overrun_row_count` | Commitment Overrun Rows | 51 | `reports/budget_audit.json` | `totals.commitment_overrun_row_count` | PASS |
| `budget_audit.totals.commitment_overrun_amount_pkr_million` | Commitment Overrun Amount (Rs. M) | 2.8268 | `reports/budget_audit.json` | `totals.commitment_overrun_amount_pkr_million` | PASS |
| `budget_audit.totals.po_value_pkr_million` | PO Value (Rs. M) | 1441.2400 | `reports/budget_audit.json` | `totals.po_value_pkr_million` | PASS |
| `budget_audit.totals.paid_pkr_million` | Paid (Rs. M) | 887.3000 | `reports/budget_audit.json` | `totals.paid_pkr_million` | PASS |
| `budget_audit.totals.payable_exposure_pkr_million` | Payable Exposure (Rs. M) | 553.9400 | `reports/budget_audit.json` | `totals.payable_exposure_pkr_million` | PASS |
| `budget_audit.totals.facility_count` | Facilities | 50 | `reports/budget_audit.json` | `totals.facility_count` | PASS |
| `budget_audit.totals.po_count` | Purchase Orders | 200 | `reports/budget_audit.json` | `totals.po_count` | PASS |
| `budget_audit.totals.payable_po_count` | Payable POs | 127 | `reports/budget_audit.json` | `totals.payable_po_count` | PASS |
| `ops_analytics.supply_chain.sku_count` | SKUs Monitored | 50 | `reports/ops_analytics.json` | `supply_chain.sku_count` | PASS |
| `ops_analytics.supply_chain.reorder_alert_count` | Reorder-Point Alert SKUs | 14 | `reports/ops_analytics.json` | `supply_chain.reorder_alert_count` | PASS |
| `ops_analytics.supply_chain.total_stock_movement_count` | Stock Movement Rows | 1,800 | `reports/ops_analytics.json` | `supply_chain.total_stock_movement_count` | PASS |
| `ops_analytics.supply_chain.total_qty_ordered` | Total Qty Ordered | 209,712 | `reports/ops_analytics.json` | `supply_chain.total_qty_ordered` | PASS |
| `ops_analytics.supply_chain.total_stock_movement_value_pkr` | Total Stock Movement Value (PKR) | 295,013,840.00 | `reports/ops_analytics.json` | `supply_chain.total_stock_movement_value_pkr` | PASS |
| `ops_analytics.supply_chain.status_movement_counts.Delivered` | Delivered Movements | 1,240 | `reports/ops_analytics.json` | `supply_chain.status_movement_counts.Delivered` | PASS |
| `ops_analytics.supply_chain.status_movement_counts.In Transit` | In Transit Movements | 266 | `reports/ops_analytics.json` | `supply_chain.status_movement_counts.In Transit` | PASS |
| `ops_analytics.supply_chain.status_movement_counts.Pending Release` | Pending Release Movements | 294 | `reports/ops_analytics.json` | `supply_chain.status_movement_counts.Pending Release` | PASS |
| `ops_analytics.capacity.facility_count` | Facilities | 50 | `reports/ops_analytics.json` | `capacity.facility_count` | PASS |
| `ops_analytics.capacity.district_count` | Districts | 15 | `reports/ops_analytics.json` | `capacity.district_count` | PASS |
| `ops_analytics.capacity.total_visits` | Total Visits | 1,500 | `reports/ops_analytics.json` | `capacity.total_visits` | PASS |
| `ops_analytics.capacity.total_icu_required` | ICU Required Visits | 71 | `reports/ops_analytics.json` | `capacity.total_icu_required` | PASS |
| `ops_analytics.capacity.icu_required_rate_pct` | ICU Required Rate | 4.73% | `reports/ops_analytics.json` | `capacity.icu_required_rate_pct` | PASS |
| `ops_analytics.capacity.total_readmitted_30d` | 30-Day Readmissions | 95 | `reports/ops_analytics.json` | `capacity.total_readmitted_30d` | PASS |
| `ops_analytics.capacity.readmission_rate_pct` | 30-Day Readmission Rate | 6.33% | `reports/ops_analytics.json` | `capacity.readmission_rate_pct` | PASS |
| `ops_analytics.capacity.callouts.vehari_district.visit_count` | Vehari District Visits | 240 | `reports/ops_analytics.json` | `capacity.callouts.vehari_district.visit_count` | PASS |
| `ops_analytics.capacity.callouts.vehari_district.icu_required_count` | Vehari District ICU Required | 6 | `reports/ops_analytics.json` | `capacity.callouts.vehari_district.icu_required_count` | PASS |
| `ops_analytics.capacity.callouts.vehari_district.readmitted_30d_count` | Vehari District 30-Day Readmissions | 11 | `reports/ops_analytics.json` | `capacity.callouts.vehari_district.readmitted_30d_count` | PASS |
| `ops_analytics.capacity.callouts.mailsi_tehsil.visit_count` | Mailsi Tehsil Visits | 120 | `reports/ops_analytics.json` | `capacity.callouts.mailsi_tehsil.visit_count` | PASS |
| `ops_analytics.capacity.callouts.mailsi_tehsil.icu_required_count` | Mailsi Tehsil ICU Required | 3 | `reports/ops_analytics.json` | `capacity.callouts.mailsi_tehsil.icu_required_count` | PASS |
| `ops_analytics.capacity.callouts.mailsi_tehsil.readmitted_30d_count` | Mailsi Tehsil 30-Day Readmissions | 4 | `reports/ops_analytics.json` | `capacity.callouts.mailsi_tehsil.readmitted_30d_count` | PASS |
| `ops_analytics.procurement.vendor_count` | Vendors | 20 | `reports/ops_analytics.json` | `procurement.vendor_count` | PASS |
| `ops_analytics.procurement.total_bids` | Total Bids | 50 | `reports/ops_analytics.json` | `procurement.total_bids` | PASS |
| `ops_analytics.procurement.responsive_count` | Responsive Bids | 32 | `reports/ops_analytics.json` | `procurement.responsive_count` | PASS |
| `ops_analytics.procurement.non_responsive_count` | Non-Responsive Bids | 18 | `reports/ops_analytics.json` | `procurement.non_responsive_count` | PASS |
| `ops_analytics.procurement.responsive_rate_pct` | Responsive Rate | 64.00% | `reports/ops_analytics.json` | `procurement.responsive_rate_pct` | PASS |
| `ops_analytics.procurement.total_bid_value_pkr_million` | Total Bid Value (Rs. M) | 4,208.53 | `reports/ops_analytics.json` | `procurement.total_bid_value_pkr_million` | PASS |
| `ops_analytics.procurement.responsive_bid_value_pkr_million` | Responsive Bid Value (Rs. M) | 2,627.31 | `reports/ops_analytics.json` | `procurement.responsive_bid_value_pkr_million` | PASS |
| `ops_analytics.procurement.non_responsive_bid_value_pkr_million` | Non-Responsive Bid Value (Rs. M) | 1,581.22 | `reports/ops_analytics.json` | `procurement.non_responsive_bid_value_pkr_million` | PASS |
| `ops_analytics.procurement.knockdown_pass_count` | Knockdown Pass | 45 | `reports/ops_analytics.json` | `procurement.knockdown_pass_count` | PASS |
| `ops_analytics.procurement.knockdown_fail_count` | Knockdown Fail | 5 | `reports/ops_analytics.json` | `procurement.knockdown_fail_count` | PASS |
| `ops_analytics.procurement.avg_technical_score` | Average Technical Score | 64.30 | `reports/ops_analytics.json` | `procurement.avg_technical_score` | PASS |
| `ops_analytics.data_quality.master_allowlist_counts.facility_ids` | Master Facility Allow-List IDs | 50 | `reports/ops_analytics.json` | `data_quality.master_allowlist_counts.facility_ids` | PASS |
| `ops_analytics.data_quality.master_allowlist_counts.skus` | Master SKU Allow-List IDs | 50 | `reports/ops_analytics.json` | `data_quality.master_allowlist_counts.skus` | PASS |
| `ops_analytics.data_quality.master_allowlist_counts.bid_ids` | Master Bid Allow-List IDs | 50 | `reports/ops_analytics.json` | `data_quality.master_allowlist_counts.bid_ids` | PASS |
| `ops_analytics.data_quality.foreign_key_checks.sum_field.orphan_rows` | FK Orphan Rows | 0 | `reports/ops_analytics.json` | `data_quality.foreign_key_checks (sum_field)` | PASS |
| `budget_audit.reconciliation.checks.count_where.status` | Budget Reconciliation Checks Passed | 21 | `reports/budget_audit.json` | `reconciliation.checks (count_where)` | PASS |
| `budget_audit.reconciliation.checks.length` | Budget Reconciliation Checks Total | 21 | `reports/budget_audit.json` | `reconciliation.checks (length)` | PASS |
| `ops_analytics.reconciliation.checks.count_where.status` | Ops Analytics Reconciliation Checks Passed | 23 | `reports/ops_analytics.json` | `reconciliation.checks (count_where)` | PASS |
| `ops_analytics.reconciliation.checks.length` | Ops Analytics Reconciliation Checks Total | 23 | `reports/ops_analytics.json` | `reconciliation.checks (length)` | PASS |
| `budget_audit.tolerance_pkr_million` | Budget Reconciliation Tolerance (Rs. M) | 0.01 | `reports/budget_audit.json` | `tolerance_pkr_million` | PASS |
