"""Alert rules, status classification, and management summary templates.

All financial/stock thresholds are deterministic and rule-based with zero AI
dependency. Budget alerts display PKR-million amounts as ``Rs. ...M``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULT_SUMMARY_MESSAGE = (
    "ALL CLEAR — Finance, Medicine, and Procurement accounts and essential "
    "medicine stock are within normal thresholds. Continue routine monitoring."
)

BUDGET_STATUS_LABELS = {
    "Review": "Missing or zero budget",
    "Green": "Routine monitoring",
    "Amber": "Review upcoming procurement needs",
    "Orange": "Notify Finance and department head",
    "Red": "Budget exhausted or exceeded — immediate escalation required",
}

BUDGET_STATUS_COLORS = {
    "Review": "gray",
    "Green": "green",
    "Amber": "amber",
    "Orange": "orange",
    "Red": "red",
}

STOCK_STATUS_COLORS = {
    "Critical Low Stock": "red",
    "Low Stock": "orange",
    "Adequate": "green",
    "No Consumption Data": "gray",
}

# Exact budget exposure thresholds (percent of revised_budget_pkr).
GREEN_MAX_EXCLUSIVE = 80.0
AMBER_MIN = 80.0
AMBER_MAX_EXCLUSIVE = 90.0
ORANGE_MIN = 90.0
ORANGE_MAX_EXCLUSIVE = 100.0
RED_MIN = 100.0


def classify_budget_status(exposure_pct: float | None) -> str:
    """Map an exposure percentage to its deterministic budget alert status.

    Thresholds:
      - Green:  < 80%
      - Amber:  80% to 89.99%
      - Orange: 90% to 99.99%
      - Red:    >= 100%
      - Review: missing/zero budget (``exposure_pct`` is None/NaN)
    """
    if exposure_pct is None or pd.isna(exposure_pct):
        return "Review"
    if exposure_pct < GREEN_MAX_EXCLUSIVE:
        return "Green"
    if exposure_pct < AMBER_MAX_EXCLUSIVE:
        return "Amber"
    if exposure_pct < ORANGE_MAX_EXCLUSIVE:
        return "Orange"
    return "Red"


def classify_stock_status(stock_days: float | None, priority_tier: str) -> str:
    """Map stock-days remaining and priority tier to a deterministic stock status.

    Zero/missing consumption yields ``No Consumption Data``. Critical-tier items
    at or below 5.0 days are flagged ``Critical Low Stock``; other items at or
    below 5.0 days are ``Low Stock``; everything else is ``Adequate``.
    """
    if stock_days is None or pd.isna(stock_days):
        return "No Consumption Data"
    if stock_days <= 5.0:
        return "Critical Low Stock" if priority_tier == "Critical" else "Low Stock"
    return "Adequate"


def _with_stock_metrics(stock_df: pd.DataFrame) -> pd.DataFrame:
    """Return stock rows with Stock_Days/Stock_Status available for alerts.

    Accepts either the output of ``src.calculator.compute_stock_days`` or raw
    stock rows, computing any missing metrics deterministically.
    """
    df = stock_df.copy()
    if "Stock_Days" not in df.columns:
        consumption = pd.to_numeric(df["avg_daily_consumption"], errors="coerce")
        units = pd.to_numeric(df["usable_stock_units"], errors="coerce")
        valid = consumption.notna() & (consumption > 0) & units.notna()
        days = np.where(
            valid,
            np.round(units.where(valid) / consumption.where(valid), 2),
            np.nan,
        )
        df["Stock_Days"] = days.astype(float)
    if "Stock_Status" not in df.columns:
        df["Stock_Status"] = [
            classify_stock_status(stock_days, tier)
            for stock_days, tier in zip(df["Stock_Days"], df["priority_tier"])
        ]
    return df


def generate_management_summary(
    summary_df: pd.DataFrame,
    stock_df: pd.DataFrame,
) -> list[str]:
    """Return deduplicated, urgency-ordered plain-language management alerts.

    Priority order:
      1. RED budget accounts (explicit Rs. shortfall/overcommitment amount)
      2. CRITICAL STOCK items (Critical tier with Stock_Days <= 5.0)
      3. DATA FLAG alerts (Critical items with No Consumption Data)
      4. ORANGE budget accounts
      5. REVIEW budget accounts (missing/zero revised budget)
      6. Single ALL CLEAR message when nothing is triggered
    """
    messages: list[str] = []
    seen: set[str] = set()

    def _add(message: str) -> None:
        if message not in seen:
            seen.add(message)
            messages.append(message)

    stock = _with_stock_metrics(stock_df)

    # 1. RED budget accounts (exposure >= 100%)
    for _, row in summary_df.iterrows():
        if row["Status"] != "Red":
            continue
        name = row["head_of_account"]
        code = row["account_code"]
        pct = float(row["Exposure_Pct"])
        budget = float(row["revised_budget_pkr"])
        exposure = float(row["Budget_Exposure"])
        shortfall = max(exposure - budget, 0.0)
        _add(
            f"RED — {name} ({code}): budget exposure {pct:.2f}% (Red status); "
            f"Rs. {shortfall:.2f}M shortfall/overcommitment. "
            "Action: freeze new procurement and escalate to Finance immediately."
        )

    # 2. CRITICAL STOCK items (Critical tier, Stock_Days <= 5.0)
    for _, srow in stock.iterrows():
        if srow["priority_tier"] != "Critical":
            continue
        stock_days = srow["Stock_Days"]
        if pd.isna(stock_days) or float(stock_days) > 5.0:
            continue
        _add(
            f"CRITICAL STOCK — {srow['item_name']} ({srow['item_id']}): "
            f"Critical Low Stock with {float(stock_days):.1f} stock days remaining. "
            "Action: resupply immediately and confirm priority with clinical staff."
        )

    # 3. DATA FLAG alerts (Critical items with no consumption data)
    for _, srow in stock.iterrows():
        if (
            srow["priority_tier"] == "Critical"
            and srow["Stock_Status"] == "No Consumption Data"
        ):
            _add(
                f"DATA FLAG — {srow['item_name']} ({srow['item_id']}): "
                "Critical item has No Consumption Data. "
                "Action: verify avg_daily_consumption and stock records before resupply."
            )

    # 4. ORANGE budget accounts (90% to 99.99%)
    for _, row in summary_df.iterrows():
        if row["Status"] != "Orange":
            continue
        _add(
            f"ORANGE — {row['head_of_account']} ({row['account_code']}): "
            f"budget exposure {float(row['Exposure_Pct']):.2f}% (Orange status) with "
            f"Rs. {float(row['Uncommitted_Budget']):.2f}M uncommitted. "
            "Action: notify Finance and department head and review upcoming procurement."
        )

    # 5. REVIEW budget accounts (missing or zero revised budget)
    for _, row in summary_df.iterrows():
        if row["Status"] != "Review":
            continue
        _add(
            f"REVIEW — {row['head_of_account']} ({row['account_code']}): "
            "revised budget is missing or zero (Review status). "
            "Action: verify and enter revised_budget_pkr before approving procurement."
        )

    if not messages:
        messages.append(DEFAULT_SUMMARY_MESSAGE)
    return messages
