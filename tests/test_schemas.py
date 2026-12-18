"""Milestone 1 schema-lock tests for the canonical MEDIFUND AI CSVs."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = ROOT / "data" / "clean"
MASTER_DIR = ROOT / "data" / "master"

SCHEMAS = {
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

EXPECTED_ROWS = {
    "facility_master.csv": 50,
    "budget_releases.csv": 50,
    "sku_master.csv": 50,
    "hospital_visits.csv": 1500,
    "stock_movements.csv": 1800,
    "vendor_bids.csv": 50,
    "monthly_budget_ledger.csv": 300,
    "purchase_orders_invoices.csv": 200,
}

PRIMARY_KEYS = {
    "facility_master.csv": ["facility_id"],
    "budget_releases.csv": ["facility_id", "account_code"],
    "sku_master.csv": ["sku"],
    "hospital_visits.csv": ["visit_id"],
    "stock_movements.csv": ["order_id"],
    "vendor_bids.csv": ["bid_id"],
    "monthly_budget_ledger.csv": ["facility_id", "account_code", "year_month"],
    "purchase_orders_invoices.csv": ["po_id"],
}

PREFIX_PATTERNS = {
    "facility_id": re.compile(r"^PK-FAC-\d+$"),
    "sku": re.compile(r"^PK-SKU-\d+$"),
    "visit_id": re.compile(r"^PK-VIS-\d+$"),
    "order_id": re.compile(r"^PK-ORD-\d+$"),
    "bid_id": re.compile(r"^PK-BID-\d+$"),
    "po_id": re.compile(r"^PK-PO-\d+$"),
}

MASTER_FILES = ["facility_master.csv", "sku_master.csv", "vendor_bids.csv"]

FOREIGN_KEYS = {
    ("budget_releases.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("hospital_visits.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("stock_movements.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("stock_movements.csv", "sku"): ("sku_master.csv", "sku"),
    ("monthly_budget_ledger.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("purchase_orders_invoices.csv", "facility_id"): ("facility_master.csv", "facility_id"),
    ("purchase_orders_invoices.csv", "sku"): ("sku_master.csv", "sku"),
    ("purchase_orders_invoices.csv", "bid_id"): ("vendor_bids.csv", "bid_id"),
}


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


@pytest.mark.parametrize("filename", sorted(SCHEMAS))
def test_exact_canonical_columns_and_order(filename: str) -> None:
    path = CLEAN_DIR / filename
    assert path.is_file(), f"Missing canonical file: {path}"
    df = _read(path)
    assert list(df.columns) == SCHEMAS[filename], (
        f"{filename}: expected columns {SCHEMAS[filename]}, got {list(df.columns)}"
    )
    assert len(df.columns) == len(SCHEMAS[filename])


@pytest.mark.parametrize("filename", sorted(SCHEMAS))
def test_expected_row_counts(filename: str) -> None:
    df = _read(CLEAN_DIR / filename)
    assert len(df) == EXPECTED_ROWS[filename]


@pytest.mark.parametrize("filename", sorted(SCHEMAS))
def test_zero_nulls(filename: str) -> None:
    df = _read(CLEAN_DIR / filename)
    missing_mask = df.isna() | (df.astype(str).apply(lambda col: col.str.strip() == ""))
    assert int(missing_mask.sum().sum()) == 0, f"{filename} contains null/blank cells"


@pytest.mark.parametrize("filename", sorted(SCHEMAS))
def test_unique_primary_keys(filename: str) -> None:
    df = _read(CLEAN_DIR / filename)
    keys = PRIMARY_KEYS[filename]
    assert all(col in df.columns for col in keys)
    assert int(df.duplicated(subset=keys).sum()) == 0, (
        f"{filename} has duplicate primary keys on {keys}"
    )


@pytest.mark.parametrize("filename", sorted(SCHEMAS))
def test_valid_pk_prefixes(filename: str) -> None:
    df = _read(CLEAN_DIR / filename)
    for col, pattern in PREFIX_PATTERNS.items():
        if col in df.columns:
            values = df[col].astype(str).str.strip()
            invalid = values[~values.str.match(pattern)]
            assert invalid.empty, (
                f"{filename}.{col} has invalid PK-prefixed values: "
                f"{sorted(set(invalid))[:10]}"
            )


@pytest.mark.parametrize("filename", sorted(SCHEMAS))
def test_foreign_keys_match_master_allow_lists(filename: str) -> None:
    df = _read(CLEAN_DIR / filename)
    for (child_file, child_col), (master_file, master_col) in FOREIGN_KEYS.items():
        if child_file != filename:
            continue
        master_df = _read(MASTER_DIR / master_file)
        allowed = set(master_df[master_col].astype(str).str.strip())
        orphans = sorted(set(df[child_col].astype(str).str.strip()) - allowed)
        assert not orphans, (
            f"{filename}.{child_col} has FK orphans not in "
            f"data/master/{master_file}.{master_col}: {orphans[:10]}"
        )


def test_clean_directory_has_exactly_8_csvs() -> None:
    actual = sorted(p.name for p in CLEAN_DIR.glob("*.csv"))
    assert actual == sorted(SCHEMAS)


def test_master_directory_has_exactly_3_csvs() -> None:
    actual = sorted(p.name for p in MASTER_DIR.glob("*.csv"))
    assert actual == sorted(MASTER_FILES)


@pytest.mark.parametrize("filename", MASTER_FILES)
def test_master_files_match_clean_allow_lists(filename: str) -> None:
    master_df = _read(MASTER_DIR / filename)
    clean_df = _read(CLEAN_DIR / filename)
    assert list(master_df.columns) == SCHEMAS[filename]
    keys = PRIMARY_KEYS[filename]
    assert len(master_df) == EXPECTED_ROWS[filename]
    master_keys = set(map(tuple, master_df[keys].astype(str).to_numpy()))
    clean_keys = set(map(tuple, clean_df[keys].astype(str).to_numpy()))
    assert master_keys == clean_keys


def test_verify_datasets_cli_passes() -> None:
    script = ROOT / "scripts" / "verify_datasets.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert "RESULT: PASS" in result.stdout
