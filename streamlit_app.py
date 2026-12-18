"""MEDIFUND AI — read-only analytics dashboard over the audited report artifacts.

Run with:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import streamlit as st

import dashboard_utils as du

st.set_page_config(
    page_title="MEDIFUND AI Analytics",
    page_icon=":material/local_hospital:",
    layout="wide",
)

pages = {
    "Analytics": [
        st.Page(
            "app_pages/overview.py",
            title="Overview",
            icon=":material/dashboard:",
            default=True,
        ),
        st.Page(
            "app_pages/finance.py",
            title="Finance & payables",
            icon=":material/account_balance:",
        ),
        st.Page(
            "app_pages/supply_chain.py",
            title="Supply chain",
            icon=":material/inventory_2:",
        ),
        st.Page(
            "app_pages/capacity.py",
            title="Healthcare capacity",
            icon=":material/local_hospital:",
        ),
        st.Page(
            "app_pages/procurement.py",
            title="Procurement",
            icon=":material/gavel:",
        ),
    ],
    "Governance": [
        st.Page(
            "app_pages/assurance.py",
            title="Assurance & downloads",
            icon=":material/verified:",
            url_path="assurance",
        ),
    ],
}

page = st.navigation(pages)

with st.sidebar:
    st.divider()
    st.caption("Audited FY 2026-27 · Pakistan-only healthcare data")
    st.markdown("**Source reports**")
    st.markdown(
        "- `reports/budget_audit.json`\n"
        "- `reports/ops_analytics.json`\n"
        "- `reports/executive_summary.md`"
    )
    if du.report_available("executive_summary_verification.json"):
        verification = du.load_verification()
        st.caption(
            f"Summary generated: {verification.get('generated_at', 'not available')}"
        )

page.run()
