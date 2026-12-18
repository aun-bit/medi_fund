"""CSV loading and strict validation for MEDIFUND AI.

All validators raise ``ValueError`` with a clear, user-readable message on
invalid data. They never silently swallow bad rows.

Monetary columns use the ``*_pkr`` suffix and store PKR millions
(e.g. ``100.0`` == Rs. 100 million).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_FINANCE_COLS = [
    "account_code",
    "head_of_account",
    "revised_budget_pkr",
    "cash_released_pkr",
    "prior_year_liability_pkr",
    "last_updated",
]
REQUIRED_ORDER_COLS = [
    "po_id",
    "account_code",
    "item_name",
    "vendor",
    "order_value_pkr",
    "invoice_id",
    "bill_status",
    "paid_amount_pkr",
    "order_date",
]
REQUIRED_STOCK_COLS = [
    "item_id",
    "item_name",
    "account_code",
    "usable_stock_units",
    "avg_daily_consumption",
    "expiry_date",
    "priority_tier",
]

VALID_BILL_STATUSES = {"Open Order", "Unpaid Bill", "Paid", "Cancelled"}
VALID_PRIORITY_TIERS = {"Critical", "High", "Routine", "Deferrable"}


def _check_required_cols(df: pd.DataFrame, required: list[str], name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns in {name}: {missing}")


def _check_non_blank(series: pd.Series, col: str, name: str) -> None:
    if series.isna().any() or (series.astype(str).str.strip() == "").any():
        raise ValueError(f"{name} contains missing or blank values in {col}")


def _coerce_numeric(
    series: pd.Series,
    col: str,
    name: str,
    *,
    allow_missing: bool = False,
    non_negative: bool = True,
) -> pd.Series:
    """Convert to numeric, raising ValueError on non-numeric/invalid values."""
    non_null = series.notna()
    numeric = pd.to_numeric(series, errors="coerce")

    if (numeric.isna() & non_null).any():
        raise ValueError(f"{name} contains non-numeric values in {col}")
    if not allow_missing and numeric.isna().any():
        raise ValueError(f"{name} contains missing values in {col}")
    if non_negative and (numeric.dropna() < 0).any():
        raise ValueError(f"{name} contains negative values in {col}")
    return numeric


def _validate_iso_dates(series: pd.Series, col: str, name: str) -> None:
    parsed = pd.to_datetime(series, format="%Y-%m-%d", errors="coerce")
    if parsed.isna().any():
        bad = sorted({str(v) for v in series[parsed.isna()].tolist()})
        raise ValueError(f"{name} contains invalid or missing ISO dates in {col}: {bad}")


def validate_finance(finance_df: pd.DataFrame) -> pd.DataFrame:
    """Validate the finance budget table and return a normalized copy.

    Zero or missing ``revised_budget_pkr`` is intentionally allowed so the
    deterministic engine can flag the account as ``Review`` downstream.
    """
    _check_required_cols(finance_df, REQUIRED_FINANCE_COLS, "finance")
    df = finance_df.copy()

    _check_non_blank(df["account_code"], "account_code", "finance")
    if df["account_code"].duplicated().any():
        dups = sorted(set(df.loc[df["account_code"].duplicated(), "account_code"].astype(str)))
        raise ValueError(f"finance contains duplicate account_code values: {dups}")

    # Zero or missing revised budget is allowed so the engine can flag Review.
    df["revised_budget_pkr"] = _coerce_numeric(
        df["revised_budget_pkr"], "revised_budget_pkr", "finance", allow_missing=True
    )
    for col in ("cash_released_pkr", "prior_year_liability_pkr"):
        df[col] = _coerce_numeric(df[col], col, "finance")

    _validate_iso_dates(df["last_updated"], "last_updated", "finance")
    return df


def validate_orders(orders_df: pd.DataFrame, valid_account_codes: set[str]) -> pd.DataFrame:
    """Validate procurement orders against the known finance account codes."""
    _check_required_cols(orders_df, REQUIRED_ORDER_COLS, "procurement_orders")
    df = orders_df.copy()
    valid_codes = {str(c) for c in valid_account_codes}

    _check_non_blank(df["po_id"], "po_id", "procurement_orders")
    if df["po_id"].duplicated().any():
        dups = sorted(set(df.loc[df["po_id"].duplicated(), "po_id"].astype(str)))
        raise ValueError(f"procurement_orders contains duplicate po_id values: {dups}")

    # Duplicate-invoice checks ignore null / empty / whitespace-only values.
    non_empty_invoice = df["invoice_id"].dropna().astype(str).str.strip()
    non_empty_invoice = non_empty_invoice[non_empty_invoice != ""]
    if non_empty_invoice.duplicated().any():
        dups = sorted(set(non_empty_invoice[non_empty_invoice.duplicated()]))
        raise ValueError(f"procurement_orders contains duplicate non-empty invoice_id values: {dups}")

    _check_non_blank(df["account_code"], "account_code", "procurement_orders")
    unknown_codes = sorted(set(df["account_code"].astype(str)) - valid_codes)
    if unknown_codes:
        raise ValueError(f"procurement_orders contains unknown account_code values: {unknown_codes}")

    invalid_statuses = sorted(set(df["bill_status"].astype(str)) - VALID_BILL_STATUSES)
    if invalid_statuses:
        raise ValueError(f"procurement_orders contains invalid bill_status values: {invalid_statuses}")

    df["order_value_pkr"] = _coerce_numeric(
        df["order_value_pkr"], "order_value_pkr", "procurement_orders"
    )
    if (df["order_value_pkr"] < 0).any():
        raise ValueError("procurement_orders order_value_pkr must be >= 0")

    df["paid_amount_pkr"] = _coerce_numeric(
        df["paid_amount_pkr"], "paid_amount_pkr", "procurement_orders"
    )

    paid_mask = df["bill_status"] == "Paid"
    paid_amount = df.loc[paid_mask, "paid_amount_pkr"]
    order_value = df.loc[paid_mask, "order_value_pkr"]
    if not np.allclose(paid_amount, order_value, rtol=0.0, atol=1e-9):
        raise ValueError(
            "procurement_orders: Paid orders must have paid_amount_pkr equal to order_value_pkr"
        )
    if not np.allclose(df.loc[~paid_mask, "paid_amount_pkr"], 0.0, rtol=0.0, atol=1e-9):
        raise ValueError(
            "procurement_orders: Non-Paid orders must have paid_amount_pkr equal to 0.0"
        )

    _validate_iso_dates(df["order_date"], "order_date", "procurement_orders")
    return df


def validate_stock(stock_df: pd.DataFrame, valid_account_codes: set[str]) -> pd.DataFrame:
    """Validate the medicine stock table against the known account codes."""
    _check_required_cols(stock_df, REQUIRED_STOCK_COLS, "medicine_stock")
    df = stock_df.copy()
    valid_codes = {str(c) for c in valid_account_codes}

    _check_non_blank(df["item_id"], "item_id", "medicine_stock")
    if df["item_id"].duplicated().any():
        dups = sorted(set(df.loc[df["item_id"].duplicated(), "item_id"].astype(str)))
        raise ValueError(f"medicine_stock contains duplicate item_id values: {dups}")

    _check_non_blank(df["account_code"], "account_code", "medicine_stock")
    unknown_codes = sorted(set(df["account_code"].astype(str)) - valid_codes)
    if unknown_codes:
        raise ValueError(f"medicine_stock contains unknown account_code values: {unknown_codes}")

    invalid_tiers = sorted(set(df["priority_tier"].astype(str)) - VALID_PRIORITY_TIERS)
    if invalid_tiers:
        raise ValueError(f"medicine_stock contains invalid priority_tier values: {invalid_tiers}")

    df["usable_stock_units"] = _coerce_numeric(
        df["usable_stock_units"], "usable_stock_units", "medicine_stock"
    )
    # Missing consumption is non-blocking: downstream maps it to
    # "No Consumption Data" (Stock_Status).
    df["avg_daily_consumption"] = _coerce_numeric(
        df["avg_daily_consumption"],
        "avg_daily_consumption",
        "medicine_stock",
        allow_missing=True,
    )

    _validate_iso_dates(df["expiry_date"], "expiry_date", "medicine_stock")
    return df


def load_data(
    data_dir: str | Path = "data",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load and validate the three MEDIFUND CSVs from ``data_dir``."""
    base = Path(data_dir)
    finance_df = validate_finance(pd.read_csv(base / "finance.csv"))
    valid_codes = set(finance_df["account_code"].astype(str))
    orders_df = validate_orders(pd.read_csv(base / "procurement_orders.csv"), valid_codes)
    stock_df = validate_stock(pd.read_csv(base / "medicine_stock.csv"), valid_codes)
    return finance_df, orders_df, stock_df
