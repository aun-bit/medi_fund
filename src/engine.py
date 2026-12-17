"""Deterministic calculation engine for MEDIFUND AI.

Implements non-duplicating commitment accounting (Paid + Unpaid Bills + Open
Orders, excluding Cancelled) and medicine stock-days math.
"""

from __future__ import annotations

import pandas as pd

from .alerts import classify_budget_status, classify_stock_status
from .loader import REQUIRED_ORDER_COLS, VALID_BILL_STATUSES, validate_orders


def calculate_budget_summary(
    finance_df: pd.DataFrame,
    orders_df: pd.DataFrame,
) -> pd.DataFrame:
    """Return per-account budget exposure summary.

    Raises ``ValueError`` if an unknown ``bill_status`` is encountered.
    """
    unknown_statuses = sorted(set(orders_df["bill_status"].astype(str)) - VALID_BILL_STATUSES)
    if unknown_statuses:
        raise ValueError(f"Unknown bill_status values: {unknown_statuses}")

    active = orders_df[orders_df["bill_status"] != "Cancelled"].copy()

    def _sum_by_status(status: str) -> pd.Series:
        subset = active[active["bill_status"] == status]
        return subset.groupby("account_code")["order_value_pkr_m"].sum()

    paid = _sum_by_status("Paid")
    unpaid = _sum_by_status("Unpaid Bill")
    open_orders = _sum_by_status("Open Order")

    summary = finance_df[
        ["account_code", "head_of_account", "revised_budget_pkr_m"]
    ].copy()
    summary["Paid"] = summary["account_code"].map(paid).fillna(0.0)
    summary["Unpaid_Bills"] = summary["account_code"].map(unpaid).fillna(0.0)
    summary["Open_Orders"] = summary["account_code"].map(open_orders).fillna(0.0)
    summary["Budget_Exposure"] = summary["Paid"] + summary["Unpaid_Bills"] + summary["Open_Orders"]
    summary["Uncommitted_Budget"] = (
        summary["revised_budget_pkr_m"] - summary["Budget_Exposure"]
    )

    def _exposure_pct(row: pd.Series) -> float | None:
        budget = row["revised_budget_pkr_m"]
        if pd.isna(budget) or budget <= 0:
            return None
        return round((row["Budget_Exposure"] / budget) * 100.0, 2)

    summary["Exposure_Pct"] = summary.apply(_exposure_pct, axis=1)
    summary["Status"] = summary["Exposure_Pct"].apply(classify_budget_status)
    return summary


def calculate_stock_risk(stock_df: pd.DataFrame) -> pd.DataFrame:
    """Compute stock days remaining and risk status, sorted ascending by days.

    Rows without usable consumption data are placed last.
    """
    df = stock_df.copy()

    def _stock_days(row: pd.Series) -> float | None:
        consumption = row["avg_daily_consumption"]
        if pd.isna(consumption) or consumption <= 0:
            return None
        units = row["usable_stock_units"]
        if pd.isna(units):
            return None
        return round(float(units) / float(consumption), 2)

    df["Stock_Days"] = df.apply(_stock_days, axis=1)
    df["Stock_Status"] = df.apply(
        lambda row: classify_stock_status(row["Stock_Days"], row["priority_tier"]),
        axis=1,
    )
    df = df.sort_values(by="Stock_Days", ascending=True, na_position="last")
    return df.reset_index(drop=True)


def add_purchase_order(
    orders_df: pd.DataFrame,
    new_po_dict: dict,
    valid_account_codes: set[str],
) -> pd.DataFrame:
    """Validate and append a new purchase order, returning a new DataFrame.

    Raises ``ValueError`` on missing fields, duplicate ``po_id`` / non-empty
    ``invoice_id``, invalid status, bad ``account_code``, or any other
    validation failure.
    """
    missing_fields = [col for col in REQUIRED_ORDER_COLS if col not in new_po_dict]
    if missing_fields:
        raise ValueError(f"New purchase order is missing required fields: {missing_fields}")

    new_row = pd.DataFrame([{col: new_po_dict[col] for col in REQUIRED_ORDER_COLS}])
    combined = pd.concat([orders_df, new_row], ignore_index=True)
    return validate_orders(combined, set(valid_account_codes))


def transition_bill_to_paid(orders_df: pd.DataFrame, po_id: str) -> pd.DataFrame:
    """Transition an ``Unpaid Bill`` purchase order to ``Paid``.

    Preconditions: ``po_id`` must exist and have ``bill_status == "Unpaid Bill"``;
    otherwise raise ``ValueError``. On success sets ``bill_status = "Paid"`` and
    ``paid_amount_pkr_m = order_value_pkr_m`` without changing total exposure.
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
    df.loc[mask, "paid_amount_pkr_m"] = df.loc[mask, "order_value_pkr_m"]
    return df
