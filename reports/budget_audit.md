# MEDIFUND AI — Budget, Ledger & Payables Reconciliation

Generated: 2026-12-19T02:27:02  
Scope: FY 2026-27, account codes A03927 / A03305 / A03942  
Units: PKR millions (Rs. Million)  
Reconciliation tolerance: ±0.01 Rs. M

## Headline Totals

| Metric | Value (Rs. M) |
| :--- | ---: |
| Approved Budget | 669.8000 |
| Revised Budget | 684.6000 |
| Cash Releases | 434.0100 |
| Monthly Ledger Releases | 434.0095 |
| Committed | 399.8486 |
| Actual Expenditure | 362.6477 |
| Uncommitted Release | 34.1609 |
| Cash Release / Revised Budget Ratio | 0.6340 |
| Release Lag | 250.5900 |
| PO Value | 1441.2400 |
| Paid (PO) | 887.3000 |
| Payable Exposure | 553.9400 |

## Release Lag Analysis by Account Code

| Account | Revised Budget | Cash Releases | Cash/Revised Ratio | Lag (Rs. M) | Lag % | Flag |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| A03927 | 658.8000 | 412.6200 | 0.6263 | 246.1800 | 37.37% | RELEASE_LAG |
| A03305 | 2.5000 | 2.3400 | 0.9360 | 0.1600 | 6.40% | RELEASE_LAG |
| A03942 | 23.3000 | 19.0500 | 0.8176 | 4.2500 | 18.24% | RELEASE_LAG |

## Monthly Ledger Reconciliation by Account Code

| Account | Monthly Releases | Committed | Actual Expenditure | Uncommitted | Overrun Rows | Overrun Amount | Flag |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| A03927 | 412.6196 | 380.8419 | 345.4212 | 31.7777 | 23 | 2.7606 | COMMITMENT_OVERRUN |
| A03305 | 2.3399 | 2.1896 | 1.9685 | 0.1503 | 16 | 0.0148 | COMMITMENT_OVERRUN |
| A03942 | 19.0500 | 16.8171 | 15.2580 | 2.2329 | 12 | 0.0514 | COMMITMENT_OVERRUN |

## Payables Exposure by Account Code

| Account | POs | Paid / Partial / Unpaid | PO Value | Paid | Payable Exposure | Payable % of PO Value | Flag |
| :--- | ---: | :---: | ---: | ---: | ---: | ---: | :---: |
| A03927 | 120 | 39 / 47 / 34 | 834.2000 | 484.6300 | 349.5700 | 41.90% | PAYABLE_EXPOSURE |
| A03305 | 12 | 6 / 5 / 1 | 90.6700 | 66.3100 | 24.3600 | 26.87% | PAYABLE_EXPOSURE |
| A03942 | 68 | 28 / 25 / 15 | 516.3700 | 336.3600 | 180.0100 | 34.86% | PAYABLE_EXPOSURE |

## Flags

- Release lag accounts: A03927, A03305, A03942
- Commitment overrun accounts: A03927, A03305, A03942
- Monthly ledger commitment overrun rows: 51 (total overrun Rs. 2.8268 M)
- Payable exposure accounts: A03927, A03305, A03942

## Reconciliation Checks

| Check | Expected | Actual | Abs Diff | Tolerance | Status |
| :--- | ---: | ---: | ---: | ---: | :---: |
| budget_releases_unique_keys | 0.0000 | 0.0000 | 0.0000 | 0.00 | PASS |
| monthly_ledger_unique_keys | 0.0000 | 0.0000 | 0.0000 | 0.00 | PASS |
| purchase_orders_unique_keys | 0.0000 | 0.0000 | 0.0000 | 0.00 | PASS |
| ledger_monthly_release_vs_budget_cash_releases | 434.0100 | 434.0095 | 0.0005 | 0.01 | PASS |
| ledger_uncommitted_vs_release_minus_committed | 34.1609 | 34.1609 | 0.0000 | 0.01 | PASS |
| po_value_vs_paid_plus_payable | 1441.2400 | 1441.2400 | 0.0000 | 0.01 | PASS |
| account_A03927_ledger_vs_cash_releases | 412.6200 | 412.6196 | 0.0004 | 0.01 | PASS |
| account_A03927_po_value_vs_paid_plus_payable | 834.2000 | 834.2000 | 0.0000 | 0.01 | PASS |
| account_A03305_ledger_vs_cash_releases | 2.3400 | 2.3399 | 0.0001 | 0.01 | PASS |
| account_A03305_po_value_vs_paid_plus_payable | 90.6700 | 90.6700 | 0.0000 | 0.01 | PASS |
| account_A03942_ledger_vs_cash_releases | 19.0500 | 19.0500 | 0.0000 | 0.01 | PASS |
| account_A03942_po_value_vs_paid_plus_payable | 516.3700 | 516.3700 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_approved_budget | 669.8000 | 669.8000 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_revised_budget | 684.6000 | 684.6000 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_cash_releases | 434.0100 | 434.0100 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_monthly_release | 434.0095 | 434.0095 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_committed | 399.8486 | 399.8486 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_actual_expenditure | 362.6477 | 362.6477 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_po_value | 1441.2400 | 1441.2400 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_paid | 887.3000 | 887.3000 | 0.0000 | 0.01 | PASS |
| sum_accounts_equals_total_payable | 553.9400 | 553.9400 | 0.0000 | 0.01 | PASS |

**Overall reconciliation: PASS**
