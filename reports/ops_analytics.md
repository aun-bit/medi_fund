# MEDIFUND AI — Supply-Chain, Capacity & Procurement Analytics

Generated: 2026-12-19T02:01:47  
Scope: Pakistan-only, canonical clean data + master allow-lists  
Units: stock values in PKR; vendor bids in PKR millions; rates in %

## Data Quality & Master Foreign Keys

- All FK checks against `data/master/`: **PASS**
- Master allow-list counts: facilities=50, SKUs=50, bid IDs=50

| FK / Coverage Check | Orphan Rows | Status |
| :--- | ---: | :---: |
| stock_movements_facility_fk | 0 | PASS |
| stock_movements_sku_fk | 0 | PASS |
| hospital_visits_facility_fk | 0 | PASS |
| facility_master_master_match | 0 | PASS |
| sku_master_master_match | 0 | PASS |
| vendor_bids_master_match | 0 | PASS |
| clean_facility_ids_in_master | 0 | PASS |
| clean_sku_ids_in_master | 0 | PASS |
| clean_bid_ids_in_master | 0 | PASS |

## Supply-Chain Reorder-Point Alerts

- SKUs monitored: **50**; reorder-point alerts: **14**
- Stock movement rows: **1800**; total qty ordered: **209,712**; total movement value: **Rs. 295,013,840.00**

### Top At-Risk SKUs (stock_on_hand <= reorder_point)

| Rank | SKU | Item | Category | Stock | Reorder Point | Gap | Shortfall % | Lead Days | Movements | Qty Ordered | Value (PKR) |
| ---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | PK-SKU-028 | Diagnostics Item 28 | Diagnostics | 81 | 400 | 319 | 79.75% | 30 | 36 | 5,063 | 4,303,550.00 |
| 2 | PK-SKU-041 | Essential Medicines Item 41 | Essential Medicines | 149 | 400 | 251 | 62.75% | 30 | 36 | 4,257 | 1,915,650.00 |
| 3 | PK-SKU-048 | Diagnostics Item 48 | Diagnostics | 159 | 400 | 241 | 60.25% | 14 | 36 | 4,572 | 14,630,400.00 |
| 4 | PK-SKU-004 | Surgical Supplies Item 4 | Surgical Supplies | 84 | 200 | 116 | 58.00% | 21 | 36 | 3,788 | 3,219,800.00 |
| 5 | PK-SKU-007 | IV & Fluids Item 7 | IV & Fluids | 100 | 200 | 100 | 50.00% | 30 | 36 | 4,838 | 7,740,800.00 |
| 6 | PK-SKU-010 | Generator & Stores Item 10 | Generator & Stores | 110 | 200 | 90 | 45.00% | 21 | 36 | 4,322 | 3,673,700.00 |
| 7 | PK-SKU-017 | IV & Fluids Item 17 | IV & Fluids | 223 | 400 | 177 | 44.25% | 30 | 36 | 4,601 | 2,070,450.00 |
| 8 | PK-SKU-031 | Essential Medicines Item 31 | Essential Medicines | 132 | 200 | 68 | 34.00% | 7 | 36 | 4,168 | 500,160.00 |
| 9 | PK-SKU-033 | Diagnostics Item 33 | Diagnostics | 135 | 200 | 65 | 32.50% | 7 | 36 | 3,860 | 3,281,000.00 |
| 10 | PK-SKU-009 | Surgical Supplies Item 9 | Surgical Supplies | 290 | 400 | 110 | 27.50% | 7 | 36 | 4,059 | 487,080.00 |

## Capacity: ICU & 30-Day Readmission Rollups

- Total hospital visits: **1,500**
- ICU required: **71** (4.73%)
- 30-day readmissions: **95** (6.33%)
- Facilities: **50** across **15** districts

### Vehari & Mailsi Callouts

| Scope | Facilities | Visits | ICU Required | ICU Rate % | Readmitted 30d | Readmission Rate % | Beds | ICU Beds |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Vehari District | 8 | 240 | 6 | 2.50% | 11 | 4.58% | 1680 | 125 |
| Mailsi Tehsil | 4 | 120 | 3 | 2.50% | 4 | 3.33% | 730 | 53 |
| Vehari Tehsil | 4 | 120 | 3 | 2.50% | 7 | 5.83% | 950 | 72 |

### Vehari / Mailsi Facility Detail

| Facility | Tehsil | Visits | ICU Required | ICU Rate % | Readmitted 30d | Readmission Rate % |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| PK-FAC-001 — Mailsi DHQ Hospital #1 | Mailsi | 30 | 0 | 0.00% | 2 | 6.67% |
| PK-FAC-002 — Vehari THQ Hospital #2 | Vehari | 30 | 1 | 3.33% | 2 | 6.67% |
| PK-FAC-017 — Mailsi THQ Hospital #17 | Mailsi | 30 | 1 | 3.33% | 1 | 3.33% |
| PK-FAC-018 — Vehari RHC #18 | Vehari | 30 | 0 | 0.00% | 1 | 3.33% |
| PK-FAC-033 — Mailsi RHC #33 | Mailsi | 30 | 2 | 6.67% | 1 | 3.33% |
| PK-FAC-034 — Vehari BHU #34 | Vehari | 30 | 0 | 0.00% | 0 | 0.00% |
| PK-FAC-049 — Mailsi BHU #49 | Mailsi | 30 | 0 | 0.00% | 0 | 0.00% |
| PK-FAC-050 — Vehari Teaching Hospital #50 | Vehari | 30 | 2 | 6.67% | 4 | 13.33% |

