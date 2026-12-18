"""Milestone 2 tests: deterministic commitment accounting & stock engine.

Covers required roadmap tests:
  - test_med001_seed_95_orange
  - test_add_po_triggers_105_red
  - test_unpaid_to_paid_preserves_exposure
  - test_transition_rejects_non_unpaid
  - test_cancelled_excluded
  - test_zero_budget_review
  - test_zero_consumption_no_data
  - test_critical_stock_3_days
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.calculator import (
    add_purchase_order,
    compute_budget_summary,
    compute_stock_days,
    transition_bill_to_paid,
)
from src.loader import load_data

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
        "order_value_pkr": 10.0,
        "invoice_id": "",
        "bill_status": "Open Order",
        "paid_amount_pkr": 0.0,
        "order_date": "2026-12-17",
    }
    base.update(overrides)
    return base


def _med001_row(summary: pd.DataFrame) -> pd.Series:
    return summary.set_index("account_code").loc["MED-001"]


def test_med001_seed_95_orange(seed_data):
    finance_df, orders_df, _ = seed_data

    summary = compute_budget_summary(finance_df, orders_df)
    med = _med001_row(summary)

    # Paid 60 + Unpaid Bill 20 + Open Order 15 = 95 (no double counting).
    assert med["Paid"] == pytest.approx(60.0)
    assert med["Unpaid_Bills"] == pytest.approx(20.0)
    assert med["Open_Orders"] == pytest.approx(15.0)
    assert med["Budget_Exposure"] == pytest.approx(95.0)
    assert med["Uncommitted_Budget"] == pytest.approx(5.0)
    assert med["Exposure_Pct"] == pytest.approx(95.0)
    assert med["Status"] == "Orange"

    # All three Finance accounts follow the same deterministic formula.
    by_code = summary.set_index("account_code")
    med002 = by_code.loc["MED-002"]
    assert med002["Budget_Exposure"] == pytest.approx(65.0)
    assert med002["Exposure_Pct"] == pytest.approx(81.25)
    assert med002["Status"] == "Amber"

    emg003 = by_code.loc["EMG-003"]
    assert emg003["Budget_Exposure"] == pytest.approx(45.0)
    assert emg003["Exposure_Pct"] == pytest.approx(90.0)
    assert emg003["Status"] == "Orange"


def test_add_po_triggers_105_red(seed_data, valid_codes):
    finance_df, orders_df, _ = seed_data

    updated = add_purchase_order(orders_df, _new_po(order_value_pkr=10.0), valid_codes)
    assert len(updated) == len(orders_df) + 1

    med = _med001_row(compute_budget_summary(finance_df, updated))
    assert med["Paid"] == pytest.approx(60.0)
    assert med["Unpaid_Bills"] == pytest.approx(20.0)
    assert med["Open_Orders"] == pytest.approx(25.0)
    assert med["Budget_Exposure"] == pytest.approx(105.0)
    assert med["Uncommitted_Budget"] == pytest.approx(-5.0)
    assert med["Exposure_Pct"] == pytest.approx(105.0)
    assert med["Status"] == "Red"

    # Original input data is never mutated by the add operation.
    assert len(orders_df) == 9
    assert _med001_row(compute_budget_summary(finance_df, orders_df))[
        "Budget_Exposure"
    ] == pytest.approx(95.0)


def test_unpaid_to_paid_preserves_exposure(seed_data):
    finance_df, orders_df, _ = seed_data

    baseline = _med001_row(compute_budget_summary(finance_df, orders_df))
    updated = transition_bill_to_paid(orders_df, "PO-102")

    after = _med001_row(compute_budget_summary(finance_df, updated))
    assert after["Paid"] == pytest.approx(80.0)
    assert after["Unpaid_Bills"] == pytest.approx(0.0)
    assert after["Open_Orders"] == pytest.approx(15.0)
    assert after["Budget_Exposure"] == pytest.approx(baseline["Budget_Exposure"])
    assert after["Budget_Exposure"] == pytest.approx(95.0)
    assert after["Exposure_Pct"] == pytest.approx(95.0)
    assert after["Status"] == "Orange"

    po = updated[updated["po_id"] == "PO-102"].iloc[0]
    assert po["bill_status"] == "Paid"
    assert po["paid_amount_pkr"] == pytest.approx(po["order_value_pkr"])
    assert po["paid_amount_pkr"] == pytest.approx(20.0)

    # Original DataFrame is not mutated.
    original_po = orders_df[orders_df["po_id"] == "PO-102"].iloc[0]
    assert original_po["bill_status"] == "Unpaid Bill"
    assert original_po["paid_amount_pkr"] == pytest.approx(0.0)


def test_transition_rejects_non_unpaid(seed_data, valid_codes):
    _, orders_df, _ = seed_data

    with_cancelled = add_purchase_order(
        orders_df,
        _new_po(
            po_id="PO-900",
            order_value_pkr=50.0,
            bill_status="Cancelled",
            paid_amount_pkr=0.0,
        ),
        valid_codes,
    )
    assert (
        with_cancelled.loc[with_cancelled["po_id"] == "PO-900", "bill_status"].iloc[0]
        == "Cancelled"
    )

    # Missing PO, Paid, Open Order, and Cancelled are all rejected.
    for po_id in ("PO-404", "PO-101", "PO-103", "PO-900"):
        with pytest.raises(ValueError):
            transition_bill_to_paid(with_cancelled, po_id)

    # Failed transitions never mutate input statuses.
    assert orders_df.loc[orders_df["po_id"] == "PO-101", "bill_status"].iloc[0] == "Paid"
    assert (
        orders_df.loc[orders_df["po_id"] == "PO-103", "bill_status"].iloc[0]
        == "Open Order"
    )


def test_cancelled_excluded(seed_data, valid_codes):
    finance_df, orders_df, _ = seed_data

    cancelled_po = _new_po(
        po_id="PO-CAN-1",
        account_code="MED-001",
        order_value_pkr=50.0,
        bill_status="Cancelled",
        paid_amount_pkr=0.0,
    )
    updated = add_purchase_order(orders_df, cancelled_po, valid_codes)
    assert len(updated) == len(orders_df) + 1

    med = _med001_row(compute_budget_summary(finance_df, updated))
    assert med["Paid"] == pytest.approx(60.0)
    assert med["Unpaid_Bills"] == pytest.approx(20.0)
    assert med["Open_Orders"] == pytest.approx(15.0)
    assert med["Budget_Exposure"] == pytest.approx(95.0)
    assert med["Exposure_Pct"] == pytest.approx(95.0)
    assert med["Status"] == "Orange"


def test_zero_budget_review(seed_data):
    finance_df, orders_df, _ = seed_data

    modified = finance_df.astype({"revised_budget_pkr": float})
    modified.loc[modified["account_code"] == "EMG-003", "revised_budget_pkr"] = 0.0
    modified.loc[modified["account_code"] == "MED-002", "revised_budget_pkr"] = np.nan

    summary = compute_budget_summary(modified, orders_df).set_index("account_code")

    for code in ("EMG-003", "MED-002"):
        row = summary.loc[code]
        assert row["Exposure_Pct"] is None or pd.isna(row["Exposure_Pct"])
        assert row["Status"] == "Review"

    # Healthy account is unaffected and no division-by-zero occurred.
    med001 = summary.loc["MED-001"]
    assert med001["Exposure_Pct"] == pytest.approx(95.0)
    assert med001["Status"] == "Orange"


def test_zero_consumption_no_data(seed_data):
    _, _, stock_df = seed_data

    modified = stock_df.astype({"avg_daily_consumption": float})
    modified.loc[modified["item_id"] == "ITEM-01", "avg_daily_consumption"] = 0.0
    modified.loc[modified["item_id"] == "ITEM-02", "avg_daily_consumption"] = np.nan
    modified.loc[modified["item_id"] == "ITEM-03", "avg_daily_consumption"] = 0.0

    risk = compute_stock_days(modified)
    assert len(risk) == len(stock_df)

    risk_by_id = risk.set_index("item_id")
    for item_id in ("ITEM-01", "ITEM-02", "ITEM-03"):
        row = risk_by_id.loc[item_id]
        assert row["Stock_Days"] is None or pd.isna(row["Stock_Days"])
        assert row["Stock_Status"] == "No Consumption Data"

    # Unaffected item still computes correctly.
    item04 = risk_by_id.loc["ITEM-04"]
    assert item04["Stock_Days"] == pytest.approx(5.0)
    assert item04["Stock_Status"] == "Low Stock"


def test_critical_stock_3_days(seed_data):
    _, _, stock_df = seed_data

    risk = compute_stock_days(stock_df)
    by_id = risk.set_index("item_id")

    item01 = by_id.loc["ITEM-01"]
    assert item01["priority_tier"] == "Critical"
    assert item01["Stock_Days"] == pytest.approx(3.0)
    assert item01["Stock_Status"] == "Critical Low Stock"

    # Boundary at exactly 5.0 days for non-critical tier.
    item04 = by_id.loc["ITEM-04"]
    assert item04["Stock_Days"] == pytest.approx(5.0)
    assert item04["Stock_Status"] == "Low Stock"

    # Adequate items are above 5.0 days.
    assert by_id.loc["ITEM-02", "Stock_Days"] == pytest.approx(8.0)
    assert by_id.loc["ITEM-02", "Stock_Status"] == "Adequate"
    assert by_id.loc["ITEM-03", "Stock_Days"] == pytest.approx(25.0)
    assert by_id.loc["ITEM-03", "Stock_Status"] == "Adequate"

    # Sorted ascending by Stock_Days.
    assert list(risk["item_id"]) == ["ITEM-01", "ITEM-04", "ITEM-02", "ITEM-03"]


def test_critical_boundary_at_five_days(seed_data):
    _, _, stock_df = seed_data

    modified = stock_df.copy()
    # ITEM-02: 750 units / 150 per day = 5.0 days; promote to Critical tier.
    modified.loc[modified["item_id"] == "ITEM-02", "usable_stock_units"] = 750.0
    modified.loc[modified["item_id"] == "ITEM-02", "priority_tier"] = "Critical"

    risk = compute_stock_days(modified).set_index("item_id")
    assert risk.loc["ITEM-02", "Stock_Days"] == pytest.approx(5.0)
    assert risk.loc["ITEM-02", "Stock_Status"] == "Critical Low Stock"


def test_add_po_rejects_invalid_and_duplicates(seed_data, valid_codes):
    finance_df, orders_df, _ = seed_data

    missing_field = _new_po()
    del missing_field["vendor"]
    with pytest.raises(ValueError):
        add_purchase_order(orders_df, missing_field, valid_codes)

    with pytest.raises(ValueError):
        add_purchase_order(orders_df, _new_po(po_id="PO-101"), valid_codes)

    with pytest.raises(ValueError):
        add_purchase_order(
            orders_df, _new_po(po_id="PO-998", invoice_id="INV-501"), valid_codes
        )

    with pytest.raises(ValueError):
        add_purchase_order(
            orders_df, _new_po(po_id="PO-998", account_code="BAD-999"), valid_codes
        )

    with pytest.raises(ValueError):
        add_purchase_order(
            orders_df, _new_po(po_id="PO-998", bill_status="Refunded"), valid_codes
        )

    with pytest.raises(ValueError):
        add_purchase_order(
            orders_df,
            _new_po(
                po_id="PO-998",
                bill_status="Paid",
                paid_amount_pkr=9.0,
            ),
            valid_codes,
        )

    # Multiple new Open Orders with blank invoice_id are accepted.
    updated = add_purchase_order(orders_df, _new_po(po_id="PO-997"), valid_codes)
    updated = add_purchase_order(updated, _new_po(po_id="PO-996"), valid_codes)
    assert len(updated) == len(orders_df) + 2
    # Rejected submissions never mutated the original DataFrame.
    assert len(orders_df) == 9
    assert (
        _med001_row(compute_budget_summary(finance_df, orders_df))["Budget_Exposure"]
        == pytest.approx(95.0)
    )
