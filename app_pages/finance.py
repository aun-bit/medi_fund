"""Finance & payables page."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

import dashboard_utils as du

st.title("Finance & payables", icon=":material/account_balance:", anchor=False)
st.markdown(
    "FY 2026-27 budget releases, monthly ledger reconciliation, and "
    "purchase-order payables, all read from `reports/budget_audit.json`."
)

budget = du.load_budget()
accounts = list(budget["by_account"].keys())

scope = st.segmented_control(
    "Account scope",
    options=["All accounts", *accounts],
    default="All accounts",
    required=True,
    key="finance_account",
)
if scope is None:
    scope = "All accounts"
is_all = scope == "All accounts"

if is_all:
    m = budget["totals"]
    scope_label = "All accounts"
else:
    m = budget["by_account"][scope]
    scope_label = f"Account {scope}"

st.caption(f"Showing {scope_label}.")

# ---------------------------------------------------------------------------
# KPI grid
# ---------------------------------------------------------------------------

with st.grid(4, gap="medium"):
    st.metric(
        "Approved budget",
        du.fmt_pkr_m(m["approved_budget_pkr_million"]),
        border=True,
        height="stretch",
        help=f"{m['facility_count']} facilities.",
    )
    st.metric(
        "Revised budget",
        du.fmt_pkr_m(m["revised_budget_pkr_million"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Cash releases",
        du.fmt_pkr_m(m["cash_releases_pkr_million"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Cash release / revised budget",
        du.fmt_ratio_pct(m["cash_release_to_revised_ratio"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Monthly ledger releases",
        du.fmt_pkr_m(m["monthly_release_pkr_million"], decimals=4),
        border=True,
        height="stretch",
        help=f"{m['ledger_row_count']} monthly ledger rows.",
    )
    st.metric(
        "Release lag",
        du.fmt_pkr_m(m["release_lag_pkr_million"]),
        border=True,
        height="stretch",
        help=f"{du.fmt_pct(m['release_lag_pct'])} of the revised budget.",
    )
    st.metric(
        "Committed",
        du.fmt_pkr_m(m["committed_pkr_million"], decimals=4),
        border=True,
        height="stretch",
    )
    st.metric(
        "Actual expenditure",
        du.fmt_pkr_m(m["actual_expenditure_pkr_million"], decimals=4),
        border=True,
        height="stretch",
    )
    st.metric(
        "Uncommitted release",
        du.fmt_pkr_m(m["uncommitted_release_pkr_million"], decimals=4),
        border=True,
        height="stretch",
        help="Monthly ledger release minus committed amount.",
    )
    st.metric(
        "PO value",
        du.fmt_pkr_m(m["po_value_pkr_million"]),
        border=True,
        height="stretch",
        help=f"{m['po_count']} purchase orders.",
    )
    st.metric(
        "Paid",
        du.fmt_pkr_m(m["paid_pkr_million"]),
        border=True,
        height="stretch",
        help=f"{m['paid_po_count']} fully paid POs.",
    )
    st.metric(
        "Payable exposure",
        du.fmt_pkr_m(m["payable_exposure_pkr_million"]),
        border=True,
        height="stretch",
        help=f"{m['payable_po_count']} POs with an unpaid balance.",
    )

# ---------------------------------------------------------------------------
# Account comparison & PO status charts
# ---------------------------------------------------------------------------

account_chart = pd.DataFrame(
    [
        {
            "Account": code,
            "Approved": acct["approved_budget_pkr_million"],
            "Revised": acct["revised_budget_pkr_million"],
            "Cash releases": acct["cash_releases_pkr_million"],
            "Committed": acct["committed_pkr_million"],
            "Actual expenditure": acct["actual_expenditure_pkr_million"],
        }
        for code, acct in budget["by_account"].items()
    ]
)

po_status = pd.DataFrame(
    {
        "Status": ["Paid", "Partial", "Unpaid"],
        "POs": [
            m["paid_po_count"],
            m["partial_po_count"],
            m["unpaid_po_count"],
        ],
    }
)

col_chart, col_donut = st.columns([3, 2])
with col_chart:
    with st.container(border=True):
        if is_all:
            st.subheader("Budget & spending by account (Rs. M)")
            st.caption("Approved and revised budgets with cash, commitment, and actual-spend execution.")
            chart_option = du.multi_bar_option(
                account_chart,
                "Account",
                ["Approved", "Revised", "Cash releases", "Committed", "Actual expenditure"],
                value_format="%,.2f",
            )
            biggest = max(
                budget["by_account"].items(),
                key=lambda kv: kv[1]["approved_budget_pkr_million"],
            )
            chart_alt = (
                "Budget and spending by account; "
                f"{biggest[0]} holds the largest approved budget at "
                f"Rs. {biggest[1]['approved_budget_pkr_million']:,.2f}M, "
                f"with cash releases of Rs. {biggest[1]['cash_releases_pkr_million']:,.2f}M."
            )
        else:
            st.subheader(f"{scope} budget execution (Rs. M)")
            st.caption("Approved and revised budget vs. cash releases, commitments, and actual spend.")
            stages = pd.DataFrame(
                {
                    "Stage": [
                        "Approved budget",
                        "Revised budget",
                        "Cash releases",
                        "Committed",
                        "Actual expenditure",
                    ],
                    "Rs. M": [
                        m["approved_budget_pkr_million"],
                        m["revised_budget_pkr_million"],
                        m["cash_releases_pkr_million"],
                        m["committed_pkr_million"],
                        m["actual_expenditure_pkr_million"],
                    ],
                }
            )
            chart_option = du.bar_option(
                stages,
                "Stage",
                "Rs. M",
                horizontal=True,
                value_format="%,.2f",
                show_labels=True,
            )
            chart_alt = (
                f"Account {scope} approved budget Rs. {m['approved_budget_pkr_million']:,.2f}M, "
                f"cash releases Rs. {m['cash_releases_pkr_million']:,.2f}M, committed "
                f"Rs. {m['committed_pkr_million']:,.4f}M, and actual expenditure "
                f"Rs. {m['actual_expenditure_pkr_million']:,.4f}M."
            )
        st.echarts_chart(chart_option, height=340, alt=chart_alt)

with col_donut:
    with st.container(border=True):
        st.subheader("PO payment status")
        st.caption(f"{m['po_count']} purchase orders · {m['payable_po_count']} carry a payable balance.")
        st.echarts_chart(
            du.donut_option(po_status, "Status", "POs"),
            height=340,
            alt=(
                f"Purchase order payment status for {scope_label.lower()}: "
                f"{m['paid_po_count']} paid, {m['partial_po_count']} partially paid, "
                f"and {m['unpaid_po_count']} unpaid."
            ),
        )

# ---------------------------------------------------------------------------
# Account comparison table
# ---------------------------------------------------------------------------

st.subheader("Account comparison")
account_table = pd.DataFrame(
    [
        {
            "Account": code,
            "Facilities": acct["facility_count"],
            "Approved (Rs. M)": acct["approved_budget_pkr_million"],
            "Revised (Rs. M)": acct["revised_budget_pkr_million"],
            "Cash releases (Rs. M)": acct["cash_releases_pkr_million"],
            "Committed (Rs. M)": acct["committed_pkr_million"],
            "Actual expenditure (Rs. M)": acct["actual_expenditure_pkr_million"],
            "PO value (Rs. M)": acct["po_value_pkr_million"],
            "Payable exposure (Rs. M)": acct["payable_exposure_pkr_million"],
            "Flags": ", ".join(acct["flags"]),
        }
        for code, acct in budget["by_account"].items()
    ]
)
st.dataframe(
    account_table,
    hide_index=True,
    alt="Account-level budget, spending, purchase-order value, payable exposure, and flags for the three account codes.",
    column_config={
        "Facilities": st.column_config.NumberColumn(format="%,d"),
        "Approved (Rs. M)": st.column_config.NumberColumn(format="%.2f"),
        "Revised (Rs. M)": st.column_config.NumberColumn(format="%.2f"),
        "Cash releases (Rs. M)": st.column_config.NumberColumn(format="%.2f"),
        "Committed (Rs. M)": st.column_config.NumberColumn(format="%.4f"),
        "Actual expenditure (Rs. M)": st.column_config.NumberColumn(format="%.4f"),
        "PO value (Rs. M)": st.column_config.NumberColumn(format="%.2f"),
        "Payable exposure (Rs. M)": st.column_config.NumberColumn(format="%.2f"),
    },
)

# ---------------------------------------------------------------------------
# Commitment overruns
# ---------------------------------------------------------------------------

overruns = pd.DataFrame(budget["flags"]["commitment_overrun_rows"])
if not overruns.empty:
    if not is_all:
        overruns = overruns[overruns["account_code"] == scope].reset_index(drop=True)
    overrun_total = float(overruns["overrun_amount_pkr_million"].sum())
    st.subheader("Commitment overruns")
    st.caption(
        f"{len(overruns)} monthly ledger rows where commitments exceed the monthly release, "
        f"totaling {du.fmt_pkr_m(overrun_total, decimals=4)} under {scope_label.lower()}."
    )
    st.dataframe(
        overruns,
        hide_index=True,
        height=320,
        alt="Monthly ledger rows where committed amount exceeds the monthly release for the selected account scope.",
        column_config={
            "account_code": st.column_config.TextColumn("Account"),
            "facility_id": st.column_config.TextColumn("Facility"),
            "year_month": st.column_config.TextColumn("Month"),
            "monthly_release_pkr_million": st.column_config.NumberColumn(
                "Monthly release (Rs. M)", format="%.4f"
            ),
            "committed_pkr_million": st.column_config.NumberColumn(
                "Committed (Rs. M)", format="%.4f"
            ),
            "overrun_amount_pkr_million": st.column_config.NumberColumn(
                "Overrun (Rs. M)", format="%.4f"
            ),
        },
    )

# ---------------------------------------------------------------------------
# Budget reconciliation checks
# ---------------------------------------------------------------------------

budget_checks = budget["reconciliation"]["checks"]
budget_passed = sum(1 for c in budget_checks if c["status"] == "PASS")
checks_df = pd.DataFrame(
    [
        {
            "Check": c["name"],
            "Description": c["description"],
            "Expected": c["expected"],
            "Actual": c["actual"],
            "Difference": c["difference"],
            "Tolerance": c["tolerance"],
            "Unit": c["unit"],
            "Status": c["status"],
        }
        for c in budget_checks
    ]
)

with st.expander(
    f"Budget reconciliation checks — {budget_passed}/{len(budget_checks)} PASS",
    expanded=False,
):
    st.caption(
        f"Tolerance ±{budget['tolerance_pkr_million']} Rs. M. "
        "All checks must pass before the executive summary is generated."
    )
    st.dataframe(
        checks_df,
        hide_index=True,
        height=420,
        alt="Budget reconciliation checks comparing expected and actual totals, ledger releases, purchase-order values, and account-level sums.",
        column_config={
            "Expected": st.column_config.NumberColumn(format="%.6f"),
            "Actual": st.column_config.NumberColumn(format="%.6f"),
            "Difference": st.column_config.NumberColumn(format="%.6f"),
            "Tolerance": st.column_config.NumberColumn(format="%.6f"),
        },
    )