### District Rollup

| District | Facilities | Visits | ICU Required | ICU Rate % | Readmitted 30d | Readmission Rate % |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bahawalpur | 3 | 90 | 7 | 7.78% | 7 | 7.78% |
| DG Khan | 3 | 90 | 7 | 7.78% | 6 | 6.67% |
| Faisalabad | 3 | 90 | 8 | 8.89% | 5 | 5.56% |
| Gujranwala | 3 | 90 | 3 | 3.33% | 11 | 12.22% |
| Islamabad | 3 | 90 | 3 | 3.33% | 11 | 12.22% |
| Karachi | 3 | 90 | 4 | 4.44% | 3 | 3.33% |
| Lahore | 3 | 90 | 2 | 2.22% | 6 | 6.67% |
| Lodhran | 3 | 90 | 2 | 2.22% | 7 | 7.78% |
| Multan | 3 | 90 | 6 | 6.67% | 6 | 6.67% |
| Peshawar | 3 | 90 | 5 | 5.56% | 6 | 6.67% |
| Quetta | 3 | 90 | 7 | 7.78% | 2 | 2.22% |
| Rawalpindi | 3 | 90 | 4 | 4.44% | 5 | 5.56% |
| Sahiwal | 3 | 90 | 5 | 5.56% | 7 | 7.78% |
| Sialkot | 3 | 90 | 2 | 2.22% | 2 | 2.22% |
| Vehari | 8 | 240 | 6 | 2.50% | 11 | 4.58% |

## Procurement: Lot 1 & Lot 2 Vendor Bid Summary

- Total bids: **50**; responsive: **32** (64.00%); non-responsive: **18**
- Total bid value: **Rs. 4,208.53 M** (Responsive: Rs. 2,627.31 M; Non-Responsive: Rs. 1,581.22 M)
- Knockdown pass: **45**; fail: **5**

| Lot | Bids | Responsive | Non-Responsive | Responsive % | Total Bid (Rs. M) | Responsive Bid (Rs. M) | Non-Responsive Bid (Rs. M) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lot 1 - Security | 25 | 16 | 9 | 64.00% | 2004.34 | 1182.81 | 821.53 |
| Lot 2 - Janitorial | 25 | 16 | 9 | 64.00% | 2204.19 | 1444.50 | 759.69 |

## Reconciliation Summary

Checks passed: 23/23 — **PASS**

| Check | Expected | Actual | Abs Diff | Status |
| :--- | ---: | ---: | ---: | :---: |
| stock_movements_facility_fk | 0.0000 | 0.0000 | 0.0000 | PASS |
| stock_movements_sku_fk | 0.0000 | 0.0000 | 0.0000 | PASS |
| hospital_visits_facility_fk | 0.0000 | 0.0000 | 0.0000 | PASS |
| facility_master_master_match | 0.0000 | 0.0000 | 0.0000 | PASS |
| sku_master_master_match | 0.0000 | 0.0000 | 0.0000 | PASS |
| vendor_bids_master_match | 0.0000 | 0.0000 | 0.0000 | PASS |
| clean_facility_ids_in_master | 0.0000 | 0.0000 | 0.0000 | PASS |
| clean_sku_ids_in_master | 0.0000 | 0.0000 | 0.0000 | PASS |
| clean_bid_ids_in_master | 0.0000 | 0.0000 | 0.0000 | PASS |
| stock_movements_join_coverage | 0.0000 | 0.0000 | 0.0000 | PASS |
| hospital_visits_join_coverage | 0.0000 | 0.0000 | 0.0000 | PASS |
| supply_chain_movement_rows_preserved | 1800.0000 | 1800.0000 | 0.0000 | PASS |
| supply_chain_qty_sum_preserved | 209712.0000 | 209712.0000 | 0.0000 | PASS |
| supply_chain_value_sum_preserved | 295013840.0000 | 295013840.0000 | 0.0000 | PASS |
| capacity_visit_rows_preserved | 1500.0000 | 1500.0000 | 0.0000 | PASS |
| capacity_icu_count_preserved | 71.0000 | 71.0000 | 0.0000 | PASS |
| capacity_readmission_count_preserved | 95.0000 | 95.0000 | 0.0000 | PASS |
| capacity_district_visit_sum_preserved | 1500.0000 | 1500.0000 | 0.0000 | PASS |
| capacity_vehari_district_visit_sum | 240.0000 | 240.0000 | 0.0000 | PASS |
| capacity_mailsi_tehsil_visit_sum | 120.0000 | 120.0000 | 0.0000 | PASS |
| procurement_lot_bid_count_preserved | 50.0000 | 50.0000 | 0.0000 | PASS |
| procurement_lot_bid_value_preserved | 4208.5300 | 4208.5300 | 0.0000 | PASS |
| procurement_responsive_count_preserved | 50.0000 | 50.0000 | 0.0000 | PASS |
