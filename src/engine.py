"""Backward-compatible calculation aliases for MEDIFUND AI.

The canonical deterministic engine lives in :mod:`src.calculator`. This module
keeps the legacy function names used by the dashboard and existing tests.
"""

from __future__ import annotations

from .calculator import (
    add_purchase_order,
    compute_budget_summary,
    compute_stock_days,
    transition_bill_to_paid,
)

calculate_budget_summary = compute_budget_summary
calculate_stock_risk = compute_stock_days

__all__ = [
    "add_purchase_order",
    "calculate_budget_summary",
    "calculate_stock_risk",
    "compute_budget_summary",
    "compute_stock_days",
    "transition_bill_to_paid",
]
