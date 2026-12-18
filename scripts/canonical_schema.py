"""Single source of truth for the 8 canonical MEDIFUND AI CSV schemas.

Milestone 1 locks these exact columns and orders. Milestone 2 ingestion maps
messy uploads to these schemas and never emits extra columns.
"""

from __future__ import annotations

import re

# Exact ordered schemas — zero extra columns allowed.
SCHEMAS: dict[str, list[str]] = {
    "facility_master.csv": [
        "facility_id",
        "facility_name",
        "district",
        "tehsil",
        "province",
        "level",
        "total_beds",
        "icu_beds",
        "population_ref",
    ],
    "budget_releases.csv": [
        "budget_year",
        "facility_id",
        "account_code",
        "account_head_description",
        "approved_budget_pkr_million",
        "revised_budget_pkr_million",
        "cash_releases_pkr_million",
    ],
    "sku_master.csv": [
        "sku",
        "item_name",
        "account_code",
        "category",
        "supplier",
        "unit_cost_pkr",
        "reorder_point",
        "stock_on_hand",
        "lead_time_days",
    ],
    "hospital_visits.csv": [
        "visit_id",
        "facility_id",
        "visit_date",
        "department",
        "admission_type",
        "severity",
        "length_of_stay",
        "icu_required",
        "oxygen_units",
        "readmitted_30d",
    ],
    "stock_movements.csv": [
        "order_id",
        "sku",
        "facility_id",
        "account_code",
        "order_date",
        "qty",
        "unit_price_pkr",
        "total_value_pkr",
        "status",
    ],
    "vendor_bids.csv": [
        "bid_id",
        "lot",
        "vendor_name",
        "city",
        "knockdown_pass",
        "technical_score",
        "financial_bid_pkr_million",
        "status",
    ],
    "monthly_budget_ledger.csv": [
        "budget_year",
        "year_month",
        "facility_id",
        "account_code",
        "account_head_description",
        "monthly_release_pkr_million",
        "committed_pkr_million",
        "actual_expenditure_pkr_million",
        "uncommitted_release_pkr_million",
    ],
    "purchase_orders_invoices.csv": [
        "po_id",
        "bid_id",
        "vendor_name",
        "facility_id",
        "sku",
        "account_code",
        "po_date",
        "po_value_pkr_million",
        "paid_pkr_million",
        "payable_balance_pkr_million",
        "payment_status",
    ],
}

EXPECTED_ROWS: dict[str, int] = {
    "facility_master.csv": 50,
    "budget_releases.csv": 50,
    "sku_master.csv": 50,
    "hospital_visits.csv": 1500,
    "stock_movements.csv": 1800,
    "vendor_bids.csv": 50,
    "monthly_budget_ledger.csv": 300,
    "purchase_orders_invoices.csv": 200,
}

PRIMARY_KEYS: dict[str, list[str]] = {
    "facility_master.csv": ["facility_id"],
    "budget_releases.csv": ["facility_id", "account_code"],
    "sku_master.csv": ["sku"],
    "hospital_visits.csv": ["visit_id"],
    "stock_movements.csv": ["order_id"],
    "vendor_bids.csv": ["bid_id"],
    "monthly_budget_ledger.csv": ["facility_id", "account_code", "year_month"],
    "purchase_orders_invoices.csv": ["po_id"],
}

MASTER_FILES: list[str] = [
    "facility_master.csv",
    "sku_master.csv",
    "vendor_bids.csv",
]

# Canonical project entity ID prefixes.
PREFIX_PATTERNS: dict[str, re.Pattern[str]] = {
    "facility_id": re.compile(r"^PK-FAC-\d+$"),
    "sku": re.compile(r"^PK-SKU-\d+$"),
    "visit_id": re.compile(r"^PK-VIS-\d+$"),
    "order_id": re.compile(r"^PK-ORD-\d+$"),
    "bid_id": re.compile(r"^PK-BID-\d+$"),
    "po_id": re.compile(r"^PK-PO-\d+$"),
}

# (child file, child column) -> (master file, master column)
FOREIGN_KEYS: dict[tuple[str, str], tuple[str, str]] = {
    ("budget_releases.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("hospital_visits.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("stock_movements.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("stock_movements.csv", "sku"): ("sku_master.csv", "sku"),
    ("monthly_budget_ledger.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("purchase_orders_invoices.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("purchase_orders_invoices.csv", "sku"): ("sku_master.csv", "sku"),
    ("purchase_orders_invoices.csv", "bid_id"): ("vendor_bids.csv", "bid_id"),
}

ALLOWED_ACCOUNT_CODES: set[str] = {"A03305", "A03927", "A03942"}

NUMERIC_COLUMNS: dict[str, list[str]] = {
    "facility_master.csv": ["total_beds", "icu_beds", "population_ref"],
    "budget_releases.csv": [
        "approved_budget_pkr_million",
        "revised_budget_pkr_million",
        "cash_releases_pkr_million",
    ],
    "sku_master.csv": [
        "unit_cost_pkr",
        "reorder_point",
        "stock_on_hand",
        "lead_time_days",
    ],
    "hospital_visits.csv": ["length_of_stay", "oxygen_units"],
    "stock_movements.csv": ["qty", "unit_price_pkr", "total_value_pkr"],
    "vendor_bids.csv": ["technical_score", "financial_bid_pkr_million"],
    "monthly_budget_ledger.csv": [
        "monthly_release_pkr_million",
        "committed_pkr_million",
        "actual_expenditure_pkr_million",
        "uncommitted_release_pkr_million",
    ],
    "purchase_orders_invoices.csv": [
        "po_value_pkr_million",
        "paid_pkr_million",
        "payable_balance_pkr_million",
    ],
}

CORE_DATE_COLUMNS = {"visit_date", "order_date", "po_date", "expiry_date", "last_updated"}
