"""Frontend tests: MEDIFUND AI Streamlit dashboard (AppTest)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
APP_FILE = str(ROOT / "streamlit_app.py")

sys.path.insert(0, str(ROOT))
import dashboard_utils as du  # noqa: E402

PAGES = {
    "overview": "app_pages/overview.py",
    "finance": "app_pages/finance.py",
    "supply_chain": "app_pages/supply_chain.py",
    "capacity": "app_pages/capacity.py",
    "procurement": "app_pages/procurement.py",
    "assurance": "app_pages/assurance.py",
}


def _load_reports() -> tuple[dict, dict, dict]:
    reports = ROOT / "reports"
    budget = json.loads((reports / "budget_audit.json").read_text(encoding="utf-8"))
    ops = json.loads((reports / "ops_analytics.json").read_text(encoding="utf-8"))
    verification = json.loads(
        (reports / "executive_summary_verification.json").read_text(encoding="utf-8")
    )
    return budget, ops, verification


def _open_page(page: str) -> AppTest:
    at = AppTest.from_file(APP_FILE, default_timeout=60)
    at.run()
    if page != "overview":
        at.switch_page(PAGES[page])
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _metric_values(at: AppTest) -> dict[str, str]:
    """Map label -> value, keeping the first (top-level KPI) occurrence."""
    values: dict[str, str] = {}
    for metric in at.metric:
        values.setdefault(metric.label, metric.value)
    return values


# ---------------------------------------------------------------------------
# Unit tests for shared helpers
# ---------------------------------------------------------------------------


def test_formatters() -> None:
    assert du.fmt_int(1500) == "1,500"
    assert du.fmt_pkr_m(669.8) == "Rs. 669.80M"
    assert du.fmt_pkr_m(412.6196, decimals=4) == "Rs. 412.6196M"
    assert du.fmt_pkr(295013840) == "PKR 295,013,840"
    assert du.fmt_pct(4.73) == "4.73%"
    assert du.fmt_pct(63.3961, decimals=1) == "63.4%"
    assert du.fmt_ratio_pct(0.633961) == "63.40%"


def test_report_loaders_and_mime_types() -> None:
    budget, ops, verification = _load_reports()
    assert du.load_budget()["totals"] == budget["totals"]
    assert du.load_ops()["capacity"] == ops["capacity"]
    assert du.load_verification()["checks"] == verification["checks"]
    assert du.report_available("executive_summary.md")
    assert du.load_report_bytes("executive_summary.docx").startswith(b"PK")
    assert len(du.load_report_bytes("medifund_handoff_bundle.zip")) > 0
    assert du.load_report_text("executive_summary.md").strip()
    assert du.mime_type_for("budget_audit.json") == "application/json"
    assert du.mime_type_for("executive_summary.docx") == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert du.mime_type_for("medifund_handoff_bundle.zip") == "application/zip"
    assert du.mime_type_for("unknown.bin") == "application/octet-stream"


def test_chart_builders_use_dataframe_source() -> None:
    df = pd.DataFrame({"Category": ["A", "B"], "Value": [1.5, 2.5]})
    bar = du.bar_option(df, "Category", "Value", horizontal=True, show_labels=True)
    assert bar["dataset"]["source"] is df
    assert bar["series"][0]["type"] == "bar"
    assert bar["series"][0]["encode"] == {"x": "Value", "y": "Category"}

    multi = du.multi_bar_option(
        df,
        "Category",
        ["Value"],
        labels=["Value label"],
        stacked=True,
    )
    assert multi["series"][0]["stack"] == "total"
    assert multi["series"][0]["name"] == "Value label"

    donut = du.donut_option(df, "Category", "Value")
    assert donut["dataset"]["source"] is df
    assert donut["series"][0]["type"] == "pie"
    assert du.horizontal_bar_height(0) == 220
    assert du.horizontal_bar_height(15) == 70 + 24 * 15


# ---------------------------------------------------------------------------
# Page rendering tests
# ---------------------------------------------------------------------------


def test_overview_page_renders_audited_figures() -> None:
    budget, ops, verification = _load_reports()
    b = budget["totals"]
    at = _open_page("overview")
    assert [t.value for t in at.title] == ["Executive overview"]

    values = _metric_values(at)
    assert values["Approved budget"] == du.fmt_pkr_m(b["approved_budget_pkr_million"])
    assert values["Revised budget"] == du.fmt_pkr_m(b["revised_budget_pkr_million"])
    assert values["Cash releases"] == du.fmt_pkr_m(b["cash_releases_pkr_million"])
    assert values["Cash release / revised budget"] == du.fmt_ratio_pct(
        b["cash_release_to_revised_ratio"]
    )
    assert values["Release lag"] == du.fmt_pkr_m(b["release_lag_pkr_million"])
    assert values["Committed"] == du.fmt_pkr_m(b["committed_pkr_million"])
    assert values["Actual expenditure"] == du.fmt_pkr_m(b["actual_expenditure_pkr_million"])
    assert values["Payable exposure"] == du.fmt_pkr_m(b["payable_exposure_pkr_million"])
    assert values["Reorder-point alert SKUs"] == (
        f"{ops['supply_chain']['reorder_alert_count']} / {ops['supply_chain']['sku_count']}"
    )
    assert values["Stock movement value"] == du.fmt_pkr(
        ops["supply_chain"]["total_stock_movement_value_pkr"]
    )
    assert values["Hospital visits"] == du.fmt_int(ops["capacity"]["total_visits"])
    assert values["ICU requirement rate"] == du.fmt_pct(
        ops["capacity"]["icu_required_rate_pct"]
    )

    assert len(at.get("echarts_chart")) == 4
    assert len(at.warning) == 1
    warning_text = at.warning[0].value
    assert "A03927" in warning_text
    assert "51" in warning_text
    assert "Rs. 2.83M" in warning_text

    markdown = "\n".join(m.value for m in at.markdown)
    assert f"Figures {verification['verified_figures']}/{verification['total_figures']} verified" in markdown
    assert "Budget 21/21 PASS" in markdown
    assert "Ops 23/23 PASS" in markdown


def test_finance_page_renders_and_filters_by_account() -> None:
    budget, _, _ = _load_reports()
    at = _open_page("finance")
    assert [t.value for t in at.title] == ["Finance & payables"]
    assert len(at.metric) == 12
    assert len(at.dataframe) == 3
    assert len(at.get("echarts_chart")) == 2
    assert len(at.dataframe[0].value) == len(budget["by_account"])
    assert len(at.dataframe[1].value) == len(
        budget["flags"]["commitment_overrun_rows"]
    )

    scope = at.segmented_control(key="finance_account")
    assert scope.options == ["All accounts", *budget["by_account"].keys()]
    account = "A03927"
    scope.set_value(account).run()
    assert not at.exception, [e.value for e in at.exception]

    acct = budget["by_account"][account]
    values = _metric_values(at)
    assert values["Approved budget"] == du.fmt_pkr_m(acct["approved_budget_pkr_million"])
    assert values["Cash releases"] == du.fmt_pkr_m(acct["cash_releases_pkr_million"])
    assert values["Monthly ledger releases"] == du.fmt_pkr_m(
        acct["monthly_release_pkr_million"], decimals=4
    )
    assert values["PO value"] == du.fmt_pkr_m(acct["po_value_pkr_million"])
    expected_overruns = [
        row
        for row in budget["flags"]["commitment_overrun_rows"]
        if row["account_code"] == account
    ]
    assert len(at.dataframe[1].value) == len(expected_overruns)
    assert any("Showing Account A03927." == c.value for c in at.caption)


def test_supply_chain_page_renders_and_filters_skus() -> None:
    _, ops, _ = _load_reports()
    supply = ops["supply_chain"]
    at = _open_page("supply_chain")
    assert [t.value for t in at.title] == ["Supply chain"]

    values = _metric_values(at)
    assert values["SKUs monitored"] == "50"
    assert values["Reorder-point alerts"] == "14"
    assert values["Movement value"] == du.fmt_pkr(supply["total_stock_movement_value_pkr"])
    assert len(at.get("echarts_chart")) == 2
    assert len(at.dataframe[1].value) == supply["sku_count"]

    categories = sorted({row["category"] for row in supply["sku_summary"]})
    pills = at.get("pills")[0]
    assert pills.label == "Category"
    assert pills.options == categories
    pills.set_value(["Diagnostics"]).run()
    assert not at.exception, [e.value for e in at.exception]
    expected_diag = sum(
        1 for row in supply["sku_summary"] if row["category"] == "Diagnostics"
    )
    assert len(at.dataframe[1].value) == expected_diag
    assert any(f"Showing {expected_diag} of 50 SKUs." == c.value for c in at.caption)

    at.toggle(key="supply_alerts_only").set_value(True).run()
    assert not at.exception, [e.value for e in at.exception]
    expected_alerts = sum(
        1
        for row in supply["sku_summary"]
        if row["category"] == "Diagnostics" and row["reorder_alert"]
    )
    assert len(at.dataframe[1].value) == expected_alerts
    assert expected_alerts == supply["reorder_alert_count"] or expected_alerts < expected_diag
    assert any(f"Showing {expected_alerts} of 50 SKUs." == c.value for c in at.caption)


def test_capacity_page_renders_callouts_and_filters_district() -> None:
    _, ops, _ = _load_reports()
    capacity = ops["capacity"]
    at = _open_page("capacity")
    assert [t.value for t in at.title] == ["Healthcare capacity"]

    values = _metric_values(at)
    assert values["Facilities"] == "50"
    assert values["Districts"] == "15"
    assert values["Total visits"] == "1,500"
    assert values["ICU requirement rate"] == du.fmt_pct(capacity["icu_required_rate_pct"])
    assert values["Readmission rate"] == du.fmt_pct(capacity["readmission_rate_pct"])
    assert len(at.get("echarts_chart")) == 2
    assert len(at.dataframe[0].value) == capacity["district_count"]
    assert len(at.dataframe[1].value) == capacity["facility_count"]

    vehari = capacity["callouts"]["vehari_district"]
    assert any("Vehari District" in m.value for m in at.markdown)
    assert any(
        f"{vehari['facility_count']} facilities" in c.value
        and f"{vehari['total_beds']:,} beds" in c.value
        for c in at.caption
    )

    select = at.selectbox(key="capacity_district")
    assert select.value == "All districts"
    select.set_value("Vehari").run()
    assert not at.exception, [e.value for e in at.exception]
    expected = sum(
        1 for row in capacity["by_facility"] if row["district"] == "Vehari"
    )
    assert expected == vehari["facility_count"]
    assert len(at.dataframe[1].value) == expected
    assert any(
        f"Showing {expected} of 50 facilities (Vehari)." == c.value for c in at.caption
    )


def test_procurement_page_renders_lot_and_bid_metrics() -> None:
    _, ops, _ = _load_reports()
    procurement = ops["procurement"]
    at = _open_page("procurement")
    assert [t.value for t in at.title] == ["Procurement"]

    values = _metric_values(at)
    assert values["Vendors"] == str(procurement["vendor_count"])
    assert values["Total bids"] == str(procurement["total_bids"])
    assert values["Total bid value"] == du.fmt_pkr_m(
        procurement["total_bid_value_pkr_million"]
    )
    assert values["Responsive bids"] == (
        f"{procurement['responsive_count']} ({procurement['responsive_rate_pct']:.2f}%)"
    )
    assert values["Non-responsive bids"] == (
        f"{procurement['non_responsive_count']} "
        f"({100 - procurement['responsive_rate_pct']:.2f}%)"
    )
    assert values["Avg technical score"] == f"{procurement['avg_technical_score']:.2f}"
    assert values["Knockdown pass"] == str(procurement["knockdown_pass_count"])
    assert values["Knockdown fail"] == str(procurement["knockdown_fail_count"])
    assert len(at.get("echarts_chart")) == 4
    assert len(at.dataframe[0].value) == len(procurement["by_lot"])
    assert len(at.dataframe[1].value) == len(procurement["by_lot_status"])
    assert any("Lot 1" in m.value for m in at.markdown)
    assert any("Lot 2" in m.value for m in at.markdown)


def test_assurance_page_renders_checks_and_downloads() -> None:
    budget, ops, verification = _load_reports()
    at = _open_page("assurance")
    assert [t.value for t in at.title] == ["Assurance & downloads"]

    values = _metric_values(at)
    assert values["Registered figures"] == str(verification["total_figures"])
    assert values["Verified figures"] == (
        f"{verification['verified_figures']} / {verification['total_figures']}"
    )
    assert values["Headline figures"] == str(verification["headline_figures_count"])
    assert values["All figures traceable"] == "PASS"
    assert values["Budget reconciliation"] == "21/21 PASS"
    assert values["Ops reconciliation"] == "23/23 PASS"
    assert values["Foreign-key orphan rows"] == "0"
    assert values["FK match master"] == "PASS"

    # Traceability checks, data quality checks, and reconciliation table
    assert len(at.dataframe) == 4
    assert len(at.dataframe[0].value) == len(verification["checks"])
    assert len(at.dataframe[1].value) == len(ops["data_quality"]["checks"])
    assert len(at.dataframe[3].value) == len(budget["reconciliation"]["checks"])
    assert len(at.expander) == 2

    suite = at.segmented_control(key="assurance_suite")
    suite.set_value(suite.options[1]).run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.dataframe[3].value) == len(ops["reconciliation"]["checks"])
    assert any(
        f"{sum(1 for c in ops['reconciliation']['checks'] if c['status'] == 'PASS')}"
        "/23 checks passed" in c.value
        for c in at.caption
    )

    downloads = at.get("download_button")
    labels = [d.label for d in downloads]
    assert labels == [
        "Executive summary (Markdown)",
        "Executive summary (Word)",
        "Figure verification register",
        "Clean hand-off bundle (ZIP)",
        "Budget audit (Markdown)",
        "Budget audit (JSON)",
        "Ops analytics (Markdown)",
        "Ops analytics (JSON)",
    ]
