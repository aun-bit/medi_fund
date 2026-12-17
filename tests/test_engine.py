"""Automated test suite for MEDIFUND AI business rules (11 tests)."""

from pathlib import Path

import pandas as pd
import pytest

from src.alerts import generate_management_summary
from src.engine import (
    add_purchase_order,
    calculate_budget_summary,
    calculate_stock_risk,
    transition_bill_to_paid,
)
from src.loader import load_data, validate_orders, validate_stock

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def seed_data():
    return load_data(DATA_DIR)


@pytest.fixture
def valid_codes(seed_data):
    finance_df, _, _ = seed_data
    return set(finance_df["account_code"].astype(str))


def _new_po(**overrides) -> dict:
    base = {
        "po_id": "PO-999",
        "account_code": "MED-001",
        "item_name": "Urgent Insulin",
        "vendor": "Test Vendor",
        "order_value_pkr_m": 10.0,
        "invoice_id": "",
        "bill_status": "Open Order",
        "paid_amount_pkr_m": 0.0,
        "order_date": "2026-12-17",
    }
    base.update(overrides)
    return base


def _cancelled_order() -> dict:
    return {
        "po_id": "PO-900",
        "account_code": "MED-001",
        "item_name": "Cancelled Test Order",
        "vendor": "Old Vendor",
        "order_value_pkr_m": 50.0,
        "invoice_id": "",
        "bill_status": "Cancelled",
        "paid_amount_pkr_m": 0.0,
        "order_date": "2026-11-20",
    }


def test_baseline_med001_exposure(seed_data):
    finance_df, orders_df, _ = seed_data
    summary = calculate_budget_summary(finance_df, orders_df)
    row = summary[summary["account_code"] == "MED-001"].iloc[0]
    assert row["Budget_Exposure"] == pytest.approx(95.0)
    assert row["Uncommitted_Budget"] == pytest.approx(5.0)
    assert row["Exposure_Pct"] == pytest.approx(95.0)
    assert row["Status"] == "Orange"


def test_add_po_triggers_red_alert(seed_data, valid_codes):
    finance_df, orders_df, _ = seed_data
    updated = add_purchase_order(orders_df, _new_po(), valid_codes)
    summary = calculate_budget_summary(finance_df, updated)
    row = summary[summary["account_code"] == "MED-001"].iloc[0]
    assert row["Budget_Exposure"] == pytest.approx(105.0)
    assert row["Exposure_Pct"] == pytest.approx(105.0)
    assert row["Uncommitted_Budget"] == pytest.approx(-5.0)
    assert row["Status"] == "Red"


def test_duplicate_po_and_invoice_rejected(seed_data, valid_codes):
    finance_df, orders_df, _ = seed_data
    baseline = calculate_budget_summary(finance_df, orders_df)
    baseline_exposure = baseline.set_index("account_code").loc[
        "MED-001", "Budget_Exposure"
    ]

    with pytest.raises(ValueError):
        add_purchase_order(orders_df, _new_po(po_id="PO-101"), valid_codes)

    with pytest.raises(ValueError):
        add_purchase_order(
            orders_df,
            _new_po(
                po_id="PO-998",
                invoice_id="INV-501",
                bill_status="Unpaid Bill",
                paid_amount_pkr_m=0.0,
            ),
            valid_codes,
        )

    # Blank invoice_id is allowed on new Open Orders, including multiple blanks.
    updated = add_purchase_order(orders_df, _new_po(po_id="PO-997"), valid_codes)
    updated = add_purchase_order(
        updated, _new_po(po_id="PO-996", invoice_id=""), valid_codes
    )
    assert len(updated) == len(orders_df) + 2
    # Original DataFrame is not mutated by rejected submissions.
    assert len(orders_df) == 9
    after_exposure = calculate_budget_summary(finance_df, orders_df).set_index(
        "account_code"
    ).loc["MED-001", "Budget_Exposure"]
    assert after_exposure == pytest.approx(baseline_exposure)
    assert after_exposure == pytest.approx(95.0)


