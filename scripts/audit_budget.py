"""Milestone 3: FY 2026-27 budget, ledger & payables reconciliation.

Reconciles:
- ``budget_releases.csv``: approved/revised budget and cash releases
- ``monthly_budget_ledger.csv``: monthly releases, commitments, actuals
- ``purchase_orders_invoices.csv``: PO values, paid amounts, payable balances

All monetary values are PKR millions (Rs. Million). Aggregations are built
independently per table and combined by ``account_code`` (one row per account)
so rows are never double-counted via joins.

Outputs JSON + Markdown summaries and prints a side-by-side summary table.
Exit code 1 if any arithmetic reconciliation check fails.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLEAN_DIR = ROOT / "data" / "clean"
DEFAULT_OUT_DIR = ROOT / "reports"

TOLERANCE = 0.01  # PKR millions
EPS = 1e-9

ACCOUNT_ORDER = ["A03927", "A03305", "A03942"]


def _r(value: Any, digits: int = 6) -> float:
    """Round numeric output to avoid floating-point noise in JSON/Markdown."""
    return round(float(value), digits)


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce")


def load_tables(clean_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    clean_dir = Path(clean_dir)
    br = pd.read_csv(clean_dir / "budget_releases.csv")
    ml = pd.read_csv(clean_dir / "monthly_budget_ledger.csv")
    po = pd.read_csv(clean_dir / "purchase_orders_invoices.csv")

    for col in (
        "approved_budget_pkr_million",
        "revised_budget_pkr_million",
        "cash_releases_pkr_million",
    ):
        br[col] = _num(br, col)
    for col in (
        "monthly_release_pkr_million",
        "committed_pkr_million",
        "actual_expenditure_pkr_million",
        "uncommitted_release_pkr_million",
    ):
        ml[col] = _num(ml, col)
    for col in (
        "po_value_pkr_million",
        "paid_pkr_million",
        "payable_balance_pkr_million",
    ):
        po[col] = _num(po, col)
    return br, ml, po


def build_audit(
    br: pd.DataFrame,
    ml: pd.DataFrame,
    po: pd.DataFrame,
    clean_dir: Path,
    tolerance: float = TOLERANCE,
) -> dict[str, Any]:
    """Compute reconciled account-level summary, flags, and checks."""
    br = br.copy()
    ml = ml.copy()
    po = po.copy()

    # --- Duplicate / double-counting guards -------------------------------
    br_dup_keys = int(br.duplicated(subset=["facility_id", "account_code"]).sum())
    ml_dup_keys = int(
        ml.duplicated(subset=["facility_id", "account_code", "year_month"]).sum()
    )
    po_dup_keys = int(po.duplicated(subset=["po_id"]).sum())

    # --- Per-table aggregations by account_code ---------------------------
    br_agg = br.groupby("account_code", as_index=False).agg(
        facility_count=("facility_id", "nunique"),
        approved_budget_pkr_million=("approved_budget_pkr_million", "sum"),
        revised_budget_pkr_million=("revised_budget_pkr_million", "sum"),
        cash_releases_pkr_million=("cash_releases_pkr_million", "sum"),
    )

    ml["_overrun_amount"] = (
        ml["committed_pkr_million"] - ml["monthly_release_pkr_million"]
    ).clip(lower=0.0)
    ml["_is_overrun"] = (
        ml["committed_pkr_million"] > ml["monthly_release_pkr_million"] + EPS
    )
    ml["_uncommitted_check_diff"] = ml["uncommitted_release_pkr_million"] - (
        ml["monthly_release_pkr_million"] - ml["committed_pkr_million"]
    )
    ml_agg = ml.groupby("account_code", as_index=False).agg(
        monthly_release_pkr_million=("monthly_release_pkr_million", "sum"),
        committed_pkr_million=("committed_pkr_million", "sum"),
        actual_expenditure_pkr_million=("actual_expenditure_pkr_million", "sum"),
        uncommitted_release_pkr_million=("uncommitted_release_pkr_million", "sum"),
        ledger_row_count=("year_month", "size"),
        overrun_row_count=("_is_overrun", "sum"),
        overrun_amount_pkr_million=("_overrun_amount", "sum"),
        max_ledger_uncommitted_diff=("_uncommitted_check_diff", lambda s: s.abs().max()),
    )

    po["_is_paid_status"] = po["payment_status"].eq("Paid")
    po["_is_partial_status"] = po["payment_status"].eq("Partial")
    po["_is_unpaid_status"] = po["payment_status"].eq("Unpaid")
    po["_has_payable"] = po["payable_balance_pkr_million"] > EPS
    po["_po_value_check_diff"] = po["po_value_pkr_million"] - (
        po["paid_pkr_million"] + po["payable_balance_pkr_million"]
    )
    po_agg = po.groupby("account_code", as_index=False).agg(
        po_count=("po_id", "size"),
        paid_po_count=("_is_paid_status", "sum"),
        partial_po_count=("_is_partial_status", "sum"),
        unpaid_po_count=("_is_unpaid_status", "sum"),
        payable_po_count=("_has_payable", "sum"),
        po_value_pkr_million=("po_value_pkr_million", "sum"),
        paid_pkr_million=("paid_pkr_million", "sum"),
        payable_exposure_pkr_million=("payable_balance_pkr_million", "sum"),
        max_po_value_check_diff=("_po_value_check_diff", lambda s: s.abs().max()),
    )

    acct_agg = (
        br_agg.merge(ml_agg, on="account_code", how="outer", validate="one_to_one")
        .merge(po_agg, on="account_code", how="outer", validate="one_to_one")
        .fillna(0.0)
    )
    acct_agg["account_code"] = acct_agg["account_code"].astype(str)
    accounts = [a for a in ACCOUNT_ORDER if a in set(acct_agg["account_code"])]
    accounts += sorted(set(acct_agg["account_code"]) - set(accounts))
    acct_agg["_order"] = acct_agg["account_code"].map({a: i for i, a in enumerate(accounts)})
    acct_agg = acct_agg.sort_values("_order").drop(columns=["_order"])

    by_account: dict[str, dict[str, Any]] = {}
    for _, row in acct_agg.iterrows():
        account = str(row["account_code"])
        revised = float(row["revised_budget_pkr_million"])
        cash = float(row["cash_releases_pkr_million"])
        monthly_release = float(row["monthly_release_pkr_million"])
        committed = float(row["committed_pkr_million"])
        uncommitted = float(row["uncommitted_release_pkr_million"])
        po_value = float(row["po_value_pkr_million"])
        paid = float(row["paid_pkr_million"])
        payable = float(row["payable_exposure_pkr_million"])
        overrun_rows = int(row["overrun_row_count"])
        overrun_amount = float(row["overrun_amount_pkr_million"])

        ratio = cash / revised if revised > 0 else None
        lag_pkr = revised - cash
        lag_pct = (1.0 - ratio) * 100.0 if ratio is not None else None
        release_lag_flag = ratio is not None and ratio < (1.0 - EPS)
        cumulative_overrun = committed > monthly_release + EPS
        commitment_overrun_flag = overrun_rows > 0 or cumulative_overrun
        payable_flag = payable > EPS
        ledger_vs_budget_cash_diff = monthly_release - cash
        payable_pct = (payable / po_value * 100.0) if po_value > 0 else None

        flags: list[str] = []
        if release_lag_flag:
            flags.append("RELEASE_LAG")
        if commitment_overrun_flag:
            flags.append("COMMITMENT_OVERRUN")
        if payable_flag:
            flags.append("PAYABLE_EXPOSURE")

        by_account[account] = {
            "facility_count": int(row["facility_count"]),
            "approved_budget_pkr_million": _r(row["approved_budget_pkr_million"]),
            "revised_budget_pkr_million": _r(revised),
            "cash_releases_pkr_million": _r(cash),
            "monthly_release_pkr_million": _r(monthly_release),
            "committed_pkr_million": _r(committed),
            "actual_expenditure_pkr_million": _r(row["actual_expenditure_pkr_million"]),
            "uncommitted_release_pkr_million": _r(uncommitted),
            "ledger_row_count": int(row["ledger_row_count"]),
            "release_lag_pkr_million": _r(lag_pkr),
            "cash_release_to_revised_ratio": None if ratio is None else _r(ratio),
            "release_lag_pct": None if lag_pct is None else _r(lag_pct),
            "release_lag_flag": bool(release_lag_flag),
            "ledger_vs_budget_cash_diff": _r(ledger_vs_budget_cash_diff),
            "ledger_release_reconciles": bool(
                abs(ledger_vs_budget_cash_diff) <= tolerance
            ),
            "commitment_overrun_row_count": overrun_rows,
            "commitment_overrun_amount_pkr_million": _r(overrun_amount),
            "commitment_overrun_flag": bool(commitment_overrun_flag),
            "cumulative_commitment_overrun_flag": bool(cumulative_overrun),
            "max_ledger_uncommitted_diff": _r(row["max_ledger_uncommitted_diff"]),
            "po_count": int(row["po_count"]),
            "paid_po_count": int(row["paid_po_count"]),
            "partial_po_count": int(row["partial_po_count"]),
            "unpaid_po_count": int(row["unpaid_po_count"]),
            "payable_po_count": int(row["payable_po_count"]),
            "po_value_pkr_million": _r(po_value),
            "paid_pkr_million": _r(paid),
            "payable_exposure_pkr_million": _r(payable),
            "payable_exposure_pct_of_po_value": (
                None if payable_pct is None else _r(payable_pct)
            ),
            "payable_exposure_flag": bool(payable_flag),
            "max_po_value_check_diff": _r(row["max_po_value_check_diff"]),
            "flags": flags,
        }

    # --- Totals ------------------------------------------------------------
    total_approved = float(br["approved_budget_pkr_million"].sum())
    total_revised = float(br["revised_budget_pkr_million"].sum())
    total_cash = float(br["cash_releases_pkr_million"].sum())
    total_monthly_release = float(ml["monthly_release_pkr_million"].sum())
    total_committed = float(ml["committed_pkr_million"].sum())
    total_actual = float(ml["actual_expenditure_pkr_million"].sum())
    total_uncommitted = float(ml["uncommitted_release_pkr_million"].sum())
    total_overrun_rows = int(ml["_is_overrun"].sum())
    total_overrun_amount = float(ml["_overrun_amount"].sum())
    total_po_value = float(po["po_value_pkr_million"].sum())
    total_paid = float(po["paid_pkr_million"].sum())
    total_payable = float(po["payable_balance_pkr_million"].sum())
    total_ratio = total_cash / total_revised if total_revised > 0 else None

    totals: dict[str, Any] = {
        "facility_count": int(br["facility_id"].nunique()),
        "budget_release_row_count": int(len(br)),
        "approved_budget_pkr_million": _r(total_approved),
        "revised_budget_pkr_million": _r(total_revised),
        "cash_releases_pkr_million": _r(total_cash),
        "monthly_release_pkr_million": _r(total_monthly_release),
        "committed_pkr_million": _r(total_committed),
        "actual_expenditure_pkr_million": _r(total_actual),
        "uncommitted_release_pkr_million": _r(total_uncommitted),
        "ledger_row_count": int(len(ml)),
        "release_lag_pkr_million": _r(total_revised - total_cash),
        "cash_release_to_revised_ratio": (
            None if total_ratio is None else _r(total_ratio)
        ),
        "release_lag_pct": (
            None if total_ratio is None else _r((1.0 - total_ratio) * 100.0)
        ),
        "release_lag_flag": bool(
            total_ratio is not None and total_ratio < (1.0 - EPS)
        ),
        "commitment_overrun_row_count": total_overrun_rows,
        "commitment_overrun_amount_pkr_million": _r(total_overrun_amount),
        "commitment_overrun_flag": bool(
            total_overrun_rows > 0
            or total_committed > total_monthly_release + EPS
        ),
        "cumulative_commitment_overrun_flag": bool(
            total_committed > total_monthly_release + EPS
        ),
        "po_count": int(len(po)),
        "paid_po_count": int(po["_is_paid_status"].sum()),
        "partial_po_count": int(po["_is_partial_status"].sum()),
        "unpaid_po_count": int(po["_is_unpaid_status"].sum()),
        "payable_po_count": int(po["_has_payable"].sum()),
        "po_value_pkr_million": _r(total_po_value),
        "paid_pkr_million": _r(total_paid),
        "payable_exposure_pkr_million": _r(total_payable),
        "payable_exposure_flag": bool(total_payable > EPS),
    }

    # --- Flags -------------------------------------------------------------
    overrun_details: list[dict[str, Any]] = []
    for _, r in ml.loc[ml["_is_overrun"]].iterrows():
        overrun_details.append(
            {
                "account_code": str(r["account_code"]),
                "facility_id": str(r["facility_id"]),
                "year_month": str(r["year_month"]),
                "monthly_release_pkr_million": _r(r["monthly_release_pkr_million"]),
                "committed_pkr_million": _r(r["committed_pkr_million"]),
                "overrun_amount_pkr_million": _r(r["_overrun_amount"]),
            }
        )
    flags = {
        "release_lag_accounts": [
            a for a, d in by_account.items() if d["release_lag_flag"]
        ],
        "commitment_overrun_accounts": [
            a for a, d in by_account.items() if d["commitment_overrun_flag"]
        ],
        "payable_exposure_accounts": [
            a for a, d in by_account.items() if d["payable_exposure_flag"]
        ],
        "commitment_overrun_row_count": total_overrun_rows,
        "commitment_overrun_amount_pkr_million": _r(total_overrun_amount),
        "commitment_overrun_rows": overrun_details,
    }

    # --- Reconciliation checks (zero double-counting + arithmetic) --------
    checks: list[dict[str, Any]] = []

    def add_check(
        name: str,
        description: str,
        expected: float,
        actual: float,
        check_tolerance: float = tolerance,
        *,
        unit: str = "Rs. M",
    ) -> None:
        diff = float(actual) - float(expected)
        abs_diff = abs(diff)
        passed = abs_diff <= check_tolerance + EPS
        checks.append(
            {
                "name": name,
                "description": description,
                "expected": _r(expected),
                "actual": _r(actual),
                "difference": _r(diff),
                "abs_difference": _r(abs_diff),
                "tolerance": _r(check_tolerance),
                "unit": unit,
                "status": "PASS" if passed else "FAIL",
            }
        )

    add_check(
        "budget_releases_unique_keys",
        "Duplicate (facility_id, account_code) rows in budget_releases (must be 0)",
        float(0.0),
        float(br_dup_keys),
        EPS,
        unit="rows",
    )
    add_check(
        "monthly_ledger_unique_keys",
        "Duplicate (facility_id, account_code, year_month) rows in monthly_budget_ledger (must be 0)",
        float(0.0),
        float(ml_dup_keys),
        EPS,
        unit="rows",
    )
    add_check(
        "purchase_orders_unique_keys",
        "Duplicate po_id rows in purchase_orders_invoices (must be 0)",
        float(0.0),
        float(po_dup_keys),
        EPS,
        unit="rows",
    )
    add_check(
        "ledger_monthly_release_vs_budget_cash_releases",
        "Total monthly ledger releases reconcile to budget_releases cash releases",
        total_cash,
        total_monthly_release,
    )
    add_check(
        "ledger_uncommitted_vs_release_minus_committed",
        "Ledger uncommitted_release equals monthly_release - committed",
        total_monthly_release - total_committed,
        total_uncommitted,
    )
    add_check(
        "po_value_vs_paid_plus_payable",
        "PO value equals paid + payable_balance",
        total_po_value,
        total_paid + total_payable,
    )

    # Per-account arithmetic reconciliation (within tolerance)
    for account, d in by_account.items():
        add_check(
            f"account_{account}_ledger_vs_cash_releases",
            f"{account}: ledger monthly releases vs budget cash releases",
            d["cash_releases_pkr_million"],
            d["monthly_release_pkr_million"],
        )
        add_check(
            f"account_{account}_po_value_vs_paid_plus_payable",
            f"{account}: PO value vs paid + payable balance",
            d["po_value_pkr_million"],
            d["paid_pkr_million"] + d["payable_exposure_pkr_million"],
        )

    # Sum-of-accounts equals direct table totals (guards against double-counting)
    add_check(
        "sum_accounts_equals_total_approved_budget",
        "Sum of per-account approved budgets equals direct budget_releases sum",
        total_approved,
        sum(d["approved_budget_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_revised_budget",
        "Sum of per-account revised budgets equals direct budget_releases sum",
        total_revised,
        sum(d["revised_budget_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_cash_releases",
        "Sum of per-account cash releases equals direct budget_releases sum",
        total_cash,
        sum(d["cash_releases_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_monthly_release",
        "Sum of per-account monthly releases equals direct ledger sum",
        total_monthly_release,
        sum(d["monthly_release_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_committed",
        "Sum of per-account commitments equals direct ledger sum",
        total_committed,
        sum(d["committed_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_actual_expenditure",
        "Sum of per-account actual expenditure equals direct ledger sum",
        total_actual,
        sum(d["actual_expenditure_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_po_value",
        "Sum of per-account PO values equals direct PO sum",
        total_po_value,
        sum(d["po_value_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_paid",
        "Sum of per-account paid amounts equals direct PO sum",
        total_paid,
        sum(d["paid_pkr_million"] for d in by_account.values()),
    )
    add_check(
        "sum_accounts_equals_total_payable",
        "Sum of per-account payable balances equals direct PO sum",
        total_payable,
        sum(d["payable_exposure_pkr_million"] for d in by_account.values()),
    )

    reconciliation = {
        "tolerance_pkr_million": _r(tolerance),
        "checks": checks,
        "all_passed": all(c["status"] == "PASS" for c in checks),
        "failed_checks": [c["name"] for c in checks if c["status"] != "PASS"],
    }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "clean_dir": str(clean_dir),
        "units": "PKR millions (Rs. Million)",
        "budget_years": sorted(
            set(br["budget_year"].astype(str)) | set(ml["budget_year"].astype(str))
        ),
        "tolerance_pkr_million": _r(tolerance),
        "row_counts": {
            "budget_releases": int(len(br)),
            "monthly_budget_ledger": int(len(ml)),
            "purchase_orders_invoices": int(len(po)),
        },
        "duplicate_key_rows": {
            "budget_releases": br_dup_keys,
            "monthly_budget_ledger": ml_dup_keys,
            "purchase_orders_invoices": po_dup_keys,
        },
        "totals": totals,
        "by_account": by_account,
        "flags": flags,
        "reconciliation": reconciliation,
    }


def render_markdown(audit: dict[str, Any]) -> str:
    t = audit["totals"]
    lines: list[str] = []
    lines.append("# MEDIFUND AI — Budget, Ledger & Payables Reconciliation")
    lines.append("")
    lines.append(f"Generated: {audit['generated_at']}  ")
    lines.append("Scope: FY 2026-27, account codes A03927 / A03305 / A03942  ")
    lines.append(f"Units: {audit['units']}  ")
    lines.append(f"Reconciliation tolerance: ±{audit['tolerance_pkr_million']:.2f} Rs. M")
    lines.append("")

    lines.append("## Headline Totals")
    lines.append("")
    lines.append("| Metric | Value (Rs. M) |")
    lines.append("| :--- | ---: |")
    lines.append(f"| Approved Budget | {t['approved_budget_pkr_million']:.4f} |")
    lines.append(f"| Revised Budget | {t['revised_budget_pkr_million']:.4f} |")
    lines.append(f"| Cash Releases | {t['cash_releases_pkr_million']:.4f} |")
    lines.append(f"| Monthly Ledger Releases | {t['monthly_release_pkr_million']:.4f} |")
    lines.append(f"| Committed | {t['committed_pkr_million']:.4f} |")
    lines.append(f"| Actual Expenditure | {t['actual_expenditure_pkr_million']:.4f} |")
    lines.append(f"| Uncommitted Release | {t['uncommitted_release_pkr_million']:.4f} |")
    ratio_text = (
        "—"
        if t["cash_release_to_revised_ratio"] is None
        else f"{t['cash_release_to_revised_ratio']:.4f}"
    )
    lines.append(f"| Cash Release / Revised Budget Ratio | {ratio_text} |")
    lines.append(f"| Release Lag | {t['release_lag_pkr_million']:.4f} |")
    lines.append(f"| PO Value | {t['po_value_pkr_million']:.4f} |")
    lines.append(f"| Paid (PO) | {t['paid_pkr_million']:.4f} |")
    lines.append(f"| Payable Exposure | {t['payable_exposure_pkr_million']:.4f} |")
    lines.append("")

    lines.append("## Release Lag Analysis by Account Code")
    lines.append("")
    lines.append(
        "| Account | Revised Budget | Cash Releases | Cash/Revised Ratio | "
        "Lag (Rs. M) | Lag % | Flag |"
    )
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | :---: |")
    for account, d in audit["by_account"].items():
        ratio = d["cash_release_to_revised_ratio"]
        ratio_text = "—" if ratio is None else f"{ratio:.4f}"
        lag_pct = d["release_lag_pct"]
        lag_pct_text = "—" if lag_pct is None else f"{lag_pct:.2f}%"
        lines.append(
            f"| {account} | {d['revised_budget_pkr_million']:.4f} | "
            f"{d['cash_releases_pkr_million']:.4f} | {ratio_text} | "
            f"{d['release_lag_pkr_million']:.4f} | {lag_pct_text} | "
            f"{'RELEASE_LAG' if d['release_lag_flag'] else 'OK'} |"
        )
    lines.append("")

    lines.append("## Monthly Ledger Reconciliation by Account Code")
    lines.append("")
    lines.append(
        "| Account | Monthly Releases | Committed | Actual Expenditure | "
        "Uncommitted | Overrun Rows | Overrun Amount | Flag |"
    )
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |")
    for account, d in audit["by_account"].items():
        lines.append(
            f"| {account} | {d['monthly_release_pkr_million']:.4f} | "
            f"{d['committed_pkr_million']:.4f} | "
            f"{d['actual_expenditure_pkr_million']:.4f} | "
            f"{d['uncommitted_release_pkr_million']:.4f} | "
            f"{d['commitment_overrun_row_count']} | "
            f"{d['commitment_overrun_amount_pkr_million']:.4f} | "
            f"{'COMMITMENT_OVERRUN' if d['commitment_overrun_flag'] else 'OK'} |"
        )
    lines.append("")

    lines.append("## Payables Exposure by Account Code")
    lines.append("")
    lines.append(
        "| Account | POs | Paid / Partial / Unpaid | PO Value | Paid | "
        "Payable Exposure | Payable % of PO Value | Flag |"
    )
    lines.append("| :--- | ---: | :---: | ---: | ---: | ---: | ---: | :---: |")
    for account, d in audit["by_account"].items():
        payable_pct = d["payable_exposure_pct_of_po_value"]
        payable_pct_text = "—" if payable_pct is None else f"{payable_pct:.2f}%"
        lines.append(
            f"| {account} | {d['po_count']} | "
            f"{d['paid_po_count']} / {d['partial_po_count']} / {d['unpaid_po_count']} | "
            f"{d['po_value_pkr_million']:.4f} | {d['paid_pkr_million']:.4f} | "
            f"{d['payable_exposure_pkr_million']:.4f} | {payable_pct_text} | "
            f"{'PAYABLE_EXPOSURE' if d['payable_exposure_flag'] else 'OK'} |"
        )
    lines.append("")

    flags = audit["flags"]
    lines.append("## Flags")
    lines.append("")
    lines.append(
        "- Release lag accounts: "
        + (", ".join(flags["release_lag_accounts"]) or "none")
    )
    lines.append(
        "- Commitment overrun accounts: "
        + (", ".join(flags["commitment_overrun_accounts"]) or "none")
    )
    lines.append(
        f"- Monthly ledger commitment overrun rows: "
        f"{flags['commitment_overrun_row_count']} "
        f"(total overrun Rs. {flags['commitment_overrun_amount_pkr_million']:.4f} M)"
    )
    lines.append(
        "- Payable exposure accounts: "
        + (", ".join(flags["payable_exposure_accounts"]) or "none")
    )
    lines.append("")

    lines.append("## Reconciliation Checks")
    lines.append("")
    lines.append("| Check | Expected | Actual | Abs Diff | Tolerance | Status |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | :---: |")
    for c in audit["reconciliation"]["checks"]:
        lines.append(
            f"| {c['name']} | {c['expected']:.4f} | {c['actual']:.4f} | "
            f"{c['abs_difference']:.4f} | {c['tolerance']:.2f} | {c['status']} |"
        )
    lines.append("")
    lines.append(
        f"**Overall reconciliation: "
        f"{'PASS' if audit['reconciliation']['all_passed'] else 'FAIL'}**"
    )
    lines.append("")
    return "\n".join(lines)


def print_summary(audit: dict[str, Any]) -> None:
    print("=" * 110)
    print("MEDIFUND AI — Milestone 3 Budget, Ledger & Payables Reconciliation")
    print("=" * 110)
    print(
        "| Account | Revised | Cash | Ratio | Ledger Release | Committed | "
        "Actual | Payable | Flags |"
    )
    print("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |")
    for account, d in audit["by_account"].items():
        ratio = d["cash_release_to_revised_ratio"]
        ratio_text = "—" if ratio is None else f"{ratio:.4f}"
        print(
            f"| {account} | {d['revised_budget_pkr_million']:.4f} | "
            f"{d['cash_releases_pkr_million']:.4f} | {ratio_text} | "
            f"{d['monthly_release_pkr_million']:.4f} | "
            f"{d['committed_pkr_million']:.4f} | "
            f"{d['actual_expenditure_pkr_million']:.4f} | "
            f"{d['payable_exposure_pkr_million']:.4f} | "
            f"{', '.join(d['flags']) or 'OK'} |"
        )
    t = audit["totals"]
    total_ratio = t["cash_release_to_revised_ratio"]
    total_ratio_text = "—" if total_ratio is None else f"{total_ratio:.4f}"
    print(
        f"| TOTAL | {t['revised_budget_pkr_million']:.4f} | "
        f"{t['cash_releases_pkr_million']:.4f} | {total_ratio_text} | "
        f"{t['monthly_release_pkr_million']:.4f} | "
        f"{t['committed_pkr_million']:.4f} | "
        f"{t['actual_expenditure_pkr_million']:.4f} | "
        f"{t['payable_exposure_pkr_million']:.4f} | — |"
    )
    print()
    rec = audit["reconciliation"]
    print(
        f"Reconciliation: {'PASS' if rec['all_passed'] else 'FAIL'} "
        f"({sum(c['status'] == 'PASS' for c in rec['checks'])}/"
        f"{len(rec['checks'])} checks passed, tolerance ±{rec['tolerance_pkr_million']:.2f} Rs. M)"
    )
    if rec["failed_checks"]:
        print("FAILED CHECKS: " + ", ".join(rec["failed_checks"]))


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--clean-dir",
        type=Path,
        default=DEFAULT_CLEAN_DIR,
        help="Directory with canonical clean CSVs",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Directory for budget_audit.json and budget_audit.md",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=TOLERANCE,
        help="Arithmetic reconciliation tolerance in PKR millions (default 0.01)",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    br, ml, po = load_tables(args.clean_dir)
    audit = build_audit(br, ml, po, args.clean_dir, tolerance=args.tolerance)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "budget_audit.json"
    md_path = out_dir / "budget_audit.md"
    json_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(audit), encoding="utf-8")

    print_summary(audit)
    print(f"JSON: {json_path}")
    print(f"Markdown: {md_path}")
    return 0 if audit["reconciliation"]["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
