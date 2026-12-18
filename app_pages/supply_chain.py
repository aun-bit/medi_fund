"""Supply-chain & inventory page."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

import dashboard_utils as du

st.title("Supply chain", icon=":material/inventory_2:", anchor=False)
st.markdown(
    "SKU stock levels, reorder-point alerts, and movement status, all read from "
    "`reports/ops_analytics.json`."
)

ops = du.load_ops()
supply = ops["supply_chain"]
status_counts = supply["status_movement_counts"]

with st.grid(4, gap="medium"):
    st.metric(
        "SKUs monitored",
        du.fmt_int(supply["sku_count"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Reorder-point alerts",
        du.fmt_int(supply["reorder_alert_count"]),
        border=True,
        height="stretch",
        help="SKUs with stock on hand at or below their reorder point.",
    )
    st.metric(
        "Stock movement rows",
        du.fmt_int(supply["total_stock_movement_count"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Total qty ordered",
        du.fmt_int(supply["total_qty_ordered"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Movement value",
        du.fmt_pkr(supply["total_stock_movement_value_pkr"]),
        border=True,
        height="stretch",
        help="Total value of stock movements in PKR.",
    )
    st.metric(
        "Delivered movements",
        du.fmt_int(status_counts.get("Delivered", 0)),
        border=True,
        height="stretch",
    )
    st.metric(
        "In-transit movements",
        du.fmt_int(status_counts.get("In Transit", 0)),
        border=True,
        height="stretch",
    )
    st.metric(
        "Pending-release movements",
        du.fmt_int(status_counts.get("Pending Release", 0)),
        border=True,
        height="stretch",
    )

# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

status_df = pd.DataFrame(
    {
        "Status": list(status_counts.keys()),
        "Movements": list(status_counts.values()),
    }
)

top_skus = pd.DataFrame(supply["top_at_risk_skus"])
top_shortfall = (
    top_skus[["sku", "reorder_shortfall_pct"]]
    .rename(columns={"sku": "SKU", "reorder_shortfall_pct": "Reorder shortfall (%)"})
    .sort_values("Reorder shortfall (%)", ascending=False, ignore_index=True)
)
worst = top_shortfall.iloc[0]

col_left, col_right = st.columns([2, 3])
with col_left:
    with st.container(border=True):
        st.subheader("Movements by status")
        st.caption(
            f"{du.fmt_int(supply['total_stock_movement_count'])} stock movement rows; "
            f"{du.fmt_int(supply['total_qty_ordered'])} units ordered."
        )
        st.echarts_chart(
            du.donut_option(status_df, "Status", "Movements"),
            height=340,
            alt=(
                f"{status_counts.get('Delivered', 0):,} delivered, "
                f"{status_counts.get('In Transit', 0):,} in transit, and "
                f"{status_counts.get('Pending Release', 0):,} pending release "
                "stock movements."
            ),
        )
with col_right:
    with st.container(border=True):
        st.subheader("Top at-risk SKUs")
        st.caption("Largest shortfall below the reorder point, as a percentage of the reorder point.")
        st.echarts_chart(
            du.bar_option(
                top_shortfall,
                "SKU",
                "Reorder shortfall (%)",
                horizontal=True,
                value_format="%.2f%%",
                series_name="Reorder shortfall (%)",
                show_labels=True,
            ),
            height=du.horizontal_bar_height(len(top_shortfall)),
            alt=(
                f"Top at-risk SKUs by reorder shortfall; {worst['SKU']} is "
                f"{worst['Reorder shortfall (%)']:.2f}% below its reorder point."
            ),
        )

# ---------------------------------------------------------------------------
# Reorder-point alert table
# ---------------------------------------------------------------------------

alerts = pd.DataFrame(supply["reorder_point_alerts"])
if not alerts.empty:
    alerts = alerts.sort_values("reorder_shortfall_pct", ascending=False, ignore_index=True)
    alerts.insert(0, "Rank", range(1, len(alerts) + 1))
    st.subheader(f"Reorder-point alerts ({len(alerts)} SKUs)")
    st.caption(
        f"Stock on hand is at or below the reorder point for {len(alerts)} of "
        f"{supply['sku_count']} monitored SKUs."
    )
    st.dataframe(
        alerts[
            [
                "Rank",
                "sku",
                "item_name",
                "category",
                "supplier",
                "stock_on_hand",
                "reorder_point",
                "reorder_shortfall_pct",
                "reorder_gap_units",
                "lead_time_days",
                "total_qty_ordered",
                "total_value_pkr",
            ]
        ],
        hide_index=True,
        height=360,
        alt="SKUs at or below their reorder point, ranked by shortfall percentage, with stock, reorder point, lead time, ordered quantity, and movement value.",
        column_config={
            "Rank": st.column_config.NumberColumn(format="%d"),
            "sku": st.column_config.TextColumn("SKU"),
            "item_name": st.column_config.TextColumn("Item"),
            "stock_on_hand": st.column_config.NumberColumn("Stock on hand", format="%,d"),
            "reorder_point": st.column_config.NumberColumn("Reorder point", format="%,d"),
            "reorder_shortfall_pct": st.column_config.NumberColumn(
                "Shortfall (%)", format="%.2f%%"
            ),
            "reorder_gap_units": st.column_config.NumberColumn(
                "Gap (units)", format="%,d"
            ),
            "lead_time_days": st.column_config.NumberColumn(
                "Lead time (days)", format="%d"
            ),
            "total_qty_ordered": st.column_config.NumberColumn(
                "Total qty ordered", format="%,d"
            ),
            "total_value_pkr": st.column_config.NumberColumn(
                "Movement value (PKR)", format="%,d"
            ),
        },
    )

# ---------------------------------------------------------------------------
# Full SKU inventory table with filters
# ---------------------------------------------------------------------------

st.subheader("SKU inventory")
sku_df = pd.DataFrame(supply["sku_summary"])
categories = sorted(sku_df["category"].unique().tolist())

with st.container(horizontal=True, vertical_alignment="bottom"):
    selected_categories = st.pills(
        "Category",
        options=categories,
        selection_mode="multi",
        key="supply_categories",
        help="Leave empty to show all categories.",
    )
    alerts_only = st.toggle(
        "Reorder-point alerts only",
        key="supply_alerts_only",
    )

filtered = sku_df.copy()
if selected_categories:
    filtered = filtered[filtered["category"].isin(selected_categories)]
if alerts_only:
    filtered = filtered[filtered["reorder_alert"]]

st.caption(f"Showing {len(filtered)} of {len(sku_df)} SKUs.")
st.dataframe(
    filtered[
        [
            "sku",
            "item_name",
            "category",
            "supplier",
            "stock_on_hand",
            "reorder_point",
            "reorder_alert",
            "reorder_shortfall_pct",
            "lead_time_days",
            "movement_count",
            "total_qty_ordered",
            "total_value_pkr",
        ]
    ],
    hide_index=True,
    height=420,
    alt="Monitored SKU inventory table filtered by category and reorder-alert status.",
    column_config={
        "sku": st.column_config.TextColumn("SKU"),
        "item_name": st.column_config.TextColumn("Item"),
        "category": st.column_config.TextColumn("Category"),
        "supplier": st.column_config.TextColumn("Supplier"),
        "stock_on_hand": st.column_config.NumberColumn("Stock on hand", format="%,d"),
        "reorder_point": st.column_config.NumberColumn("Reorder point", format="%,d"),
        "reorder_alert": st.column_config.CheckboxColumn("Reorder alert"),
        "reorder_shortfall_pct": st.column_config.NumberColumn(
            "Shortfall (%)", format="%.2f%%"
        ),
        "lead_time_days": st.column_config.NumberColumn(
            "Lead time (days)", format="%d"
        ),
        "movement_count": st.column_config.NumberColumn(
            "Movements", format="%,d"
        ),
        "total_qty_ordered": st.column_config.NumberColumn(
            "Total qty ordered", format="%,d"
        ),
        "total_value_pkr": st.column_config.NumberColumn(
            "Movement value (PKR)", format="%,d"
        ),
    },
)
