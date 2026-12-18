"""Assurance & downloads page."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

import dashboard_utils as du

st.title("Assurance & downloads", icon=":material/verified:", anchor=False)
st.markdown(
    "Figure-traceability checks, reconciliation results, and downloadable "
    "audited reports and the clean hand-off bundle."
)

budget = du.load_budget()
ops = du.load_ops()
verification = du.load_verification()

budget_checks = budget["reconciliation"]["checks"]
ops_checks = ops["reconciliation"]["checks"]
budget_passed = sum(1 for c in budget_checks if c["status"] == "PASS")
ops_passed = sum(1 for c in ops_checks if c["status"] == "PASS")
fk_orphans = sum(
    int(item.get("orphan_rows", 0))
    for item in ops["data_quality"].get("foreign_key_checks", [])
)
checks_map = verification["checks"]

st.markdown(
    f":green-badge[Figures {verification['verified_figures']}/"
    f"{verification['total_figures']} verified] "
    f":green-badge[Headline figures {verification['headline_figures_count']}] "
    f":green-badge[Budget {budget_passed}/{len(budget_checks)} PASS] "
    f":green-badge[Ops {ops_passed}/{len(ops_checks)} PASS]"
)

with st.grid(4, gap="medium"):
    st.metric(
        "Registered figures",
        du.fmt_int(verification["total_figures"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Verified figures",
        f"{du.fmt_int(verification['verified_figures'])} / "
        f"{du.fmt_int(verification['total_figures'])}",
        border=True,
        height="stretch",
        help="Every figure re-resolved from its source JSON path and present in the summary.",
    )
    st.metric(
        "Headline figures",
        du.fmt_int(verification["headline_figures_count"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "All figures traceable",
        "PASS" if checks_map.get("all_figures_traceable") else "FAIL",
        border=True,
        height="stretch",
    )
    st.metric(
        "Budget reconciliation",
        f"{budget_passed}/{len(budget_checks)} PASS",
        border=True,
        height="stretch",
        help=f"Tolerance ±{budget['tolerance_pkr_million']} Rs. M.",
    )
    st.metric(
        "Ops reconciliation",
        f"{ops_passed}/{len(ops_checks)} PASS",
        border=True,
        height="stretch",
    )
    st.metric(
        "Foreign-key orphan rows",
        du.fmt_int(fk_orphans),
        border=True,
        height="stretch",
        help="All foreign keys checked against the master allow-lists in data/master/.",
    )
    st.metric(
        "FK match master",
        "PASS" if ops["data_quality"].get("all_fk_match_master") else "FAIL",
        border=True,
        height="stretch",
    )

# ---------------------------------------------------------------------------
# Verification checks
# ---------------------------------------------------------------------------

st.subheader("Traceability verification")
verification_df = pd.DataFrame(
    [
        {
            "Check": name.replace("_", " ").capitalize(),
            "Result": "PASS" if passed else "FAIL",
        }
        for name, passed in checks_map.items()
    ]
)
st.dataframe(
    verification_df,
    hide_index=True,
    alt="Executive summary traceability and reconciliation checks with PASS or FAIL results.",
    column_config={
        "Check": st.column_config.TextColumn("Check"),
        "Result": st.column_config.TextColumn("Result"),
    },
)

# ---------------------------------------------------------------------------
# Data quality / foreign-key checks
# ---------------------------------------------------------------------------

st.subheader("Data quality checks")
data_quality = ops["data_quality"]
dq_checks = data_quality.get("checks", [])
dq_passed = sum(1 for c in dq_checks if c["status"] == "PASS")
allow = data_quality.get("master_allowlist_counts", {})
st.caption(
    f"{dq_passed}/{len(dq_checks)} data-quality and foreign-key checks passed. "
    f"Master allow-lists: {du.fmt_int(allow.get('facility_ids', 0))} facilities, "
    f"{du.fmt_int(allow.get('skus', 0))} SKUs, and "
    f"{du.fmt_int(allow.get('bid_ids', 0))} bids."
)
st.dataframe(
    pd.DataFrame(
        [
            {
                "Check": c["name"],
                "Description": c["description"],
                "Expected": c["expected"],
                "Actual": c["actual"],
                "Difference": c["difference"],
                "Unit": c["unit"],
                "Status": c["status"],
            }
            for c in dq_checks
        ]
    ),
    hide_index=True,
    alt="Data-quality checks verifying foreign-key integrity against the master allow-lists in data/master/.",
    column_config={
        "Expected": st.column_config.NumberColumn(format="%.0f"),
        "Actual": st.column_config.NumberColumn(format="%.0f"),
        "Difference": st.column_config.NumberColumn(format="%.0f"),
    },
)
with st.expander(
    f"Foreign-key orphan checks — {len(data_quality.get('foreign_key_checks', []))} relationships",
    expanded=False,
):
    st.dataframe(
        pd.DataFrame(data_quality.get("foreign_key_checks", [])),
        hide_index=True,
        alt="Each foreign-key relationship between clean tables and master allow-lists with its orphan-row count and PASS or FAIL status.",
        column_config={
            "name": st.column_config.TextColumn("Check"),
            "description": st.column_config.TextColumn("Relationship"),
            "orphan_rows": st.column_config.NumberColumn("Orphan rows", format="%d"),
            "status": st.column_config.TextColumn("Status"),
        },
    )

# ---------------------------------------------------------------------------
# Reconciliation details
# ---------------------------------------------------------------------------

st.subheader("Reconciliation details")
suite_options = [
    f"Budget reconciliation ({len(budget_checks)})",
    f"Ops & data quality ({len(ops_checks)})",
]
suite = st.segmented_control(
    "Check suite",
    options=suite_options,
    default=suite_options[0],
    required=True,
    key="assurance_suite",
)
if suite is None:
    suite = suite_options[0]

if suite == suite_options[0]:
    checks = budget_checks
    caption = (
        f"{budget_passed}/{len(budget_checks)} checks passed · tolerance "
        f"±{budget['tolerance_pkr_million']} Rs. M · source `reports/budget_audit.json`"
    )
else:
    checks = ops_checks
    caption = (
        f"{ops_passed}/{len(ops_checks)} checks passed · source "
        "`reports/ops_analytics.json`"
    )

st.caption(caption)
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
        for c in checks
    ]
)
st.dataframe(
    checks_df,
    hide_index=True,
    height=420,
    alt="Reconciliation checks comparing expected and actual values with tolerance and PASS or FAIL status.",
    column_config={
        "Expected": st.column_config.NumberColumn(format="%.6f"),
        "Actual": st.column_config.NumberColumn(format="%.6f"),
        "Difference": st.column_config.NumberColumn(format="%.6f"),
        "Tolerance": st.column_config.NumberColumn(format="%.6f"),
    },
)

# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

st.subheader("Download reports & hand-off bundle")


def download_button(name: str, label: str, icon: str) -> None:
    key = f"download_{name.replace('.', '_')}"
    if not du.report_available(name):
        st.button(
            f"{label} (not generated)",
            icon=icon,
            disabled=True,
            width="stretch",
            key=f"{key}_missing",
        )
        return
    st.download_button(
        label,
        data=du.load_report_bytes(name),
        file_name=name,
        mime=du.mime_type_for(name),
        icon=icon,
        width="stretch",
        key=key,
        on_click="ignore",
    )


col_exec, col_budget, col_ops = st.columns(3)
with col_exec:
    with st.container(border=True):
        st.markdown("**Executive pack**")
        st.caption("Audited executive summary, figure register, and clean hand-off archive.")
        download_button(
            "executive_summary.md",
            "Executive summary (Markdown)",
            ":material/description:",
        )
        download_button(
            "executive_summary.docx",
            "Executive summary (Word)",
            ":material/article:",
        )
        download_button(
            "executive_summary_verification.json",
            "Figure verification register",
            ":material/fact_check:",
        )
        download_button(
            "medifund_handoff_bundle.zip",
            "Clean hand-off bundle (ZIP)",
            ":material/folder_zip:",
        )
        if du.report_available("medifund_handoff_bundle.zip"):
            bundle_bytes = du.load_report_bytes("medifund_handoff_bundle.zip")
            st.caption(
                f"{len(bundle_bytes):,} bytes · SHA-256 "
                f"`{hashlib.sha256(bundle_bytes).hexdigest()}`"
            )
with col_budget:
    with st.container(border=True):
        st.markdown("**Budget audit**")
        st.caption(
            f"Generated {budget.get('generated_at', 'n/a')} · "
            f"{budget_passed}/{len(budget_checks)} checks PASS."
        )
        download_button(
            "budget_audit.md",
            "Budget audit (Markdown)",
            ":material/receipt_long:",
        )
        download_button(
            "budget_audit.json",
            "Budget audit (JSON)",
            ":material/data_object:",
        )
with col_ops:
    with st.container(border=True):
        st.markdown("**Ops analytics**")
        st.caption(
            f"Generated {ops.get('generated_at', 'n/a')} · "
            f"{ops_passed}/{len(ops_checks)} checks PASS."
        )
        download_button(
            "ops_analytics.md",
            "Ops analytics (Markdown)",
            ":material/monitoring:",
        )
        download_button(
            "ops_analytics.json",
            "Ops analytics (JSON)",
            ":material/data_object:",
        )

# ---------------------------------------------------------------------------
# Executive summary preview
# ---------------------------------------------------------------------------

if du.report_available("executive_summary.md"):
    with st.expander("Preview executive summary (Markdown)", expanded=False):
        st.markdown(du.load_report_text("executive_summary.md"))
