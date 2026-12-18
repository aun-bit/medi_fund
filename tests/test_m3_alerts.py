"""Milestone 3 tests: alert thresholds & management summary engine.

Covers required roadmap tests:
  - test_orange_and_critical_alerts_present
  - test_red_alert_shows_shortfall
  - test_all_clear_when_healthy
  - test_no_duplicate_alerts
Plus Critical no-consumption DATA FLAG checks and threshold boundaries.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.alerts import (
    DEFAULT_SUMMARY_MESSAGE,
    classify_budget_status,
    generate_management_summary,
)
from src.calculator import (
    add_purchase_order,
    compute_budget_summary,
    compute_stock_days,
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


def test_orange_and_critical_alerts_present(seed_data):
    finance_df, orders_df, stock_df = seed_data

    summary = compute_budget_summary(finance_df, orders_df)
    risk = compute_stock_days(stock_df)
    alerts = generate_management_summary(summary, risk)

    orange = [m for m in alerts if m.startswith("ORANGE")]
    critical = [m for m in alerts if m.startswith("CRITICAL STOCK")]

    # MED-001 (95%) and EMG-003 (90%) are Orange; MED-002 (81.25%) is Amber.
    assert len(orange) == 2
    assert any("MED-001" in m for m in orange)
    assert any("EMG-003" in m for m in orange)
    assert not any("MED-002" in m for m in alerts)

    # ITEM-01 (Critical, 3.0 days) triggers CRITICAL STOCK.
    assert len(critical) == 1
    assert "ITEM-01" in critical[0]
    assert "3.0" in critical[0]
    assert "Critical Low Stock" in critical[0]

    # Budget alerts include PKR-million units and actionable guidance.
    for msg in orange:
        assert "Rs." in msg and "M" in msg
        assert "Finance" in msg
        assert "Action:" in msg
    assert "resupply" in critical[0].lower()
    assert "Action:" in critical[0]

    assert not any(m.startswith(("RED", "REVIEW", "DATA FLAG")) for m in alerts)


def test_red_alert_shows_shortfall(seed_data, valid_codes):
    finance_df, orders_df, stock_df = seed_data

    updated = add_purchase_order(
        orders_df, _new_po(order_value_pkr=10.0), valid_codes
    )
    summary = compute_budget_summary(finance_df, updated)
    med = summary.set_index("account_code").loc["MED-001"]
    assert med["Exposure_Pct"] == pytest.approx(105.0)
    assert med["Status"] == "Red"

    alerts = generate_management_summary(summary, compute_stock_days(stock_df))
    red = [m for m in alerts if m.startswith("RED")]
    assert len(red) == 1
    msg = red[0]
    assert "MED-001" in msg
    assert "105.00%" in msg
    assert "Rs. 5.00M" in msg
    assert "shortfall" in msg.lower() or "overcommit" in msg.lower()
    assert "escalate" in msg.lower()
    assert "Red status" in msg


def test_exact_100_percent_red_zero_shortfall(seed_data, valid_codes):
    finance_df, orders_df, stock_df = seed_data

    # MED-001 seed exposure is 95; add 5 -> 100.0% exactly.
    updated = add_purchase_order(
        orders_df, _new_po(order_value_pkr=5.0), valid_codes
    )
    summary = compute_budget_summary(finance_df, updated)
    med = summary.set_index("account_code").loc["MED-001"]
    assert med["Exposure_Pct"] == pytest.approx(100.0)
    assert med["Status"] == "Red"

    alerts = generate_management_summary(summary, compute_stock_days(stock_df))
    red = [m for m in alerts if m.startswith("RED") and "MED-001" in m]
    assert len(red) == 1
    assert "100.00%" in red[0]
    assert "Rs. 0.00M" in red[0]


def test_all_clear_when_healthy():
    finance = pd.DataFrame(
        {
            "account_code": ["ACC-001", "ACC-002"],
            "head_of_account": ["Green Account", "Amber Account"],
            "revised_budget_pkr": [100.0, 100.0],
        }
    )
    orders = pd.DataFrame(
        {
            "account_code": ["ACC-001", "ACC-002"],
            "bill_status": ["Paid", "Paid"],
            "order_value_pkr": [30.0, 85.0],
        }
    )
    stock = pd.DataFrame(
        {
            "item_id": ["ITEM-SAFE", "ITEM-LOW"],
            "item_name": ["Safe Critical Stock", "Non-critical Low Stock"],
            "priority_tier": ["Critical", "High"],
            "usable_stock_units": [1000.0, 300.0],
            "avg_daily_consumption": [100.0, 100.0],
        }
    )

    summary = compute_budget_summary(finance, orders)
    assert list(summary["Status"]) == ["Green", "Amber"]

    risk = compute_stock_days(stock)
    statuses = risk.set_index("item_id")["Stock_Status"].to_dict()
    assert statuses["ITEM-SAFE"] == "Adequate"  # 10 days, Critical > 5
    assert statuses["ITEM-LOW"] == "Low Stock"  # 3 days, non-critical

    alerts = generate_management_summary(summary, risk)
    assert len(alerts) == 1
    assert alerts[0] == DEFAULT_SUMMARY_MESSAGE
    assert "ALL CLEAR" in alerts[0]
    for token in ("RED", "ORANGE", "REVIEW", "CRITICAL STOCK", "DATA FLAG"):
        assert token not in alerts[0]

    # Raw stock rows (without precomputed metrics) yield the same conclusion.
    assert generate_management_summary(summary, stock) == alerts


def test_no_duplicate_alerts(seed_data):
    finance_df, orders_df, stock_df = seed_data

    summary = compute_budget_summary(finance_df, orders_df)
    risk = compute_stock_days(stock_df)

    duplicated_summary = pd.concat([summary, summary], ignore_index=True)
    duplicated_stock = pd.concat([risk, risk], ignore_index=True)

    alerts = generate_management_summary(duplicated_summary, duplicated_stock)
    assert len(alerts) == len(set(alerts))
    # Seed: 1 critical stock alert + 2 orange account alerts.
    assert len(alerts) == 3


def test_critical_no_consumption_data_flag(seed_data):
    finance_df, orders_df, stock_df = seed_data
    summary = compute_budget_summary(finance_df, orders_df)

    for bad_value in (0.0, np.nan):
        modified = stock_df.astype({"avg_daily_consumption": float})
        modified.loc[
            modified["item_id"] == "ITEM-01", "avg_daily_consumption"
        ] = bad_value
        # Non-critical item with no data must NOT create a DATA FLAG.
        modified.loc[
            modified["item_id"] == "ITEM-02", "avg_daily_consumption"
        ] = bad_value

        risk = compute_stock_days(modified)
        alerts = generate_management_summary(summary, risk)

        data_flags = [m for m in alerts if m.startswith("DATA FLAG")]
        assert len(data_flags) == 1
        assert "ITEM-01" in data_flags[0]
        assert "No Consumption Data" in data_flags[0]
        assert "ITEM-02" not in data_flags[0]
        assert "verify" in data_flags[0].lower()
        assert "Action:" in data_flags[0]

        # Missing consumption must not be mislabeled as a stock-days alert.
        assert not any(
            m.startswith("CRITICAL STOCK") and "ITEM-01" in m for m in alerts
        )


def test_budget_threshold_boundaries():
    assert classify_budget_status(None) == "Review"
    assert classify_budget_status(np.nan) == "Review"
    assert classify_budget_status(0.0) == "Green"
    assert classify_budget_status(79.99) == "Green"
    assert classify_budget_status(80.0) == "Amber"
    assert classify_budget_status(89.99) == "Amber"
    assert classify_budget_status(90.0) == "Orange"
    assert classify_budget_status(99.99) == "Orange"
    assert classify_budget_status(100.0) == "Red"
    assert classify_budget_status(105.0) == "Red"


def test_review_alert_for_zero_or_missing_budget(seed_data):
    finance_df, orders_df, stock_df = seed_data

    modified = finance_df.astype({"revised_budget_pkr": float})
    modified.loc[modified["account_code"] == "EMG-003", "revised_budget_pkr"] = 0.0
    modified.loc[modified["account_code"] == "MED-002", "revised_budget_pkr"] = np.nan

    summary = compute_budget_summary(modified, orders_df)
    alerts = generate_management_summary(summary, compute_stock_days(stock_df))

    review_alerts = [m for m in alerts if m.startswith("REVIEW")]
    assert len(review_alerts) == 2
    joined = " ".join(review_alerts)
    assert "EMG-003" in joined
    assert "MED-002" in joined
    for msg in review_alerts:
        assert "revised_budget_pkr" in msg
        assert "before approving" in msg
