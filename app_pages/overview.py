"""Executive overview page."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

import dashboard_utils as du

st.title("Executive overview", icon=":material/dashboard:", anchor=False)
st.markdown(
    "Audited FY 2026-27 budget, supply-chain, healthcare-capacity, and procurement "
    "analytics across Pakistan-only healthcare facilities."
)

budget = du.load_budget()
ops = du.load_ops()
verification = du.load_verification()

b = budget["totals"]
supply = ops["supply_chain"]
capacity = ops["capacity"]
procurement = ops["procurement"]
flags = budget["flags"]

budget_passed = sum(
    1 for c in budget["reconciliation"]["checks"] if c["status"] == "PASS"
)
budget_total = len(budget["reconciliation"]["checks"])
ops_passed = sum(
    1 for c in ops["reconciliation"]["checks"] if c["status"] == "PASS"
)
ops_total = len(ops["reconciliation"]["checks"])

st.markdown(
    f":green-badge[Figures {verification['verified_figures']}/"
    f"{verification['total_figures']} verified] "
    f":green-badge[Budget {budget_passed}/{budget_total} PASS] "
    f":green-badge[Ops {ops_passed}/{ops_total} PASS]"
)

# ---------------------------------------------------------------------------
# Finance snapshot
# ---------------------------------------------------------------------------

st.subheader("Finance & payables")
with st.grid(4, gap="medium"):
    st.metric(
        "Approved budget",
        du.fmt_pkr_m(b["approved_budget_pkr_million"]),
        border=True,
        height="stretch",
        help=f"FY {', '.join(str(y) for y in budget['budget_years'])} approved budget across {b['facility_count']} facilities.",
    )
    st.metric(
        "Revised budget",
        du.fmt_pkr_m(b["revised_budget_pkr_million"]),
        border=True,
        height="stretch",
        help="Revised budget after revisions.",
    )
    st.metric(
        "Cash releases",
        du.fmt_pkr_m(b["cash_releases_pkr_million"]),
        border=True,
        height="stretch",
        help="Cash releases recorded in budget_releases.",
    )
    st.metric(
        "Cash release / revised budget",
        du.fmt_ratio_pct(b["cash_release_to_revised_ratio"]),
        border=True,
        height="stretch",
        help="Share of the revised budget released in cash.",
    )
    st.metric(
        "Release lag",
        du.fmt_pkr_m(b["release_lag_pkr_million"]),
        border=True,
        height="stretch",
        help=f"{du.fmt_pct(b['release_lag_pct'])} of the revised budget is not yet released.",
    )
    st.metric(
        "Committed",
        du.fmt_pkr_m(b["committed_pkr_million"]),
        border=True,
        height="stretch",
        help="Commitments recorded in monthly_budget_ledger.",
    )
    st.metric(
        "Actual expenditure",
        du.fmt_pkr_m(b["actual_expenditure_pkr_million"]),
        border=True,
        height="stretch",
        help="Actual expenditure recorded in monthly_budget_ledger.",
    )
    st.metric(
        "Payable exposure",
        du.fmt_pkr_m(b["payable_exposure_pkr_million"]),
        border=True,
        height="stretch",
        help=f"{b['payable_po_count']} purchase orders carry an unpaid balance.",
    )

# ---------------------------------------------------------------------------
# Operations snapshot
# ---------------------------------------------------------------------------

st.subheader("Operations at a glance")
with st.grid(4, gap="medium"):
    st.metric(
        "Reorder-point alert SKUs",
        f"{supply['reorder_alert_count']} / {supply['sku_count']}",
        border=True,
        height="stretch",
        help="SKUs at or below their reorder point.",
    )
    st.metric(
        "Stock movement value",
        du.fmt_pkr(supply["total_stock_movement_value_pkr"]),
        border=True,
        height="stretch",
        help=f"{du.fmt_int(supply['total_stock_movement_count'])} stock movement rows; {du.fmt_int(supply['total_qty_ordered'])} units ordered.",
    )
    st.metric(
        "Hospital visits",
        du.fmt_int(capacity["total_visits"]),
        border=True,
        height="stretch",
        help=f"{capacity['facility_count']} facilities across {capacity['district_count']} districts.",
    )
    st.metric(
        "ICU requirement rate",
        du.fmt_pct(capacity["icu_required_rate_pct"]),
        border=True,
        height="stretch",
        help=f"{capacity['total_icu_required']} of {du.fmt_int(capacity['total_visits'])} visits required ICU.",
    )

# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

budget_stages = pd.DataFrame(
    {
        "Stage": [
            "Approved budget",
            "Revised budget",
            "Cash releases",
            "Committed",
            "Actual expenditure",
            "Payable exposure",
        ],
        "Rs. M": [
            b["approved_budget_pkr_million"],
            b["revised_budget_pkr_million"],
            b["cash_releases_pkr_million"],
            b["committed_pkr_million"],
            b["actual_expenditure_pkr_million"],
            b["payable_exposure_pkr_million"],
        ],
    }
)

status_df = pd.DataFrame(
    {
        "Status": list(supply["status_movement_counts"].keys()),
        "Movements": list(supply["status_movement_counts"].values()),
    }
)

responsiveness_df = pd.DataFrame(
    {
        "Status": ["Responsive", "Non-responsive"],
        "Bids": [
            procurement["responsive_count"],
            procurement["non_responsive_count"],
        ],
    }
)

district_rates = pd.DataFrame(
    [
        {
            "District": item["district"],
            "ICU required rate (%)": item["icu_required_rate_pct"],
            "Readmission rate (%)": item["readmission_rate_pct"],
        }
        for item in capacity["by_district"]
    ]
).sort_values("ICU required rate (%)", ascending=False, ignore_index=True)

top_icu = max(capacity["by_district"], key=lambda d: d["icu_required_rate_pct"])
top_readm = max(capacity["by_district"], key=lambda d: d["readmission_rate_pct"])

col_left, col_right = st.columns(2)
with col_left:
    with st.container(border=True):
        st.subheader("Budget execution (Rs. M)")
        st.caption("Approved and revised budgets vs. cash releases, commitments, actual spend, and payables.")
        st.echarts_chart(
            du.bar_option(
                budget_stages,
                "Stage",
                "Rs. M",
                horizontal=True,
                value_format="%,.2f",
                show_labels=True,
            ),
            height=320,
            alt=(
                f"Approved budget Rs. {b['approved_budget_pkr_million']:,.2f}M and "
                f"revised budget Rs. {b['revised_budget_pkr_million']:,.2f}M against "
                f"cash releases Rs. {b['cash_releases_pkr_million']:,.2f}M, "
                f"committed Rs. {b['committed_pkr_million']:,.2f}M, actual expenditure "
                f"Rs. {b['actual_expenditure_pkr_million']:,.2f}M, and payable exposure "
                f"Rs. {b['payable_exposure_pkr_million']:,.2f}M."
            ),
        )
with col_right:
    with st.container(border=True):
        st.subheader("Supply-chain movements by status")
        st.caption("Stock movement rows across all monitored SKUs.")
        st.echarts_chart(
            du.donut_option(status_df, "Status", "Movements"),
            height=320,
            alt=(
                f"{supply['status_movement_counts'].get('Delivered', 0):,} delivered, "
                f"{supply['status_movement_counts'].get('In Transit', 0):,} in transit, and "
                f"{supply['status_movement_counts'].get('Pending Release', 0):,} pending release "
                "stock movements."
            ),
        )

col_left, col_right = st.columns(2)
with col_left:
    with st.container(border=True):
        st.subheader("Procurement bid responsiveness")
        st.caption(
            f"{procurement['total_bids']} bids from {procurement['vendor_count']} vendors; "
            f"total bid value Rs. {procurement['total_bid_value_pkr_million']:,.2f}M."
        )
        st.echarts_chart(
            du.donut_option(responsiveness_df, "Status", "Bids"),
            height=320,
            alt=(
                f"{procurement['responsive_count']} of {procurement['total_bids']} vendor bids "
                f"({procurement['responsive_rate_pct']:.2f}%) are responsive; "
                f"{procurement['non_responsive_count']} are non-responsive."
            ),
        )
with col_right:
    with st.container(border=True):
        st.subheader("District ICU & readmission rates")
        st.caption("Rates are percentages of visits in each district.")
        st.echarts_chart(
            du.multi_bar_option(
                district_rates,
                "District",
                ["ICU required rate (%)", "Readmission rate (%)"],
                horizontal=True,
                value_format="%.2f%%",
            ),
            height=du.horizontal_bar_height(len(district_rates)),
            alt=(
                f"ICU requirement and 30-day readmission rates by district; "
                f"{top_icu['district']} has the highest ICU requirement rate at "
                f"{top_icu['icu_required_rate_pct']:.2f}% and {top_readm['district']} "
                f"has the highest readmission rate at {top_readm['readmission_rate_pct']:.2f}%."
            ),
        )

# ---------------------------------------------------------------------------
# Flags & assurance
# ---------------------------------------------------------------------------

with st.container(border=True):
    st.subheader("Flags & assurance")
    release_lag = flags["release_lag_accounts"]
    overrun = flags["commitment_overrun_accounts"]
    exposure = flags["payable_exposure_accounts"]
    shared = sorted(set(release_lag) & set(overrun) & set(exposure))
    if shared:
        flag_text = (
            f"{len(shared)} account code(s) ({', '.join(shared)}) carry release-lag, "
            "commitment-overrun, and payable-exposure flags. "
        )
    else:
        flag_text = (
            f"Release-lag accounts: {', '.join(release_lag)}; "
            f"commitment-overrun accounts: {', '.join(overrun)}; "
            f"payable-exposure accounts: {', '.join(exposure)}. "
        )
    st.warning(
        flag_text
        + f"Commitment overruns affect {du.fmt_int(flags['commitment_overrun_row_count'])} "
        f"monthly ledger rows totaling {du.fmt_pkr_m(flags['commitment_overrun_amount_pkr_million'])}.",
        icon=":material/flag:",
        title="Account flags raised",
    )
    fk_ok = ops["data_quality"]["all_fk_match_master"]
    st.markdown(
        f"- **Foreign-key integrity:** {'PASS' if fk_ok else 'FAIL'} — "
        f"0 orphan rows against `data/master/` allow-lists.\n"
        f"- **Budget reconciliation:** {'PASS' if budget['reconciliation']['all_passed'] else 'FAIL'} "
        f"({budget_passed}/{budget_total} checks; tolerance ±{budget['tolerance_pkr_million']} Rs. M).\n"
        f"- **Ops analytics reconciliation:** {'PASS' if ops['reconciliation']['all_passed'] else 'FAIL'} "
        f"({ops_passed}/{ops_total} checks).\n"
        f"- **Figure traceability:** {'PASS' if verification['all_figures_verified'] else 'FAIL'} — "
        f"{verification['verified_figures']}/{verification['total_figures']} registered figures verified, "
        f"including {verification['headline_figures_count']} headline figures."
    )
