"""Alert rules, status classification, and management summary templates.

All financial/stock thresholds are deterministic and rule-based.
"""

from __future__ import annotations

import pandas as pd

DEFAULT_SUMMARY_MESSAGE = (
    "All accounts and essential medicine stock are within normal thresholds."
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
    "Critical Stock Alert": "red",
    "Adequate": "green",
    "No Consumption Data": "gray",
    "No Consumption Data (Review)": "gray",
}


def classify_budget_status(exposure_pct: float | None) -> str:
    """Map an exposure percentage to its budget alert status."""
    if exposure_pct is None or pd.isna(exposure_pct):
        return "Review"
    if exposure_pct < 80:
        return "Green"
    if exposure_pct < 90:
        return "Amber"
    if exposure_pct < 100:
        return "Orange"
    return "Red"


def classify_stock_status(stock_days: float | None, priority_tier: str) -> str:
    """Map stock-days remaining and priority tier to a stock risk status."""
    if stock_days is None or pd.isna(stock_days):
        status = "No Consumption Data"
        if priority_tier == "Critical":
            status += " (Review)"
        return status
    if priority_tier == "Critical" and stock_days <= 5.0:
        return "Critical Stock Alert"
    return "Adequate"


def generate_management_summary(
    summary_df: pd.DataFrame,
    stock_df: pd.DataFrame,
) -> list[str]:
    """Return deduplicated, urgency-ordered plain-language recommendations.

    Order of urgency:
      1. Red budget accounts
      2. Critical Stock Alert items
      3. Orange and Review budget accounts
      4. Default all-clear message if nothing is triggered
    """
    messages: list[str] = []
    seen: set[str] = set()

    def _add(message: str) -> None:
        if message not in seen:
            seen.add(message)
            messages.append(message)

    # 1. Red budget accounts (budget exhausted or exceeded)
    for _, row in summary_df.iterrows():
        if row["Status"] != "Red":
            continue
        name = row["head_of_account"]
        code = row["account_code"]
        pct = row["Exposure_Pct"]
        budget = row["revised_budget_pkr_m"]
        exposure = row["Budget_Exposure"]
        if pct > 100:
            over = exposure - budget
            _add(
                f"Red — {name} ({code}): budget exceeded at {pct:.1f}% exposure "
                f"(overcommitted by Rs. {over:.2f}M). Immediate escalation required."
            )
        else:
            _add(
                f"Red — {name} ({code}): budget exhausted at {pct:.1f}% exposure "
                f"(Rs. {budget:.2f}M fully committed). Escalate before new commitments."
            )

    # 2. Critical stock items
    for _, srow in stock_df.iterrows():
        if srow["Stock_Status"] != "Critical Stock Alert":
            continue
        _add(
            f"Critical Stock Alert — {srow['item_name']} ({srow['item_id']}): "
            f"{srow['Stock_Days']} stock days remaining. Resupply immediately."
        )

    # 3. Orange budget accounts
    for _, row in summary_df.iterrows():
        if row["Status"] != "Orange":
            continue
        _add(
            f"Orange — {row['head_of_account']} ({row['account_code']}): "
            f"{row['Exposure_Pct']:.1f}% exposure with Rs. "
            f"{row['Uncommitted_Budget']:.2f}M uncommitted. Notify Finance and department head."
        )

    # 4. Review budget accounts (missing or zero budget)
    for _, row in summary_df.iterrows():
        if row["Status"] != "Review":
            continue
        _add(
            f"Review — {row['head_of_account']} ({row['account_code']}): "
            "budget is missing or zero. Verify the revised budget before approving procurement."
        )

    if not messages:
        messages.append(DEFAULT_SUMMARY_MESSAGE)
    return messages
