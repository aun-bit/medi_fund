"""Deterministic calculation engine for MEDIFUND AI (Milestone 2).

Implements non-duplicating commitment accounting (Paid + Unpaid Bills + Open
Orders, excluding Cancelled) and medicine stock-days math.

All monetary values use the ``*_pkr`` suffix and are in PKR millions.
No AI dependency: every formula and status is deterministic.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .alerts import classify_budget_status, classify_stock_status
from .loader import REQUIRED_ORDER_COLS, VALID_BILL_STATUSES, validate_orders


def compute_budget_summary(
    finance_df: pd.DataFrame,
    orders_df: pd.DataFrame,
) -> pd.DataFrame:
    """Return per-account budget exposure summary.

    Formula per ``account_code``:
        Budget_Exposure = Paid + Unpaid_Bills + Open_Orders
    ``Cancelled`` orders are excluded from every bucket so exposure is never
    double-counted or inflated by cancelled commitments.

    Missing/zero ``revised_budget_pkr`` yields ``Exposure_Pct = None`` and
    ``Status = "Review"`` (never divides by zero).

    Raises ``ValueError`` if an unknown ``bill_status`` is encountered.
    """
    if "bill_status" not in orders_df.columns:
        raise ValueError("orders_df is missing required column: bill_status")

    unknown_statuses = sorted(
        set(orders_df["bill_status"].astype(str)) - VALID_BILL_STATUSES
    )
    if unknown_statuses:
        raise ValueError(f"Unknown bill_status values: {unknown_statuses}")

    active = orders_df[orders_df["bill_status"] != "Cancelled"].copy()

    def _sum_by_status(status: str) -> pd.Series:
        subset = active[active["bill_status"] == status]
        return subset.groupby("account_code")["order_value_pkr"].sum()

    paid = _sum_by_status("Paid")
    unpaid = _sum_by_status("Unpaid Bill")
    open_orders = _sum_by_status("Open Order")

    summary = finance_df[
        ["account_code", "head_of_account", "revised_budget_pkr"]
    ].copy()
    summary["Paid"] = summary["account_code"].map(paid).fillna(0.0).astype(float)
    summary["Unpaid_Bills"] = summary["account_code"].map(unpaid).fillna(0.0).astype(float)
    summary["Open_Orders"] = (
        summary["account_code"].map(open_orders).fillna(0.0).astype(float)
    )
    summary["Budget_Exposure"] = (
        summary["Paid"] + summary["Unpaid_Bills"] + summary["Open_Orders"]
    )
    summary["Uncommitted_Budget"] = (
        summary["revised_budget_pkr"] - summary["Budget_Exposure"]
    )

    def _exposure_pct(row: pd.Series) -> float | None:
        budget = row["revised_budget_pkr"]
        if pd.isna(budget) or budget <= 0:
            return None
        return round((row["Budget_Exposure"] / budget) * 100.0, 2)

    summary["Exposure_Pct"] = summary.apply(_exposure_pct, axis=1)
    summary["Status"] = summary["Exposure_Pct"].apply(classify_budget_status)
    return summary


def compute_stock_days(stock_df: pd.DataFrame) -> pd.DataFrame:
    """Compute ``Stock_Days`` and ``Stock_Status`` for medicine stock.

    - Zero or missing ``avg_daily_consumption`` -> ``Stock_Days = None`` and
      ``Stock_Status = "No Consumption Data"``.
    - ``priority_tier == "Critical"`` with ``Stock_Days <= 5.0`` ->
      ``"Critical Low Stock"``.
    - Other items with ``Stock_Days <= 5.0`` -> ``"Low Stock"``.
    - Otherwise -> ``"Adequate"``.

    Rows are sorted ascending by ``Stock_Days`` with no-consumption rows last.
    """
    df = stock_df.copy()

    consumption = pd.to_numeric(df["avg_daily_consumption"], errors="coerce")
    units = pd.to_numeric(df["usable_stock_units"], errors="coerce")
    has_consumption = consumption.notna() & (consumption > 0) & units.notna()
    days = np.where(
        has_consumption,
        np.round(units.where(has_consumption) / consumption.where(has_consumption), 2),
        np.nan,
    )

    df["Stock_Days"] = days.astype(float)
    df["Stock_Status"] = [
        classify_stock_status(stock_days, tier)
        for stock_days, tier in zip(df["Stock_Days"], df["priority_tier"])
    ]

    df = df.sort_values(by="Stock_Days", ascending=True, na_position="last")
    return df.reset_index(drop=True)


def add_purchase_order(
    orders_df: pd.DataFrame,
    new_po_dict: dict,
    valid_account_codes: set[str],
) -> pd.DataFrame:
    """Validate and append a new purchase order, returning a new DataFrame.

    Raises ``ValueError`` on missing fields, duplicate ``po_id`` / non-empty
    ``invoice_id``, invalid status, unknown ``account_code``, negative or
    non-numeric amounts, or any other validation failure. The original
    ``orders_df`` is never mutated.
    """
    if not isinstance(new_po_dict, dict):
        raise ValueError("new_po_dict must be a dictionary of purchase order fields")

    missing_fields = [col for col in REQUIRED_ORDER_COLS if col not in new_po_dict]
    if missing_fields:
        raise ValueError(f"New purchase order is missing required fields: {missing_fields}")

    new_row = pd.DataFrame([{col: new_po_dict[col] for col in REQUIRED_ORDER_COLS}])
    combined = pd.concat([orders_df, new_row], ignore_index=True)
    return validate_orders(combined, set(valid_account_codes))


def transition_bill_to_paid(orders_df: pd.DataFrame, po_id: str) -> pd.DataFrame:
    """Transition an ``Unpaid Bill`` purchase order to ``Paid``.

    Only ``Unpaid Bill`` -> ``Paid`` is allowed. Missing POs and POs in any
    other status (``Open Order``, ``Paid``, ``Cancelled``) raise ``ValueError``.
    On success sets ``bill_status = "Paid"`` and
    ``paid_amount_pkr = order_value_pkr`` without changing total exposure.
    The original ``orders_df`` is never mutated.
    """
    df = orders_df.copy()
    mask = df["po_id"] == po_id
    if not mask.any():
        raise ValueError(f"Purchase order not found: {po_id}")

    current_status = df.loc[mask, "bill_status"].iloc[0]
    if current_status != "Unpaid Bill":
        raise ValueError(
            f"Purchase order {po_id} cannot be marked Paid from status '{current_status}'. "
            "Only 'Unpaid Bill' orders can be transitioned to Paid."
        )

    df.loc[mask, "bill_status"] = "Paid"
    df.loc[mask, "paid_amount_pkr"] = df.loc[mask, "order_value_pkr"]
    return df
