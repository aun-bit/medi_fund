"""Verify canonical MEDIFUND AI clean and master CSV datasets.

Milestone 1 gate:
- data/clean/ contains exactly the 8 canonical CSVs with exact columns/order.
- data/master/ contains exactly the 3 master allow-list CSVs.
- row counts match the roadmap contract, zero nulls, unique/valid PKs, and
  clean foreign keys resolve against master allow-lists.

Exit code is 0 only when every check passes.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLEAN_DIR = ROOT / "data" / "clean"
DEFAULT_MASTER_DIR = ROOT / "data" / "master"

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


@dataclass
class FileResult:
    file: str
    expected_rows: int
    actual_rows: int
    expected_cols: int
    actual_cols: int
    columns_match: bool
    extra_cols: list[str]
    missing_cols: list[str]
    null_cells: int
    duplicate_pk: int
    bad_prefix: int
    fk_orphans: int
    status: str
    errors: list[str]


def _is_present(data: pd.Series | pd.DataFrame) -> pd.Series | pd.DataFrame:
    """Treat NaN and whitespace-only strings as missing (Series or DataFrame)."""
    if isinstance(data, pd.DataFrame):
        return data.notna() & (data.astype(str).apply(lambda col: col.str.strip() != ""))
    return data.notna() & (data.astype(str).str.strip() != "")


def _count_bad_prefixes(df: pd.DataFrame, filename: str) -> int:
    bad = 0
    for col, pattern in PREFIX_PATTERNS.items():
        if col not in df.columns:
            continue
        values = df[col].astype(str).str.strip()
        bad += int((~values.str.match(pattern)).sum())
    return bad


def _load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def verify(
    clean_dir: Path = DEFAULT_CLEAN_DIR,
    master_dir: Path = DEFAULT_MASTER_DIR,
) -> tuple[list[FileResult], list[str], pd.DataFrame]:
    """Run all Milestone 1 dataset checks.

    Returns (clean_results, master_errors, master_clean_check_df).
    """
    errors_global: list[str] = []
    clean_dir = Path(clean_dir)
    master_dir = Path(master_dir)

    if not clean_dir.is_dir():
        errors_global.append(f"Clean directory not found: {clean_dir}")
    if not master_dir.is_dir():
        errors_global.append(f"Master directory not found: {master_dir}")

    actual_clean_csvs = (
        sorted(p.name for p in clean_dir.glob("*.csv")) if clean_dir.is_dir() else []
    )
    actual_master_csvs = (
        sorted(p.name for p in master_dir.glob("*.csv")) if master_dir.is_dir() else []
    )

    extra_clean = sorted(set(actual_clean_csvs) - set(SCHEMAS))
    missing_clean = sorted(set(SCHEMAS) - set(actual_clean_csvs))
    if extra_clean:
        errors_global.append(f"Unexpected CSV(s) in data/clean: {extra_clean}")
    if missing_clean:
        errors_global.append(f"Missing CSV(s) in data/clean: {missing_clean}")

    extra_master = sorted(set(actual_master_csvs) - set(MASTER_FILES))
    missing_master = sorted(set(MASTER_FILES) - set(actual_master_csvs))
    if extra_master:
        errors_global.append(f"Unexpected CSV(s) in data/master: {extra_master}")
    if missing_master:
        errors_global.append(f"Missing CSV(s) in data/master: {missing_master}")

    clean_frames: dict[str, pd.DataFrame] = {}
    master_frames: dict[str, pd.DataFrame] = {}

    for filename in MASTER_FILES:
        path = master_dir / filename
        if path.is_file():
            master_frames[filename] = _load_csv(path)

    results: list[FileResult] = []
    for filename, expected_cols in SCHEMAS.items():
        path = clean_dir / filename
        expected_rows = EXPECTED_ROWS[filename]
        errors: list[str] = []

        if not path.is_file():
            results.append(
                FileResult(
                    file=filename,
                    expected_rows=expected_rows,
                    actual_rows=0,
                    expected_cols=len(expected_cols),
                    actual_cols=0,
                    columns_match=False,
                    extra_cols=[],
                    missing_cols=list(expected_cols),
                    null_cells=0,
                    duplicate_pk=0,
                    bad_prefix=0,
                    fk_orphans=0,
                    status="FAIL",
                    errors=[f"Missing file: {path}"],
                )
            )
            continue

        df = _load_csv(path)
        clean_frames[filename] = df
        actual_cols = list(df.columns)
        extra_cols = [c for c in actual_cols if c not in expected_cols]
        missing_cols = [c for c in expected_cols if c not in actual_cols]
        columns_match = actual_cols == expected_cols
        if not columns_match:
            errors.append(
                f"Schema mismatch: expected {expected_cols}, got {actual_cols}"
            )

        actual_rows = len(df)
        if actual_rows != expected_rows:
            errors.append(f"Row count mismatch: expected {expected_rows}, got {actual_rows}")

        null_cells = int((~_is_present(df)).sum().sum()) if not df.empty else 0
        if null_cells:
            missing_by_col = {
                c: int((~_is_present(df[c])).sum())
                for c in df.columns
                if (~_is_present(df[c])).any()
            }
            errors.append(f"Missing/blank cells: {null_cells} {missing_by_col}")

        pk_cols = PRIMARY_KEYS[filename]
        if all(c in df.columns for c in pk_cols):
            duplicate_pk = int(df.duplicated(subset=pk_cols).sum())
            if duplicate_pk:
                errors.append(
                    f"Duplicate primary key rows for {pk_cols}: {duplicate_pk}"
                )
        else:
            duplicate_pk = 0
            errors.append(f"Cannot check primary key; missing columns {pk_cols}")

        bad_prefix = _count_bad_prefixes(df, filename)
        if bad_prefix:
            errors.append(f"Invalid PK prefix values: {bad_prefix}")

        fk_orphans = 0
        for (child_file, child_col), (mfile, mcol) in FOREIGN_KEYS.items():
            if child_file != filename or child_col not in df.columns:
                continue
            master_df = master_frames.get(mfile)
            if master_df is None or mcol not in master_df.columns:
                errors.append(
                    f"Cannot validate FK {child_col} -> {mfile}.{mcol}: missing master"
                )
                fk_orphans += 1
                continue
            allowed = set(master_df[mcol].astype(str).str.strip())
            orphan_count = int(
                (~df[child_col].astype(str).str.strip().isin(allowed)).sum()
            )
            fk_orphans += orphan_count
            if orphan_count:
                errors.append(
                    f"FK orphans {filename}.{child_col} -> {mfile}.{mcol}: {orphan_count}"
                )

        if "account_code" in df.columns:
            bad_accounts = sorted(
                set(df["account_code"].astype(str).str.strip())
                - ALLOWED_ACCOUNT_CODES
            )
            if bad_accounts:
                errors.append(f"Unexpected account_code values: {bad_accounts}")

        results.append(
            FileResult(
                file=filename,
                expected_rows=expected_rows,
                actual_rows=actual_rows,
                expected_cols=len(expected_cols),
                actual_cols=len(actual_cols),
                columns_match=columns_match,
                extra_cols=extra_cols,
                missing_cols=missing_cols,
                null_cells=null_cells,
                duplicate_pk=duplicate_pk,
                bad_prefix=bad_prefix,
                fk_orphans=fk_orphans,
                status="PASS" if not errors else "FAIL",
                errors=errors,
            )
        )

    # Verify data/master/ copies are schema/row aligned with clean allow-lists.
    master_rows: list[dict[str, object]] = []
    for filename in MASTER_FILES:
        clean_df = clean_frames.get(filename)
        master_df = master_frames.get(filename)
        row = {
            "file": filename,
            "present": master_df is not None,
            "rows": 0 if master_df is None else len(master_df),
            "columns_match_clean": False,
            "matches_clean_rows": False,
        }
        if master_df is not None and clean_df is not None:
            row["rows"] = len(master_df)
            row["columns_match_clean"] = list(master_df.columns) == SCHEMAS[filename]
            pk_col = PRIMARY_KEYS[filename]
            if all(c in master_df.columns for c in pk_col) and all(
                c in clean_df.columns for c in pk_col
            ):
                master_keys = set(
                    map(tuple, master_df[pk_col].astype(str).to_numpy())
                )
                clean_expected = set(
                    map(tuple, clean_df[pk_col].astype(str).to_numpy())
                )
                row["matches_clean_rows"] = (
                    len(master_df) == EXPECTED_ROWS[filename]
                    and master_keys == clean_expected
                )
            if not row["columns_match_clean"]:
                errors_global.append(
                    f"Master {filename} schema mismatch: {list(master_df.columns)}"
                )
            if not row["matches_clean_rows"]:
                errors_global.append(
                    f"Master {filename} rows/keys do not match clean allow-list"
                )
        elif master_df is None:
            errors_global.append(f"Missing master file: {master_dir / filename}")
        master_rows.append(row)

    return results, errors_global, pd.DataFrame(master_rows)


def _print_results(
    results: list[FileResult],
    errors_global: list[str],
    master_df: pd.DataFrame,
) -> bool:
    print("=" * 108)
    print("MEDIFUND AI — Milestone 1 Dataset Verification (data/clean/ + data/master/)")
    print("=" * 108)
    print()
    print("| File | Exp Rows | Act Rows | Rows | Exp Cols | Act Cols | Cols | Nulls | Dup PK | Bad PK | FK Orphans | Status |")
    print("| :--- | ---: | ---: | :---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: | :---: |")
    for r in results:
        print(
            f"| {r.file} | {r.expected_rows} | {r.actual_rows} | "
            f"{'PASS' if r.expected_rows == r.actual_rows else 'FAIL'} | "
            f"{r.expected_cols} | {r.actual_cols} | "
            f"{'PASS' if r.columns_match else 'FAIL'} | {r.null_cells} | "
            f"{r.duplicate_pk} | {r.bad_prefix} | {r.fk_orphans} | {r.status} |"
        )
    print()
    total_expected = sum(r.expected_rows for r in results)
    total_actual = sum(r.actual_rows for r in results)
    total_nulls = sum(r.null_cells for r in results)
    total_extra = sum(len(r.extra_cols) for r in results)
    total_missing_cols = sum(len(r.missing_cols) for r in results)
    print(
        f"Totals: expected_rows={total_expected}, actual_rows={total_actual}, "
        f"null_cells={total_nulls}, extra_cols={total_extra}, "
        f"missing_cols={total_missing_cols}"
    )
    print()
    print("Master allow-lists (data/master/):")
    print("| File | Present | Rows | Schema Matches Clean | Keys Match Clean |")
    print("| :--- | :---: | ---: | :---: | :---: |")
    for _, row in master_df.iterrows():
        print(
            f"| {row['file']} | {row['present']} | {row['rows']} | "
            f"{row['columns_match_clean']} | {row['matches_clean_rows']} |"
        )
    print()

    all_errors: list[str] = list(errors_global)
    for r in results:
        all_errors.extend(f"{r.file}: {e}" for e in r.errors)

    if all_errors:
        print("FAILURES:")
        for err in all_errors:
            print(f"  - {err}")
        print()
        print("RESULT: FAIL")
        return False
    print("RESULT: PASS — all canonical schemas locked, 0 nulls, 0 extra columns.")
    return True


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean-dir", type=Path, default=DEFAULT_CLEAN_DIR)
    parser.add_argument("--master-dir", type=Path, default=DEFAULT_MASTER_DIR)
    args = parser.parse_args(list(argv) if argv is not None else None)

    results, errors_global, master_df = verify(args.clean_dir, args.master_dir)
    ok = _print_results(results, errors_global, master_df)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
