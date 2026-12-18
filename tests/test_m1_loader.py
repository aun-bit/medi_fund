"""Milestone 1 tests: strict loader validation for the MEDIFUND seed CSVs.

Covers required tests from the roadmap:
  - test_load_seed_data_valid
  - test_missing_column_raises
  - test_duplicate_po_rejected
  - test_duplicate_nonempty_invoice_rejected
  - test_blank_invoices_allowed
  - test_stock_unknown_account_rejected
  - test_paid_amount_mismatch_rejected
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.loader import (
    REQUIRED_FINANCE_COLS,
    REQUIRED_ORDER_COLS,
    REQUIRED_STOCK_COLS,
    load_data,
    validate_finance,
    validate_orders,
    validate_stock,
)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def seed_data():
    return load_data(DATA_DIR)


@pytest.fixture
def valid_codes(seed_data):
    finance_df, _, _ = seed_data
    return set(finance_df["account_code"].astype(str))


def test_load_seed_data_valid(seed_data):
    finance_df, orders_df, stock_df = seed_data

    assert list(finance_df.columns) == REQUIRED_FINANCE_COLS
    assert list(orders_df.columns) == REQUIRED_ORDER_COLS
    assert list(stock_df.columns) == REQUIRED_STOCK_COLS

    assert len(finance_df) == 3
    assert len(orders_df) == 9
    assert len(stock_df) == 4

    # Strict 3-department scope: Finance accounts used by Medicine/Procurement.
    assert set(finance_df["account_code"]) == {"MED-001", "MED-002", "EMG-003"}
    assert set(orders_df["bill_status"]) <= {
        "Open Order",
        "Unpaid Bill",
        "Paid",
        "Cancelled",
    }
    assert set(stock_df["priority_tier"]) <= {
        "Critical",
        "High",
        "Routine",
        "Deferrable",
    }

    # PKR-million numeric units: 100.0 means Rs. 100 million.
    med001 = finance_df.set_index("account_code").loc["MED-001"]
    assert med001["revised_budget_pkr"] == pytest.approx(100.0)
    assert med001["cash_released_pkr"] == pytest.approx(85.0)
    for col in REQUIRED_FINANCE_COLS[2:5]:
        assert pd.api.types.is_numeric_dtype(finance_df[col])
    for col in ("order_value_pkr", "paid_amount_pkr"):
        assert pd.api.types.is_numeric_dtype(orders_df[col])


def test_missing_column_raises(seed_data, valid_codes, tmp_path):
    finance_df, orders_df, stock_df = seed_data

    with pytest.raises(ValueError):
        validate_finance(finance_df.drop(columns=["revised_budget_pkr"]))
    with pytest.raises(ValueError):
        validate_orders(orders_df.drop(columns=["vendor"]), valid_codes)
    with pytest.raises(ValueError):
        validate_stock(stock_df.drop(columns=["priority_tier"]), valid_codes)

    # End-to-end: load_data also rejects a CSV with a missing required column.
    finance_df.to_csv(tmp_path / "finance.csv", index=False)
    orders_df.to_csv(tmp_path / "procurement_orders.csv", index=False)
    stock_df.to_csv(tmp_path / "medicine_stock.csv", index=False)
    finance_df.drop(columns=["last_updated"]).to_csv(
        tmp_path / "finance.csv", index=False
    )
    with pytest.raises(ValueError):
        load_data(tmp_path)


def test_duplicate_po_rejected(seed_data, valid_codes):
    _, orders_df, _ = seed_data

    duplicate = pd.concat([orders_df, orders_df.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError):
        validate_orders(duplicate, valid_codes)

    blank = orders_df.copy()
    blank.loc[1, "po_id"] = "   "
    with pytest.raises(ValueError):
        validate_orders(blank, valid_codes)

    missing = orders_df.copy()
    missing.loc[1, "po_id"] = None
    with pytest.raises(ValueError):
        validate_orders(missing, valid_codes)


def test_duplicate_nonempty_invoice_rejected(seed_data, valid_codes):
    _, orders_df, _ = seed_data

    duplicate = orders_df.copy()
    duplicate.loc[duplicate["po_id"] == "PO-102", "invoice_id"] = "INV-501"
    with pytest.raises(ValueError):
        validate_orders(duplicate, valid_codes)

    duplicate_padded = orders_df.copy()
    duplicate_padded.loc[duplicate_padded["po_id"] == "PO-102", "invoice_id"] = " INV-501 "
    with pytest.raises(ValueError):
        validate_orders(duplicate_padded, valid_codes)


def test_blank_invoices_allowed(seed_data, valid_codes):
    _, orders_df, _ = seed_data

    df = orders_df.copy()
    df["invoice_id"] = df["invoice_id"].astype(object)
    blank_variants = [None, "", "   ", np.nan]
    for idx in range(len(df)):
        df.loc[idx, "invoice_id"] = blank_variants[idx % len(blank_variants)]

    validated = validate_orders(df, valid_codes)
    assert len(validated) == len(orders_df)
    # Multiple blank/null invoice IDs must never be treated as duplicates.
    non_empty = validated["invoice_id"].dropna().astype(str).str.strip()
    assert (non_empty == "").all()


def test_stock_unknown_account_rejected(seed_data, valid_codes):
    _, orders_df, stock_df = seed_data

    bad_stock = stock_df.copy()
    bad_stock.loc[0, "account_code"] = "BAD-999"
    with pytest.raises(ValueError):
        validate_stock(bad_stock, valid_codes)

    bad_order = orders_df.copy()
    bad_order.loc[0, "account_code"] = "BAD-999"
    with pytest.raises(ValueError):
        validate_orders(bad_order, valid_codes)


def test_paid_amount_mismatch_rejected(seed_data, valid_codes):
    _, orders_df, _ = seed_data

    underpaid = orders_df.copy()
    underpaid.loc[underpaid["po_id"] == "PO-101", "paid_amount_pkr"] = 59.0
    with pytest.raises(ValueError):
        validate_orders(underpaid, valid_codes)

    overpaid = orders_df.copy()
    overpaid.loc[overpaid["po_id"] == "PO-101", "paid_amount_pkr"] = 61.0
    with pytest.raises(ValueError):
        validate_orders(overpaid, valid_codes)

    unpaid_with_amount = orders_df.copy()
    unpaid_with_amount.loc[
        unpaid_with_amount["po_id"] == "PO-102", "paid_amount_pkr"
    ] = 1.0
    with pytest.raises(ValueError):
        validate_orders(unpaid_with_amount, valid_codes)

    open_with_amount = orders_df.copy()
    open_with_amount.loc[
        open_with_amount["po_id"] == "PO-103", "paid_amount_pkr"
    ] = 5.0
    with pytest.raises(ValueError):
        validate_orders(open_with_amount, valid_codes)

    cancelled_with_paid = orders_df.copy()
    cancelled_with_paid.loc[
        cancelled_with_paid["po_id"] == "PO-101", "bill_status"
    ] = "Cancelled"
    with pytest.raises(ValueError):
        validate_orders(cancelled_with_paid, valid_codes)


def test_zero_budget_and_missing_consumption_are_non_blocking(seed_data, valid_codes):
    finance_df, _, stock_df = seed_data

    zero_and_missing_budget = finance_df.astype({"revised_budget_pkr": float})
    zero_and_missing_budget.loc[0, "revised_budget_pkr"] = 0.0
    zero_and_missing_budget.loc[1, "revised_budget_pkr"] = np.nan
    validated_finance = validate_finance(zero_and_missing_budget)
    assert validated_finance.loc[0, "revised_budget_pkr"] == pytest.approx(0.0)
    assert pd.isna(validated_finance.loc[1, "revised_budget_pkr"])

    zero_and_missing_consumption = stock_df.astype({"avg_daily_consumption": float})
    zero_and_missing_consumption.loc[0, "avg_daily_consumption"] = 0.0
    zero_and_missing_consumption.loc[1, "avg_daily_consumption"] = np.nan
    validated_stock = validate_stock(zero_and_missing_consumption, valid_codes)
    assert validated_stock.loc[0, "avg_daily_consumption"] == pytest.approx(0.0)
    assert pd.isna(validated_stock.loc[1, "avg_daily_consumption"])


def test_invalid_enum_negative_and_nonnumeric_values_rejected(seed_data, valid_codes):
    finance_df, orders_df, stock_df = seed_data

    bad_status = orders_df.copy()
    bad_status.loc[0, "bill_status"] = "Refunded"
    with pytest.raises(ValueError):
        validate_orders(bad_status, valid_codes)

    negative_order = orders_df.copy()
    negative_order.loc[0, "order_value_pkr"] = -10.0
    negative_order.loc[0, "paid_amount_pkr"] = -10.0
    with pytest.raises(ValueError):
        validate_orders(negative_order, valid_codes)

    nonnumeric = orders_df.astype({"order_value_pkr": object})
    nonnumeric.loc[0, "order_value_pkr"] = "not-a-number"
    with pytest.raises(ValueError):
        validate_orders(nonnumeric, valid_codes)

    negative_finance = finance_df.copy()
    negative_finance.loc[0, "cash_released_pkr"] = -1.0
    with pytest.raises(ValueError):
        validate_finance(negative_finance)

    bad_tier = stock_df.copy()
    bad_tier.loc[0, "priority_tier"] = "Low"
    with pytest.raises(ValueError):
        validate_stock(bad_tier, valid_codes)

    negative_stock = stock_df.astype({"usable_stock_units": float})
    negative_stock.loc[0, "usable_stock_units"] = -5.0
    with pytest.raises(ValueError):
        validate_stock(negative_stock, valid_codes)

    bad_date = orders_df.copy()
    bad_date.loc[0, "order_date"] = "17-12-2026"
    with pytest.raises(ValueError):
        validate_orders(bad_date, valid_codes)


def test_duplicate_account_and_item_ids_rejected(seed_data, valid_codes):
    finance_df, _, stock_df = seed_data

    duplicate_account = pd.concat(
        [finance_df, finance_df.iloc[[0]]], ignore_index=True
    )
    with pytest.raises(ValueError):
        validate_finance(duplicate_account)

    duplicate_item = pd.concat([stock_df, stock_df.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError):
        validate_stock(duplicate_item, valid_codes)