def test_unpaid_to_paid_preserves_total_exposure(seed_data):
    finance_df, orders_df, _ = seed_data
    updated = transition_bill_to_paid(orders_df, "PO-102")
    summary = calculate_budget_summary(finance_df, updated)
    row = summary[summary["account_code"] == "MED-001"].iloc[0]
    assert row["Paid"] == pytest.approx(80.0)
    assert row["Unpaid_Bills"] == pytest.approx(0.0)
    assert row["Budget_Exposure"] == pytest.approx(95.0)

    po = updated[updated["po_id"] == "PO-102"].iloc[0]
    assert po["bill_status"] == "Paid"
    assert po["paid_amount_pkr_m"] == pytest.approx(20.0)
    # Original DataFrame is not mutated.
    assert orders_df.loc[orders_df["po_id"] == "PO-102", "bill_status"].iloc[0] == "Unpaid Bill"


def test_transition_rejects_non_unpaid_po(seed_data, valid_codes):
    _, orders_df, _ = seed_data
    with_cancelled = validate_orders(
        pd.concat(
            [orders_df, pd.DataFrame([_cancelled_order()])], ignore_index=True
        ),
        valid_codes,
    )
    for po_id in ("PO-404", "PO-101", "PO-103", "PO-900"):
        with pytest.raises(ValueError):
            transition_bill_to_paid(with_cancelled, po_id)


def test_cancelled_orders_excluded(seed_data, valid_codes):
    finance_df, orders_df, _ = seed_data
    baseline = (
        calculate_budget_summary(finance_df, orders_df)
        .set_index("account_code")
        .loc["MED-001"]
    )
    with_cancelled = validate_orders(
        pd.concat(
            [orders_df, pd.DataFrame([_cancelled_order()])], ignore_index=True
        ),
        valid_codes,
    )
    row = (
        calculate_budget_summary(finance_df, with_cancelled)
        .set_index("account_code")
        .loc["MED-001"]
    )
    assert row["Paid"] == pytest.approx(baseline["Paid"])
    assert row["Unpaid_Bills"] == pytest.approx(baseline["Unpaid_Bills"])
    assert row["Open_Orders"] == pytest.approx(baseline["Open_Orders"])
    assert row["Budget_Exposure"] == pytest.approx(95.0)


def test_invalid_status_and_missing_column_rejected(seed_data, valid_codes):
    _, orders_df, _ = seed_data
    bad_status = orders_df.copy()
    bad_status.loc[0, "bill_status"] = "Refunded"
    with pytest.raises(ValueError):
        validate_orders(bad_status, valid_codes)

    missing_column = orders_df.drop(columns=["vendor"])
    with pytest.raises(ValueError):
        validate_orders(missing_column, valid_codes)


def test_stock_account_validation(seed_data, valid_codes):
    _, _, stock_df = seed_data
    bad_stock = stock_df.copy()
    bad_stock.loc[0, "account_code"] = "BAD-999"
    with pytest.raises(ValueError):
        validate_stock(bad_stock, valid_codes)


def test_medicine_stock_days_and_critical_flag(seed_data):
    _, _, stock_df = seed_data
    risk = calculate_stock_risk(stock_df)
    item = risk[risk["item_id"] == "ITEM-01"].iloc[0]
    assert item["Stock_Days"] == pytest.approx(3.0)
    assert item["Stock_Status"] == "Critical Stock Alert"


def test_zero_budget_no_division_by_zero(seed_data):
    finance_df, orders_df, _ = seed_data
    zero_finance = finance_df.copy()
    zero_finance.loc[
        zero_finance["account_code"] == "EMG-003", "revised_budget_pkr_m"
    ] = 0.0
    summary = calculate_budget_summary(zero_finance, orders_df)
    row = summary[summary["account_code"] == "EMG-003"].iloc[0]
    assert row["Exposure_Pct"] is None or pd.isna(row["Exposure_Pct"])
    assert row["Status"] == "Review"


def test_zero_consumption_and_summary_output(seed_data, valid_codes):
    finance_df, orders_df, stock_df = seed_data

    zero_stock = stock_df.copy()
    zero_stock.loc[zero_stock["item_id"] == "ITEM-02", "avg_daily_consumption"] = 0
    risk = calculate_stock_risk(zero_stock)
    item = risk[risk["item_id"] == "ITEM-02"].iloc[0]
    assert item["Stock_Days"] is None or pd.isna(item["Stock_Days"])
    assert item["Stock_Status"] == "No Consumption Data"

    updated = add_purchase_order(orders_df, _new_po(), valid_codes)
    summary = calculate_budget_summary(finance_df, updated)
    alerts = generate_management_summary(summary, risk)
    assert any("Red" in message for message in alerts)
    assert any("Critical Stock Alert" in message for message in alerts)
    assert len(alerts) == len(set(alerts))
