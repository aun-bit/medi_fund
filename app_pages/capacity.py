"""Healthcare capacity page."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

import dashboard_utils as du

st.title("Healthcare capacity", icon=":material/local_hospital:", anchor=False)
st.markdown(
    "Facility beds, ICU requirements, 30-day readmissions, and oxygen capacity, "
    "read from `reports/ops_analytics.json`."
)

ops = du.load_ops()
capacity = ops["capacity"]
callouts = capacity["callouts"]

by_facility = pd.DataFrame(capacity["by_facility"])
by_district = pd.DataFrame(capacity["by_district"])
total_beds = int(by_facility["total_beds"].sum())
total_icu_beds = int(by_facility["icu_beds"].sum())
total_oxygen = float(by_facility["total_oxygen_units"].sum())

with st.grid(4, gap="medium"):
    st.metric(
        "Facilities",
        du.fmt_int(capacity["facility_count"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Districts",
        du.fmt_int(capacity["district_count"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Total visits",
        du.fmt_int(capacity["total_visits"]),
        border=True,
        height="stretch",
    )
    st.metric(
        "Total beds",
        du.fmt_int(total_beds),
        border=True,
        height="stretch",
        help=f"{du.fmt_int(total_icu_beds)} ICU beds and {du.fmt_int(total_oxygen)} oxygen units across all facilities.",
    )
    st.metric(
        "ICU required",
        du.fmt_int(capacity["total_icu_required"]),
        border=True,
        height="stretch",
        help="Visits where ICU care was required.",
    )
    st.metric(
        "ICU requirement rate",
        du.fmt_pct(capacity["icu_required_rate_pct"]),
        border=True,
        height="stretch",
        help=f"{capacity['total_icu_required']} of {du.fmt_int(capacity['total_visits'])} visits.",
    )
    st.metric(
        "30-day readmitted",
        du.fmt_int(capacity["total_readmitted_30d"]),
        border=True,
        height="stretch",
        help="Visits readmitted within 30 days.",
    )
    st.metric(
        "Readmission rate",
        du.fmt_pct(capacity["readmission_rate_pct"]),
        border=True,
        height="stretch",
        help=f"{capacity['total_readmitted_30d']} of {du.fmt_int(capacity['total_visits'])} visits.",
    )

# ---------------------------------------------------------------------------
# Vehari / Mailsi callout cards
# ---------------------------------------------------------------------------

st.subheader("Vehari district & tehsil callouts")
callout_labels = {
    "vehari_district": "Vehari District",
    "mailsi_tehsil": "Mailsi Tehsil",
    "vehari_tehsil": "Vehari Tehsil",
}
callout_cols = st.columns(len(callout_labels))
for col, (key, label) in zip(callout_cols, callout_labels.items()):
    if key not in callouts:
        continue
    item = callouts[key]
    with col:
        with st.container(border=True):
            st.markdown(f"**{label}**")
            st.caption(
                f"{item['facility_count']} facilities · "
                f"{du.fmt_int(item['total_beds'])} beds · "
                f"{du.fmt_int(item['icu_beds'])} ICU beds · "
                f"{du.fmt_int(item['total_oxygen_units'])} oxygen units"
            )
            with st.container(horizontal=True):
                st.metric("Visits", du.fmt_int(item["visit_count"]))
                st.metric(
                    "ICU required",
                    f"{item['icu_required_count']} ({item['icu_required_rate_pct']:.2f}%)",
                )
                st.metric(
                    "Readmitted 30d",
                    f"{item['readmitted_30d_count']} ({item['readmission_rate_pct']:.2f}%)",
                )

# ---------------------------------------------------------------------------
# District charts
# ---------------------------------------------------------------------------

visits_by_district = (
    by_district[["district", "visit_count"]]
    .rename(columns={"district": "District", "visit_count": "Visits"})
    .sort_values("Visits", ascending=False, ignore_index=True)
)
district_rates = (
    by_district[["district", "icu_required_rate_pct", "readmission_rate_pct"]]
    .rename(
        columns={
            "district": "District",
            "icu_required_rate_pct": "ICU required rate (%)",
            "readmission_rate_pct": "Readmission rate (%)",
        }
    )
    .sort_values("ICU required rate (%)", ascending=False, ignore_index=True)
)
top_visits = visits_by_district.iloc[0]
top_icu = max(capacity["by_district"], key=lambda d: d["icu_required_rate_pct"])
top_readm = max(capacity["by_district"], key=lambda d: d["readmission_rate_pct"])

col_left, col_right = st.columns(2)
with col_left:
    with st.container(border=True):
        st.subheader("Visits by district")
        st.caption(f"{du.fmt_int(capacity['total_visits'])} visits across {capacity['district_count']} districts.")
        st.echarts_chart(
            du.bar_option(
                visits_by_district,
                "District",
                "Visits",
                horizontal=True,
                value_format="%,d",
                show_labels=True,
            ),
            height=du.horizontal_bar_height(len(visits_by_district)),
            alt=(
                f"Hospital visits by district; {top_visits['District']} has the most visits "
                f"at {top_visits['Visits']:,} out of {capacity['total_visits']:,} total."
            ),
        )
with col_right:
    with st.container(border=True):
        st.subheader("ICU & readmission rates by district")
        st.caption("Percentages of visits in each district.")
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
# District table
# ---------------------------------------------------------------------------

st.subheader("District summary")
district_table = by_district[
    [
        "district",
        "facility_count",
        "visit_count",
        "icu_required_count",
        "icu_required_rate_pct",
        "readmitted_30d_count",
        "readmission_rate_pct",
        "total_beds",
        "icu_beds",
        "total_oxygen_units",
    ]
].copy()
st.dataframe(
    district_table,
    hide_index=True,
    alt="District-level facility counts, visits, ICU requirements, 30-day readmissions, beds, and oxygen units.",
    column_config={
        "district": st.column_config.TextColumn("District"),
        "facility_count": st.column_config.NumberColumn("Facilities", format="%d"),
        "visit_count": st.column_config.NumberColumn("Visits", format="%,d"),
        "icu_required_count": st.column_config.NumberColumn("ICU required", format="%,d"),
        "icu_required_rate_pct": st.column_config.NumberColumn(
            "ICU rate (%)", format="%.2f%%"
        ),
        "readmitted_30d_count": st.column_config.NumberColumn(
            "Readmitted 30d", format="%,d"
        ),
        "readmission_rate_pct": st.column_config.NumberColumn(
            "Readmission rate (%)", format="%.2f%%"
        ),
        "total_beds": st.column_config.NumberColumn("Total beds", format="%,d"),
        "icu_beds": st.column_config.NumberColumn("ICU beds", format="%,d"),
        "total_oxygen_units": st.column_config.NumberColumn(
            "Oxygen units", format="%,d"
        ),
    },
)

# ---------------------------------------------------------------------------
# Facility table with district filter
# ---------------------------------------------------------------------------

st.subheader("Facility detail")
district_options = ["All districts", *sorted(by_facility["district"].unique().tolist())]
district_choice = st.selectbox(
    "District",
    options=district_options,
    index=0,
    key="capacity_district",
)

facility_table = by_facility.copy()
if district_choice != "All districts":
    facility_table = facility_table[facility_table["district"] == district_choice]

st.caption(
    f"Showing {len(facility_table)} of {len(by_facility)} facilities "
    f"({district_choice})."
)
st.dataframe(
    facility_table[
        [
            "facility_id",
            "facility_name",
            "district",
            "tehsil",
            "province",
            "level",
            "total_beds",
            "icu_beds",
            "visit_count",
            "icu_required_count",
            "icu_required_rate_pct",
            "readmitted_30d_count",
            "readmission_rate_pct",
            "avg_length_of_stay",
            "total_oxygen_units",
        ]
    ],
    hide_index=True,
    height=420,
    alt="Facility-level beds, visits, ICU requirements, readmissions, average length of stay, and oxygen units filtered by district.",
    column_config={
        "facility_id": st.column_config.TextColumn("Facility ID"),
        "facility_name": st.column_config.TextColumn("Facility"),
        "district": st.column_config.TextColumn("District"),
        "tehsil": st.column_config.TextColumn("Tehsil"),
        "province": st.column_config.TextColumn("Province"),
        "level": st.column_config.TextColumn("Level"),
        "total_beds": st.column_config.NumberColumn("Total beds", format="%,d"),
        "icu_beds": st.column_config.NumberColumn("ICU beds", format="%,d"),
        "visit_count": st.column_config.NumberColumn("Visits", format="%,d"),
        "icu_required_count": st.column_config.NumberColumn("ICU required", format="%,d"),
        "icu_required_rate_pct": st.column_config.NumberColumn(
            "ICU rate (%)", format="%.2f%%"
        ),
        "readmitted_30d_count": st.column_config.NumberColumn(
            "Readmitted 30d", format="%,d"
        ),
        "readmission_rate_pct": st.column_config.NumberColumn(
            "Readmission rate (%)", format="%.2f%%"
        ),
        "avg_length_of_stay": st.column_config.NumberColumn(
            "Avg length of stay", format="%.2f"
        ),
        "total_oxygen_units": st.column_config.NumberColumn(
            "Oxygen units", format="%,d"
        ),
    },
)
