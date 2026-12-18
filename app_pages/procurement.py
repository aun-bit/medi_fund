"""Procurement evaluation page."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

import dashboard_utils as du

st.title("Procurement", icon=":material/gavel:", anchor=False)
st.markdown(
    "Vendor bid responsiveness, technical scores, and knockdown screening for "
    "Lot 1 and Lot 2, read from `reports/ops_analytics.json`."
)

ops = du.load_ops()
procurement = ops["procurement"]
lots = procurement["by_lot"]

with st.grid(4, gap="medium"):
    st.metric(
        "Vendors",
        du.fmt_int(procurement["vendor_count"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Total bids",
        du.fmt_int(procurement["total_bids"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Total bid value",
        du.fmt_pkr_m(procurement["total_bid_value_pkr_million"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Responsive bids",
        f"{du.fmt_int(procurement['responsive_count'])} "
        f"({du.fmt_pct(procurement['responsive_rate_pct'])})",
        border=True,
        height="stretch",
        help=f"Responsive bid value Rs. {procurement['responsive_bid_value_pkr_million']:,.2f}M.",
    )
    st.metric(
        "Non-responsive bids",
        f"{du.fmt_int(procurement['non_responsive_count'])} "
        f"({du.fmt_pct(100 - procurement['responsive_rate_pct'])})",
        border=True,
        height="stretch",
        help=f"Non-responsive bid value Rs. {procurement['non_responsive_bid_value_pkr_million']:,.2f}M.",
    )
    st.metric(
        "Avg technical score",
        f"{procurement['avg_technical_score']:.2f}",
        border=True,
        height="stretch",
        help="Average technical score across all 50 bids.",
    )
    st.metric(
        "Knockdown pass",
        du.fmt_int(procurement["knockdown_pass_count"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Knockdown fail",
        du.fmt_int(procurement["knockdown_fail_count"]),
        border=True,
        height="stretch",
    )

# ---------------------------------------------------------------------------
# Lot cards
# ---------------------------------------------------------------------------

st.subheader("Lot summary")
lot_cols = st.columns(len(lots))
for col, lot in zip(lot_cols, lots):
    with col:
        with st.container(border=True):
            st.markdown(f"**{lot['lot']}**")
            st.caption(
                f"{lot['bid_count']} bids · {lot['responsive_count']} responsive · "
                f"{lot['non_responsive_count']} non-responsive"
            )
            with st.container(horizontal=True):
                st.metric(
                    "Total bid value",
                    du.fmt_pkr_m(lot["total_bid_value_pkr_million"]),
                )
                st.metric(
                    "Responsive rate",
                    du.fmt_pct(lot["responsive_rate_pct"]),
                )
                st.metric(
                    "Avg technical score",
                    f"{lot['avg_technical_score']:.2f}",
                )
            st.caption(
                f"Knockdown screening: {lot['knockdown_pass_count']} pass, "
                f"{lot['knockdown_fail_count']} fail. "
                f"Responsive bid value {du.fmt_pkr_m(lot['responsive_bid_value_pkr_million'])}; "
                f"non-responsive bid value {du.fmt_pkr_m(lot['non_responsive_bid_value_pkr_million'])}."
            )

# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

lot_value_df = pd.DataFrame(
    [
        {
            "Lot": lot["lot"],
            "Responsive": lot["responsive_bid_value_pkr_million"],
            "Non-responsive": lot["non_responsive_bid_value_pkr_million"],
        }
        for lot in lots
    ]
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
score_df = pd.DataFrame(
    [
        {
            "Lot": lot["lot"],
            "Responsive": lot["avg_technical_score_responsive"],
            "Non-responsive": lot["avg_technical_score_non_responsive"],
        }
        for lot in lots
    ]
)
knockdown_df = pd.DataFrame(
    {
        "Result": ["Pass", "Fail"],
        "Bids": [
            procurement["knockdown_pass_count"],
            procurement["knockdown_fail_count"],
        ],
    }
)

lot_1, lot_2 = lots[0], lots[1]

col_left, col_right = st.columns([3, 2])
with col_left:
    with st.container(border=True):
        st.subheader("Bid value by lot (Rs. M)")
        st.caption("Responsive vs. non-responsive financial bid value.")
        st.echarts_chart(
            du.multi_bar_option(
                lot_value_df,
                "Lot",
                ["Responsive", "Non-responsive"],
                value_format="%,.2f",
                stacked=True,
            ),
            height=320,
            alt=(
                f"{lot_1['lot']} totals Rs. {lot_1['total_bid_value_pkr_million']:,.2f}M "
                f"with Rs. {lot_1['responsive_bid_value_pkr_million']:,.2f}M responsive; "
                f"{lot_2['lot']} totals Rs. {lot_2['total_bid_value_pkr_million']:,.2f}M "
                f"with Rs. {lot_2['responsive_bid_value_pkr_million']:,.2f}M responsive."
            ),
        )
with col_right:
    with st.container(border=True):
        st.subheader("Bid responsiveness")
        st.caption(f"{procurement['total_bids']} bids; {du.fmt_pct(procurement['responsive_rate_pct'])} responsive.")
        st.echarts_chart(
            du.donut_option(responsiveness_df, "Status", "Bids"),
            height=320,
            alt=(
                f"{procurement['responsive_count']} of {procurement['total_bids']} bids "
                f"({procurement['responsive_rate_pct']:.2f}%) are responsive and "
                f"{procurement['non_responsive_count']} are non-responsive."
            ),
        )

col_left, col_right = st.columns([3, 2])
with col_left:
    with st.container(border=True):
        st.subheader("Average technical score by lot")
        st.caption("Responsive vs. non-responsive bids.")
        st.echarts_chart(
            du.multi_bar_option(
                score_df,
                "Lot",
                ["Responsive", "Non-responsive"],
                value_format="%.2f",
            ),
            height=320,
            alt=(
                f"Average technical score by lot: {lot_1['lot']} responsive "
                f"{lot_1['avg_technical_score_responsive']:.2f} vs non-responsive "
                f"{lot_1['avg_technical_score_non_responsive']:.2f}; {lot_2['lot']} responsive "
                f"{lot_2['avg_technical_score_responsive']:.2f} vs non-responsive "
                f"{lot_2['avg_technical_score_non_responsive']:.2f}."
            ),
        )
with col_right:
    with st.container(border=True):
        st.subheader("Knockdown screening")
        st.caption("Bids passing vs. failing knockdown screening.")
        st.echarts_chart(
            du.donut_option(knockdown_df, "Result", "Bids"),
            height=320,
            alt=(
                f"{procurement['knockdown_pass_count']} bids passed knockdown screening "
                f"and {procurement['knockdown_fail_count']} failed."
            ),
        )

# ---------------------------------------------------------------------------
# Lot detail tables
# ---------------------------------------------------------------------------

st.subheader("Lot detail")
lot_table = pd.DataFrame(lots)
st.dataframe(
    lot_table,
    hide_index=True,
    alt="Lot-level procurement metrics: bids, responsiveness, bid values, technical scores, and knockdown screening results.",
    column_config={
        "lot": st.column_config.TextColumn("Lot"),
        "bid_count": st.column_config.NumberColumn("Bids", format="%d"),
        "responsive_count": st.column_config.NumberColumn("Responsive", format="%d"),
        "non_responsive_count": st.column_config.NumberColumn("Non-responsive", format="%d"),
        "responsive_rate_pct": st.column_config.NumberColumn(
            "Responsive rate (%)", format="%.2f%%"
        ),
        "total_bid_value_pkr_million": st.column_config.NumberColumn(
            "Total bid value (Rs. M)", format="%.2f"
        ),
        "responsive_bid_value_pkr_million": st.column_config.NumberColumn(
            "Responsive bid value (Rs. M)", format="%.2f"
        ),
        "non_responsive_bid_value_pkr_million": st.column_config.NumberColumn(
            "Non-responsive bid value (Rs. M)", format="%.2f"
        ),
        "avg_technical_score": st.column_config.NumberColumn(
            "Avg technical score", format="%.2f"
        ),
        "avg_technical_score_responsive": st.column_config.NumberColumn(
            "Avg score — responsive", format="%.2f"
        ),
        "avg_technical_score_non_responsive": st.column_config.NumberColumn(
            "Avg score — non-responsive", format="%.2f"
        ),
        "knockdown_pass_count": st.column_config.NumberColumn(
            "Knockdown pass", format="%d"
        ),
        "knockdown_fail_count": st.column_config.NumberColumn(
            "Knockdown fail", format="%d"
        ),
    },
)

with st.expander("Lot × responsiveness breakdown", expanded=False):
    status_table = pd.DataFrame(procurement["by_lot_status"])
    st.dataframe(
        status_table,
        hide_index=True,
        alt="Bid counts, bid values, and average technical scores by lot and responsiveness status.",
        column_config={
            "lot": st.column_config.TextColumn("Lot"),
            "status": st.column_config.TextColumn("Status"),
            "bid_count": st.column_config.NumberColumn("Bids", format="%d"),
            "bid_value_pkr_million": st.column_config.NumberColumn(
                "Bid value (Rs. M)", format="%.2f"
            ),
            "avg_technical_score": st.column_config.NumberColumn(
                "Avg technical score", format="%.2f"
            ),
        },
    )
