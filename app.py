"""MEDIFUND AI — Finance, Medicine & Procurement Monitor (Rs. Million).

Single-file Streamlit dashboard. All financial calculations and alerts are
deterministic and rule-based (see ``src.engine`` and ``src.alerts``).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from src.alerts import generate_management_summary
from src.engine import (
    add_purchase_order,
    calculate_budget_summary,
    calculate_stock_risk,
    transition_bill_to_paid,
)
from src.loader import load_data

DATA_DIR = Path(__file__).resolve().parent / "data"
TITLE = "MEDIFUND AI — Finance, Medicine & Procurement Monitor (Rs. Million)"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _reset_state() -> None:
    """Load fresh copies of the seed CSVs into session state."""
    finance_df, orders_df, stock_df = load_data(DATA_DIR)
    st.session_state.finance_df = finance_df
    st.session_state.orders_df = orders_df
    st.session_state.stock_df = stock_df
    st.session_state.last_updated_at = _now()
    st.session_state.initialized = True


st.set_page_config(page_title="MEDIFUND AI", layout="wide")

if not st.session_state.get("initialized", False):
    _reset_state()

summary_df = calculate_budget_summary(
    st.session_state.finance_df, st.session_state.orders_df
)
stock_df = calculate_stock_risk(st.session_state.stock_df)
alerts = generate_management_summary(summary_df, stock_df)

# ---------------------------------------------------------------------------
# Sidebar controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Controls")

    st.subheader("Add New Purchase Order")
    with st.form("add_po_form"):
        po_id = st.text_input("PO ID (unique)", value="PO-104")
        account_code = st.selectbox(
            "Account Code",
            st.session_state.finance_df["account_code"].tolist(),
        )
        item_name = st.text_input("Item Name", value="Emergency Medicine Batch")
        vendor = st.text_input("Vendor", value="Alpha Pharma")
        order_value = st.number_input(
            "Order Value (Rs. Million)",
            min_value=0.0,
            value=10.0,
            step=1.0,
            format="%.2f",
        )
        add_submitted = st.form_submit_button("Submit Open Order")
        if add_submitted:
            try:
                new_order = {
                    "po_id": po_id.strip(),
                    "account_code": account_code,
                    "item_name": item_name.strip(),
                    "vendor": vendor.strip(),
                    "order_value_pkr_m": float(order_value),
                    "invoice_id": "",
                    "bill_status": "Open Order",
                    "paid_amount_pkr_m": 0.0,
                    "order_date": datetime.now().strftime("%Y-%m-%d"),
                }
                st.session_state.orders_df = add_purchase_order(
                    st.session_state.orders_df,
                    new_order,
                    set(st.session_state.finance_df["account_code"].astype(str)),
                )
                st.session_state.last_updated_at = _now()
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    st.subheader("Mark Unpaid Bill as Paid")
    unpaid_ids = st.session_state.orders_df.loc[
        st.session_state.orders_df["bill_status"] == "Unpaid Bill", "po_id"
    ].tolist()
    with st.form("pay_bill_form"):
        if unpaid_ids:
            selected_po = st.selectbox("Unpaid Bill PO ID", unpaid_ids)
            pay_submitted = st.form_submit_button("Mark as Paid")
            if pay_submitted:
                try:
                    st.session_state.orders_df = transition_bill_to_paid(
                        st.session_state.orders_df, selected_po
                    )
                    st.session_state.last_updated_at = _now()
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        else:
            st.info("No Unpaid Bills available to transition.")
            st.form_submit_button("Mark as Paid", disabled=True)

    st.divider()
    if st.button("Reset Demo Data"):
        _reset_state()
        st.rerun()

# ---------------------------------------------------------------------------
# Header & timestamp
# ---------------------------------------------------------------------------
st.title(TITLE)
st.caption(
    f"Last updated at: {st.session_state.last_updated_at} | "
    "All monetary values are in PKR Millions (Rs. Million)."
)

# ---------------------------------------------------------------------------
# Top KPI row
# ---------------------------------------------------------------------------
total_budget = summary_df["revised_budget_pkr_m"].sum()
total_exposure = summary_df["Budget_Exposure"].sum()
total_uncommitted = summary_df["Uncommitted_Budget"].sum()
critical_stock_count = int((stock_df["Stock_Status"] == "Critical Stock Alert").sum())

kpi1, kpi2, kpi3, kpi4 = st.columns(4)
kpi1.metric("Total Revised Budget (Rs. M)", f"{total_budget:,.2f}")
kpi2.metric("Total Exposure (Rs. M)", f"{total_exposure:,.2f}")
kpi3.metric("Uncommitted Budget (Rs. M)", f"{total_uncommitted:,.2f}")
kpi4.metric("Critical Stock Alerts", critical_stock_count)

# ---------------------------------------------------------------------------
# Alert banners
# ---------------------------------------------------------------------------
st.subheader("Alert Banners")
for message in alerts:
    if message.startswith(("Red", "Critical Stock Alert")):
        st.error(message)
    elif message.startswith("Orange"):
        st.warning(message)
    elif message.startswith("Review"):
        st.info(message)
    else:
        st.success(message)

# ---------------------------------------------------------------------------
# Budget summary table & native bar chart
# ---------------------------------------------------------------------------
st.subheader("Budget Summary by Head of Account")
budget_table = summary_df.rename(
    columns={
        "account_code": "Account Code",
        "head_of_account": "Head of Account",
        "revised_budget_pkr_m": "Budget (Rs. M)",
        "Paid": "Paid (Rs. M)",
        "Unpaid_Bills": "Unpaid Bills (Rs. M)",
        "Open_Orders": "Open Orders (Rs. M)",
        "Exposure_Pct": "Exposure %",
        "Status": "Status",
    }
)[
    [
        "Account Code",
        "Head of Account",
        "Budget (Rs. M)",
        "Paid (Rs. M)",
        "Unpaid Bills (Rs. M)",
        "Open Orders (Rs. M)",
        "Exposure %",
        "Status",
    ]
]
styled_budget = budget_table.style.format(
    {
        "Budget (Rs. M)": "{:,.2f}",
        "Paid (Rs. M)": "{:,.2f}",
        "Unpaid Bills (Rs. M)": "{:,.2f}",
        "Open Orders (Rs. M)": "{:,.2f}",
        "Exposure %": "{:.2f}",
    },
    na_rep="—",
)
st.dataframe(styled_budget, width="stretch", hide_index=True)

st.markdown("**Exposure % of Revised Budget by Head of Account**")
chart_df = summary_df[
    ["head_of_account", "Exposure_Pct"]
].rename(
    columns={
        "head_of_account": "Head of Account",
        "Exposure_Pct": "Exposure %",
    }
)
st.bar_chart(chart_df, x="Head of Account", y="Exposure %", width="stretch")

# ---------------------------------------------------------------------------
# Medicine stock-days table
# ---------------------------------------------------------------------------
st.subheader("Medicine Stock-Days Remaining")
stock_table = stock_df[
    [
        "item_id",
        "item_name",
        "account_code",
        "usable_stock_units",
        "avg_daily_consumption",
        "expiry_date",
        "priority_tier",
        "Stock_Days",
        "Stock_Status",
    ]
].rename(
    columns={
        "item_id": "Item ID",
        "item_name": "Item Name",
        "account_code": "Account Code",
        "usable_stock_units": "Usable Stock Units",
        "avg_daily_consumption": "Avg Daily Consumption",
        "expiry_date": "Expiry Date",
        "priority_tier": "Priority Tier",
        "Stock_Days": "Stock Days Remaining",
        "Stock_Status": "Stock Status",
    }
)


def _highlight_stock_row(row: pd.Series) -> list[str]:
    status = row["Stock Status"]
    if status == "Critical Stock Alert":
        return ["background-color: #ffd6d6; color: #7a0000; font-weight: 600"] * len(row)
    if isinstance(status, str) and status.startswith("No Consumption Data"):
        return ["background-color: #eeeeee; color: #555555"] * len(row)
    return [""] * len(row)


styled_stock = stock_table.style.apply(_highlight_stock_row, axis=1).format(
    {"Stock Days Remaining": "{:.2f}"}, na_rep="—"
)
st.dataframe(styled_stock, width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# Management recommendations panel
# ---------------------------------------------------------------------------
st.subheader("Management Recommendations")
st.markdown("\n".join(f"- {message}" for message in alerts))
