"""Milestone 5: Generate the verified executive summary (Markdown + DOCX).

Every numeric value rendered into ``reports/executive_summary.md`` is read
directly from the audited source reports:

- ``reports/budget_audit.json`` (Milestone 3)
- ``reports/ops_analytics.json`` (Milestone 4)

A machine-readable traceability register is written to
``reports/executive_summary_verification.json`` mapping each figure to its
source report and JSON path.  The DOCX report is produced with the Python
standard library only (no extra dependency required).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPORTS_DIR = ROOT / "reports"

BUDGET_KEY = "budget_audit"
OPS_KEY = "ops_analytics"

REPORT_FILES: dict[str, str] = {
    BUDGET_KEY: "reports/budget_audit.json",
    OPS_KEY: "reports/ops_analytics.json",
}


def resolve_path(data: Any, path: str) -> Any:
    """Resolve a dotted path (list indices supported) inside a JSON object."""
    current = data
    for part in path.split("."):
        if isinstance(current, list):
            current = current[int(part)]
        else:
            current = current[part]
    return current


def format_number(
    value: float,
    *,
    decimals: int = 0,
    comma: bool = False,
    scale: float = 1.0,
    suffix: str = "",
) -> str:
    scaled = float(value) * float(scale)
    if comma:
        text = f"{scaled:,.{decimals}f}"
    else:
        text = f"{scaled:.{decimals}f}"
    return f"{text}{suffix}"


def _same_number(a: float, b: float) -> bool:
    return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-9)


class FigureRegistry:
    """Tracks every numeric figure rendered into the executive summary."""

    def __init__(self, report_data: dict[str, dict[str, Any]]) -> None:
        self.report_data = report_data
        self.figures: list[dict[str, Any]] = []
        self.headline_ids: list[str] = []
        self._id_counts: dict[str, int] = {}

    def _unique_id(self, base: str) -> str:
        count = self._id_counts.get(base, 0) + 1
        self._id_counts[base] = count
        return base if count == 1 else f"{base}#{count}"

    def _append(self, entry: dict[str, Any], headline: bool) -> str:
        entry["headline"] = bool(headline)
        self.figures.append(entry)
        if headline:
            self.headline_ids.append(entry["id"])
        return entry["formatted_value"]

    def num(
        self,
        report_key: str,
        path: str,
        label: str,
        *,
        decimals: int = 0,
        comma: bool = False,
        scale: float = 1.0,
        suffix: str = "",
        unit: str = "",
        headline: bool = False,
    ) -> str:
        data = self.report_data[report_key]
        raw = resolve_path(data, path)
        if raw is None or isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(
                f"Figure {report_key}:{path} is not numeric (got {raw!r})"
            )
        if not math.isfinite(float(raw)):
            raise ValueError(f"Figure {report_key}:{path} is not finite")
        display = format_number(
            float(raw),
            decimals=decimals,
            comma=comma,
            scale=scale,
            suffix=suffix,
        )
        entry = {
            "id": self._unique_id(f"{report_key}.{path}"),
            "label": label,
            "value": raw,
            "formatted_value": display,
            "unit": unit,
            "source_report": REPORT_FILES[report_key],
            "json_path": path,
            "derived": False,
            "format": {
                "decimals": decimals,
                "comma": comma,
                "scale": scale,
                "suffix": suffix,
            },
            "verification": "PASS",
        }
        return self._append(entry, headline)

    def derived(
        self,
        report_key: str,
        label: str,
        *,
        kind: str,
        path: str,
        field: str | None = None,
        equals: Any = None,
        decimals: int = 0,
        comma: bool = False,
        scale: float = 1.0,
        suffix: str = "",
        unit: str = "",
        headline: bool = False,
    ) -> str:
        data = self.report_data[report_key]
        target = resolve_path(data, path)
        if not isinstance(target, list):
            raise ValueError(f"Derived figure path {report_key}:{path} is not a list")
        if kind == "length":
            raw: Any = len(target)
        elif kind == "count_where":
            raw = sum(
                1 for item in target if str(item.get(field)) == str(equals)
            )
        elif kind == "sum_field":
            raw = sum(float(item.get(field, 0) or 0) for item in target)
            if float(raw).is_integer():
                raw = int(raw)
        else:
            raise ValueError(f"Unsupported derived kind: {kind}")
        display = format_number(
            float(raw),
            decimals=decimals,
            comma=comma,
            scale=scale,
            suffix=suffix,
        )
        base = f"{report_key}.{path}.{kind}"
        if field is not None:
            base += f".{field}"
        entry = {
            "id": self._unique_id(base),
            "label": label,
            "value": raw,
            "formatted_value": display,
            "unit": unit,
            "source_report": REPORT_FILES[report_key],
            "json_path": path,
            "derived": True,
            "derivation": {
                "kind": kind,
                "path": path,
                "field": field,
                "equals": equals,
            },
            "format": {
                "decimals": decimals,
                "comma": comma,
                "scale": scale,
                "suffix": suffix,
            },
            "verification": "PASS",
        }
        return self._append(entry, headline)


def verify_figures(
    figures: list[dict[str, Any]], report_data: dict[str, dict[str, Any]]
) -> list[str]:
    """Re-resolve every registered figure against its source JSON report."""
    errors: list[str] = []
    for fig in figures:
        key = BUDGET_KEY if fig["source_report"] == REPORT_FILES[BUDGET_KEY] else OPS_KEY
        data = report_data[key]
        try:
            if fig.get("derived"):
                derivation = fig["derivation"]
                target = resolve_path(data, derivation["path"])
                kind = derivation["kind"]
                if kind == "length":
                    resolved: Any = len(target)
                elif kind == "count_where":
                    resolved = sum(
                        1
                        for item in target
                        if str(item.get(derivation["field"]))
                        == str(derivation["equals"])
                    )
                elif kind == "sum_field":
                    resolved = sum(
                        float(item.get(derivation["field"], 0) or 0)
                        for item in target
                    )
                else:
                    raise ValueError(f"unknown derivation {kind}")
            else:
                resolved = resolve_path(data, fig["json_path"])
            if not _same_number(float(resolved), float(fig["value"])):
                errors.append(
                    f"{fig['id']}: source value {resolved!r} != recorded {fig['value']!r}"
                )
            fmt = fig["format"]
            expected_display = format_number(
                float(fig["value"]),
                decimals=fmt["decimals"],
                comma=fmt["comma"],
                scale=fmt["scale"],
                suffix=fmt["suffix"],
            )
            if expected_display != fig["formatted_value"]:
                errors.append(
                    f"{fig['id']}: display {fig['formatted_value']!r} != {expected_display!r}"
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{fig['id']}: {exc}")
    return errors

def _append_snapshot_table(
    lines: list[str],
    title: str,
    rows: list[tuple[str, str, str]],
) -> None:
    lines.append(f"### {title}")
    lines.append("")
    lines.append("| Metric | Value | Source Report | Verification |")
    lines.append("| :--- | ---: | :--- | :---: |")
    for label, display, source in rows:
        lines.append(f"| {label} | {display} | `{source}` | PASS |")
    lines.append("")


def build_summary(
    budget: dict[str, Any],
    ops: dict[str, Any],
    *,
    budget_path: Path,
    ops_path: Path,
    write_docx: bool = True,
) -> tuple[str, dict[str, Any]]:
    report_data = {BUDGET_KEY: budget, OPS_KEY: ops}
    reg = FigureRegistry(report_data)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    short_names = {
        BUDGET_KEY: Path(REPORT_FILES[BUDGET_KEY]).name,
        OPS_KEY: Path(REPORT_FILES[OPS_KEY]).name,
    }

    def fnum(
        domain: str,
        label: str,
        report_key: str,
        path: str,
        **kwargs: Any,
    ) -> tuple[str, str, str]:
        headline = kwargs.pop("headline", True)
        display = reg.num(
            report_key, path, label, headline=headline, **kwargs
        )
        return (label, display, short_names[report_key])

    lines: list[str] = []
    lines.append("# MEDIFUND AI — Executive Summary")
    lines.append("")
    budget_years = ", ".join(str(y) for y in budget.get("budget_years", []))
    lines.append(f"Generated: {generated_at}  ")
    lines.append(
        f"Scope: Pakistan-only healthcare capacity, FY {budget_years} "
        "budget/cash-release reconciliation, inventory and procurement evaluation  "
    )
    lines.append(
        "Audited source reports: `reports/budget_audit.json`, "
        "`reports/ops_analytics.json`  "
    )
    lines.append(
        "Units: PKR millions for budget, release, commitment, expenditure, "
        "payable and vendor bid values; PKR for SKU stock values; rates in percent."
    )
    lines.append("")

    # --- Finance snapshot -------------------------------------------------
    finance_rows = [
        fnum(
            "Finance",
            "Approved Budget (Rs. M)",
            BUDGET_KEY,
            "totals.approved_budget_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Revised Budget (Rs. M)",
            BUDGET_KEY,
            "totals.revised_budget_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Cash Releases (Rs. M)",
            BUDGET_KEY,
            "totals.cash_releases_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Cash Release / Revised Budget Ratio",
            BUDGET_KEY,
            "totals.cash_release_to_revised_ratio",
            decimals=2,
            scale=100.0,
            suffix="%",
            unit="percent",
        ),
        fnum(
            "Finance",
            "Release Lag (Rs. M)",
            BUDGET_KEY,
            "totals.release_lag_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Release Lag (%)",
            BUDGET_KEY,
            "totals.release_lag_pct",
            decimals=2,
            suffix="%",
            unit="percent",
        ),
        fnum(
            "Finance",
            "Monthly Ledger Releases (Rs. M)",
            BUDGET_KEY,
            "totals.monthly_release_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Committed (Rs. M)",
            BUDGET_KEY,
            "totals.committed_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Actual Expenditure (Rs. M)",
            BUDGET_KEY,
            "totals.actual_expenditure_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Uncommitted Release (Rs. M)",
            BUDGET_KEY,
            "totals.uncommitted_release_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Commitment Overrun Rows",
            BUDGET_KEY,
            "totals.commitment_overrun_row_count",
            decimals=0,
            unit="rows",
        ),
        fnum(
            "Finance",
            "Commitment Overrun Amount (Rs. M)",
            BUDGET_KEY,
            "totals.commitment_overrun_amount_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "PO Value (Rs. M)",
            BUDGET_KEY,
            "totals.po_value_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Paid (Rs. M)",
            BUDGET_KEY,
            "totals.paid_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Payable Exposure (Rs. M)",
            BUDGET_KEY,
            "totals.payable_exposure_pkr_million",
            decimals=4,
            unit="PKR millions",
        ),
        fnum(
            "Finance",
            "Facilities",
            BUDGET_KEY,
            "totals.facility_count",
            decimals=0,
            unit="facilities",
        ),
        fnum(
            "Finance",
            "Purchase Orders",
            BUDGET_KEY,
            "totals.po_count",
            decimals=0,
            unit="purchase orders",
        ),
        fnum(
            "Finance",
            "Payable POs",
            BUDGET_KEY,
            "totals.payable_po_count",
            decimals=0,
            unit="purchase orders",
        ),
    ]

    # --- Supply-chain snapshot -------------------------------------------
    supply_rows = [
        fnum(
            "Supply",
            "SKUs Monitored",
            OPS_KEY,
            "supply_chain.sku_count",
            decimals=0,
            unit="SKUs",
        ),
        fnum(
            "Supply",
            "Reorder-Point Alert SKUs",
            OPS_KEY,
            "supply_chain.reorder_alert_count",
            decimals=0,
            unit="SKUs",
        ),
        fnum(
            "Supply",
            "Stock Movement Rows",
            OPS_KEY,
            "supply_chain.total_stock_movement_count",
            decimals=0,
            comma=True,
            unit="rows",
        ),
        fnum(
            "Supply",
            "Total Qty Ordered",
            OPS_KEY,
            "supply_chain.total_qty_ordered",
            decimals=0,
            comma=True,
            unit="units",
        ),
        fnum(
            "Supply",
            "Total Stock Movement Value (PKR)",
            OPS_KEY,
            "supply_chain.total_stock_movement_value_pkr",
            decimals=2,
            comma=True,
            unit="PKR",
        ),
        fnum(
            "Supply",
            "Delivered Movements",
            OPS_KEY,
            "supply_chain.status_movement_counts.Delivered",
            decimals=0,
            comma=True,
            unit="rows",
        ),
        fnum(
            "Supply",
            "In Transit Movements",
            OPS_KEY,
            "supply_chain.status_movement_counts.In Transit",
            decimals=0,
            comma=True,
            unit="rows",
        ),
        fnum(
            "Supply",
            "Pending Release Movements",
            OPS_KEY,
            "supply_chain.status_movement_counts.Pending Release",
            decimals=0,
            comma=True,
            unit="rows",
        ),
    ]

    # --- Capacity snapshot ------------------------------------------------
    capacity_rows = [
        fnum(
            "Capacity",
            "Facilities",
            OPS_KEY,
            "capacity.facility_count",
            decimals=0,
            unit="facilities",
        ),
        fnum(
            "Capacity",
            "Districts",
            OPS_KEY,
            "capacity.district_count",
            decimals=0,
            unit="districts",
        ),
        fnum(
            "Capacity",
            "Total Visits",
            OPS_KEY,
            "capacity.total_visits",
            decimals=0,
            comma=True,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "ICU Required Visits",
            OPS_KEY,
            "capacity.total_icu_required",
            decimals=0,
            comma=True,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "ICU Required Rate",
            OPS_KEY,
            "capacity.icu_required_rate_pct",
            decimals=2,
            suffix="%",
            unit="percent",
        ),
        fnum(
            "Capacity",
            "30-Day Readmissions",
            OPS_KEY,
            "capacity.total_readmitted_30d",
            decimals=0,
            comma=True,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "30-Day Readmission Rate",
            OPS_KEY,
            "capacity.readmission_rate_pct",
            decimals=2,
            suffix="%",
            unit="percent",
        ),
        fnum(
            "Capacity",
            "Vehari District Visits",
            OPS_KEY,
            "capacity.callouts.vehari_district.visit_count",
            decimals=0,
            comma=True,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "Vehari District ICU Required",
            OPS_KEY,
            "capacity.callouts.vehari_district.icu_required_count",
            decimals=0,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "Vehari District 30-Day Readmissions",
            OPS_KEY,
            "capacity.callouts.vehari_district.readmitted_30d_count",
            decimals=0,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "Mailsi Tehsil Visits",
            OPS_KEY,
            "capacity.callouts.mailsi_tehsil.visit_count",
            decimals=0,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "Mailsi Tehsil ICU Required",
            OPS_KEY,
            "capacity.callouts.mailsi_tehsil.icu_required_count",
            decimals=0,
            unit="visits",
        ),
        fnum(
            "Capacity",
            "Mailsi Tehsil 30-Day Readmissions",
            OPS_KEY,
            "capacity.callouts.mailsi_tehsil.readmitted_30d_count",
            decimals=0,
            unit="visits",
        ),
    ]

    # --- Procurement snapshot --------------------------------------------
    procurement_rows = [
        fnum(
            "Procurement",
            "Vendors",
            OPS_KEY,
            "procurement.vendor_count",
            decimals=0,
            unit="vendors",
        ),
        fnum(
            "Procurement",
            "Total Bids",
            OPS_KEY,
            "procurement.total_bids",
            decimals=0,
            unit="bids",
        ),
        fnum(
            "Procurement",
            "Responsive Bids",
            OPS_KEY,
            "procurement.responsive_count",
            decimals=0,
            unit="bids",
        ),
        fnum(
            "Procurement",
            "Non-Responsive Bids",
            OPS_KEY,
            "procurement.non_responsive_count",
            decimals=0,
            unit="bids",
        ),
        fnum(
            "Procurement",
            "Responsive Rate",
            OPS_KEY,
            "procurement.responsive_rate_pct",
            decimals=2,
            suffix="%",
            unit="percent",
        ),
        fnum(
            "Procurement",
            "Total Bid Value (Rs. M)",
            OPS_KEY,
            "procurement.total_bid_value_pkr_million",
            decimals=2,
            comma=True,
            unit="PKR millions",
        ),
        fnum(
            "Procurement",
            "Responsive Bid Value (Rs. M)",
            OPS_KEY,
            "procurement.responsive_bid_value_pkr_million",
            decimals=2,
            comma=True,
            unit="PKR millions",
        ),
        fnum(
            "Procurement",
            "Non-Responsive Bid Value (Rs. M)",
            OPS_KEY,
            "procurement.non_responsive_bid_value_pkr_million",
            decimals=2,
            comma=True,
            unit="PKR millions",
        ),
        fnum(
            "Procurement",
            "Knockdown Pass",
            OPS_KEY,
            "procurement.knockdown_pass_count",
            decimals=0,
            unit="bids",
        ),
        fnum(
            "Procurement",
            "Knockdown Fail",
            OPS_KEY,
            "procurement.knockdown_fail_count",
            decimals=0,
            unit="bids",
        ),
        fnum(
            "Procurement",
            "Average Technical Score",
            OPS_KEY,
            "procurement.avg_technical_score",
            decimals=2,
            unit="score",
        ),
    ]

    # --- Data quality snapshot -------------------------------------------
    dq_rows: list[tuple[str, str, str]] = [
        fnum(
            "Quality",
            "Master Facility Allow-List IDs",
            OPS_KEY,
            "data_quality.master_allowlist_counts.facility_ids",
            decimals=0,
            unit="IDs",
        ),
        fnum(
            "Quality",
            "Master SKU Allow-List IDs",
            OPS_KEY,
            "data_quality.master_allowlist_counts.skus",
            decimals=0,
            unit="IDs",
        ),
        fnum(
            "Quality",
            "Master Bid Allow-List IDs",
            OPS_KEY,
            "data_quality.master_allowlist_counts.bid_ids",
            decimals=0,
            unit="IDs",
        ),
    ]
    fk_orphans = reg.derived(
        OPS_KEY,
        "FK Orphan Rows",
        kind="sum_field",
        path="data_quality.foreign_key_checks",
        field="orphan_rows",
        decimals=0,
        unit="rows",
        headline=True,
    )
    dq_rows.append(("FK Orphan Rows", fk_orphans, short_names[OPS_KEY]))
    budget_checks_passed = reg.derived(
        BUDGET_KEY,
        "Budget Reconciliation Checks Passed",
        kind="count_where",
        path="reconciliation.checks",
        field="status",
        equals="PASS",
        decimals=0,
        unit="checks",
        headline=True,
    )
    budget_checks_total = reg.derived(
        BUDGET_KEY,
        "Budget Reconciliation Checks Total",
        kind="length",
        path="reconciliation.checks",
        decimals=0,
        unit="checks",
        headline=True,
    )
    ops_checks_passed = reg.derived(
        OPS_KEY,
        "Ops Analytics Reconciliation Checks Passed",
        kind="count_where",
        path="reconciliation.checks",
        field="status",
        equals="PASS",
        decimals=0,
        unit="checks",
        headline=True,
    )
    ops_checks_total = reg.derived(
        OPS_KEY,
        "Ops Analytics Reconciliation Checks Total",
        kind="length",
        path="reconciliation.checks",
        decimals=0,
        unit="checks",
        headline=True,
    )
    budget_all_passed = bool(budget["reconciliation"]["all_passed"])
    ops_all_passed = bool(ops["reconciliation"]["all_passed"])
    dq_rows.append(
        (
            "Budget Reconciliation Checks (Passed / Total)",
            f"{budget_checks_passed}/{budget_checks_total} "
            f"({'PASS' if budget_all_passed else 'FAIL'})",
            short_names[BUDGET_KEY],
        )
    )
    dq_rows.append(
        (
            "Ops Analytics Reconciliation Checks (Passed / Total)",
            f"{ops_checks_passed}/{ops_checks_total} "
            f"({'PASS' if ops_all_passed else 'FAIL'})",
            short_names[OPS_KEY],
        )
    )
    dq_rows.append(
        (
            "Budget Reconciliation Tolerance (Rs. M)",
            fnum(
                "Quality",
                "Budget Reconciliation Tolerance (Rs. M)",
                BUDGET_KEY,
                "tolerance_pkr_million",
                decimals=2,
                unit="PKR millions",
            )[1],
            short_names[BUDGET_KEY],
        )
    )
    dq_rows.append(
        (
            "All FK Checks Match Master Allow-Lists",
            "PASS" if ops["data_quality"]["all_fk_match_master"] else "FAIL",
            short_names[OPS_KEY],
        )
    )

    lines.append("## Executive Snapshot")
    lines.append("")
    _append_snapshot_table(lines, "Finance, Ledger & Payables", finance_rows)
    _append_snapshot_table(lines, "Supply Chain", supply_rows)
    _append_snapshot_table(lines, "Healthcare Capacity", capacity_rows)
    _append_snapshot_table(lines, "Procurement", procurement_rows)
    _append_snapshot_table(lines, "Data Quality & Reconciliation", dq_rows)

    # --- Per-account finance table --------------------------------------
    lines.append("## Budget, Ledger & Payables by Account Code")
    lines.append("")
    lines.append(
        "| Account | Revised (Rs. M) | Cash Releases (Rs. M) | Cash/Revised (%) "
        "| Ledger Releases (Rs. M) | Committed (Rs. M) | Actual Expenditure (Rs. M) "
        "| Uncommitted (Rs. M) | Payable Exposure (Rs. M) | Flags |"
    )
    lines.append(
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |"
    )
    by_account = budget["by_account"]
    account_fields = [
        ("revised_budget_pkr_million", "Revised (Rs. M)", 4, False, 1.0, ""),
        ("cash_releases_pkr_million", "Cash Releases (Rs. M)", 4, False, 1.0, ""),
        (
            "cash_release_to_revised_ratio",
            "Cash/Revised",
            2,
            False,
            100.0,
            "%",
        ),
        ("monthly_release_pkr_million", "Ledger Releases (Rs. M)", 4, False, 1.0, ""),
        ("committed_pkr_million", "Committed (Rs. M)", 4, False, 1.0, ""),
        (
            "actual_expenditure_pkr_million",
            "Actual Expenditure (Rs. M)",
            4,
            False,
            1.0,
            "",
        ),
        (
            "uncommitted_release_pkr_million",
            "Uncommitted (Rs. M)",
            4,
            False,
            1.0,
            "",
        ),
        (
            "payable_exposure_pkr_million",
            "Payable Exposure (Rs. M)",
            4,
            False,
            1.0,
            "",
        ),
    ]
    for account, acct_data in by_account.items():
        cells = [account]
        for field, label, decimals, comma, scale, suffix in account_fields:
            display = reg.num(
                BUDGET_KEY,
                f"by_account.{account}.{field}",
                f"{account} {label}",
                decimals=decimals,
                comma=comma,
                scale=scale,
                suffix=suffix,
                headline=False,
            )
            cells.append(display)
        flags_text = ", ".join(acct_data.get("flags", [])) or "OK"
        cells.append(flags_text)
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")

    # --- Supply-chain top at-risk SKUs ----------------------------------
    lines.append("## Supply-Chain Top At-Risk SKUs")
    lines.append("")
    lines.append(
        "| Rank | SKU | Item | Category | Stock | Reorder Point | Shortfall (%) "
        "| Lead Days | Total Qty Ordered | Movement Value (PKR) |"
    )
    lines.append(
        "| ---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    top_skus = ops["supply_chain"]["top_at_risk_skus"]
    for i, item in enumerate(top_skus):
        sku_id = str(item["sku"])
        prefix = f"supply_chain.top_at_risk_skus.{i}"
        stock = reg.num(
            OPS_KEY,
            f"{prefix}.stock_on_hand",
            f"Stock on hand — {sku_id}",
            decimals=0,
        )
        rop = reg.num(
            OPS_KEY,
            f"{prefix}.reorder_point",
            f"Reorder point — {sku_id}",
            decimals=0,
        )
        shortfall_raw = item.get("reorder_shortfall_pct")
        if shortfall_raw is None:
            shortfall = "—"
        else:
            shortfall = reg.num(
                OPS_KEY,
                f"{prefix}.reorder_shortfall_pct",
                f"Reorder shortfall % — {sku_id}",
                decimals=2,
                suffix="%",
            )
        lead = reg.num(
            OPS_KEY,
            f"{prefix}.lead_time_days",
            f"Lead time days — {sku_id}",
            decimals=0,
        )
        qty = reg.num(
            OPS_KEY,
            f"{prefix}.total_qty_ordered",
            f"Total qty ordered — {sku_id}",
            decimals=0,
            comma=True,
        )
        value = reg.num(
            OPS_KEY,
            f"{prefix}.total_value_pkr",
            f"Movement value — {sku_id}",
            decimals=2,
            comma=True,
        )
        lines.append(
            f"| {i + 1} | {sku_id} | {item['item_name']} | {item['category']} "
            f"| {stock} | {rop} | {shortfall} | {lead} | {qty} | {value} |"
        )
    lines.append("")

    # --- Capacity callouts ----------------------------------------------
    lines.append("## Capacity Callouts: Vehari & Mailsi")
    lines.append("")
    lines.append(
        "| Scope | Facilities | Visits | ICU Required | ICU Rate (%) "
        "| 30-Day Readmitted | Readmission Rate (%) | Total Beds | ICU Beds "
        "| Oxygen Units |"
    )
    lines.append(
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    callout_labels = {
        "vehari_district": "Vehari District",
        "mailsi_tehsil": "Mailsi Tehsil",
        "vehari_tehsil": "Vehari Tehsil",
    }
    for key, display_label in callout_labels.items():
        if key not in ops["capacity"]["callouts"]:
            continue
        prefix = f"capacity.callouts.{key}"
        facility_count = reg.num(
            OPS_KEY, f"{prefix}.facility_count", f"{display_label} facilities", decimals=0
        )
        visits = reg.num(
            OPS_KEY,
            f"{prefix}.visit_count",
            f"{display_label} visits",
            decimals=0,
            comma=True,
        )
        icu = reg.num(
            OPS_KEY,
            f"{prefix}.icu_required_count",
            f"{display_label} ICU required",
            decimals=0,
        )
        icu_rate = reg.num(
            OPS_KEY,
            f"{prefix}.icu_required_rate_pct",
            f"{display_label} ICU rate",
            decimals=2,
            suffix="%",
        )
        readm = reg.num(
            OPS_KEY,
            f"{prefix}.readmitted_30d_count",
            f"{display_label} readmitted 30d",
            decimals=0,
        )
        readm_rate = reg.num(
            OPS_KEY,
            f"{prefix}.readmission_rate_pct",
            f"{display_label} readmission rate",
            decimals=2,
            suffix="%",
        )
        beds = reg.num(
            OPS_KEY,
            f"{prefix}.total_beds",
            f"{display_label} total beds",
            decimals=0,
            comma=True,
        )
        icu_beds = reg.num(
            OPS_KEY,
            f"{prefix}.icu_beds",
            f"{display_label} ICU beds",
            decimals=0,
        )
        oxygen = reg.num(
            OPS_KEY,
            f"{prefix}.total_oxygen_units",
            f"{display_label} oxygen units",
            decimals=0,
            comma=True,
        )
        lines.append(
            f"| {display_label} | {facility_count} | {visits} | {icu} "
            f"| {icu_rate} | {readm} | {readm_rate} | {beds} | {icu_beds} "
            f"| {oxygen} |"
        )
    lines.append("")

    # --- Procurement lot table ------------------------------------------
    lines.append("## Procurement: Lot 1 & Lot 2 Bid Summary")
    lines.append("")
    lines.append(
        "| Lot | Bids | Responsive | Non-Responsive | Responsive (%) "
        "| Total Bid (Rs. M) | Responsive Bid (Rs. M) "
        "| Non-Responsive Bid (Rs. M) | Avg Technical Score | Knockdown Pass "
        "| Knockdown Fail |"
    )
    lines.append(
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    lots = ops["procurement"]["by_lot"]
    for i, lot in enumerate(lots):
        lot_name = str(lot["lot"])
        prefix = f"procurement.by_lot.{i}"
        bids = reg.num(
            OPS_KEY, f"{prefix}.bid_count", f"{lot_name} bids", decimals=0
        )
        responsive = reg.num(
            OPS_KEY,
            f"{prefix}.responsive_count",
            f"{lot_name} responsive bids",
            decimals=0,
        )
        non_responsive = reg.num(
            OPS_KEY,
            f"{prefix}.non_responsive_count",
            f"{lot_name} non-responsive bids",
            decimals=0,
        )
        responsive_rate = reg.num(
            OPS_KEY,
            f"{prefix}.responsive_rate_pct",
            f"{lot_name} responsive rate",
            decimals=2,
            suffix="%",
        )
        total_value = reg.num(
            OPS_KEY,
            f"{prefix}.total_bid_value_pkr_million",
            f"{lot_name} total bid value",
            decimals=2,
            comma=True,
        )
        resp_value = reg.num(
            OPS_KEY,
            f"{prefix}.responsive_bid_value_pkr_million",
            f"{lot_name} responsive bid value",
            decimals=2,
            comma=True,
        )
        nonresp_value = reg.num(
            OPS_KEY,
            f"{prefix}.non_responsive_bid_value_pkr_million",
            f"{lot_name} non-responsive bid value",
            decimals=2,
            comma=True,
        )
        avg_score = reg.num(
            OPS_KEY,
            f"{prefix}.avg_technical_score",
            f"{lot_name} average technical score",
            decimals=2,
        )
        kd_pass = reg.num(
            OPS_KEY,
            f"{prefix}.knockdown_pass_count",
            f"{lot_name} knockdown pass",
            decimals=0,
        )
        kd_fail = reg.num(
            OPS_KEY,
            f"{prefix}.knockdown_fail_count",
            f"{lot_name} knockdown fail",
            decimals=0,
        )
        lines.append(
            f"| {lot_name} | {bids} | {responsive} | {non_responsive} "
            f"| {responsive_rate} | {total_value} | {resp_value} "
            f"| {nonresp_value} | {avg_score} | {kd_pass} | {kd_fail} |"
        )
    lines.append("")

    # --- Flags & reconciliation -----------------------------------------
    lines.append("## Account Flags & Reconciliation")
    lines.append("")
    flags = budget["flags"]
    lines.append(
        "- Release-lag accounts: "
        + (", ".join(flags.get("release_lag_accounts", [])) or "none")
    )
    lines.append(
        "- Commitment-overrun accounts: "
        + (", ".join(flags.get("commitment_overrun_accounts", [])) or "none")
    )
    lines.append(
        "- Payable-exposure accounts: "
        + (", ".join(flags.get("payable_exposure_accounts", [])) or "none")
    )
    tolerance_display = next(
        f["formatted_value"]
        for f in reg.figures
        if not f["derived"] and f["json_path"] == "tolerance_pkr_million"
    )
    lines.append(
        f"- Foreign-key integrity: {'PASS' if ops['data_quality']['all_fk_match_master'] else 'FAIL'} "
        f"({fk_orphans} orphan rows against `data/master/` allow-lists)."
    )
    lines.append(
        f"- Budget reconciliation: {'PASS' if budget_all_passed else 'FAIL'} "
        f"({budget_checks_passed}/{budget_checks_total} checks passed; "
        f"tolerance ±{tolerance_display} Rs. M)."
    )
    lines.append(
        f"- Ops analytics reconciliation: {'PASS' if ops_all_passed else 'FAIL'} "
        f"({ops_checks_passed}/{ops_checks_total} checks passed)."
    )
    lines.append(
        "- Every numeric headline figure in this summary is read directly from "
        "the audited JSON reports and listed in the verification register below; "
        "full-cell traceability is in `executive_summary_verification.json`."
    )
    lines.append("")

    # --- Hand-off & fixture separation ----------------------------------
    lines.append("## Hand-Off & Fixture Separation")
    lines.append("")
    lines.append(
        "- Audited records remain in schema-locked `data/clean/` canonical CSVs "
        "with master allow-lists in `data/master/`."
    )
    lines.append(
        "- Synthetic fixtures are generated only in temporary pytest directories "
        "at test runtime and are never written into `data/clean/`; the hand-off "
        "bundle isolates them under `synthetic_fixtures/`."
    )
    lines.append(
        "- `scripts/build_handoff_bundle.py` creates "
        "`reports/medifund_handoff_bundle.zip` with a SHA-256 `MANIFEST.json` "
        "classifying every bundled file as audited data, derived report, "
        "pipeline code, test code, or synthetic-fixture documentation."
    )
    lines.append("")

    # --- Figure verification register -----------------------------------
    lines.append("## Figure Verification Register (Headline Figures)")
    lines.append("")
    lines.append(
        "| ID | Metric | Value | Source Report | JSON Path | Status |"
    )
    lines.append("| :--- | :--- | ---: | :--- | :--- | :---: |")
    for fig in reg.figures:
        if not fig["headline"]:
            continue
        path_text = fig["json_path"]
        if fig.get("derived"):
            path_text = f"{path_text} ({fig['derivation']['kind']})"
        lines.append(
            f"| `{fig['id']}` | {fig['label']} | {fig['formatted_value']} "
            f"| `{fig['source_report']}` | `{path_text}` | {fig['verification']} |"
        )
    lines.append("")

    markdown = "\n".join(lines)

    # --- Self-verification ----------------------------------------------
    figure_errors = verify_figures(reg.figures, report_data)
    for fig in reg.figures:
        if fig["verification"] != "PASS":
            figure_errors.append(f"{fig['id']}: verification status not PASS")
    if figure_errors:
        raise RuntimeError(
            "Executive summary figure verification failed: "
            + "; ".join(figure_errors)
        )
    for fig in reg.figures:
        if fig["formatted_value"] not in markdown:
            raise RuntimeError(
                f"Registered figure {fig['id']} display "
                f"{fig['formatted_value']!r} missing from summary markdown"
            )

    budget_checks = budget["reconciliation"]["checks"]
    ops_checks = ops["reconciliation"]["checks"]
    sources = {
        "budget_audit": {
            "path": str(budget_path),
            "generated_at": budget.get("generated_at"),
            "units": budget.get("units"),
            "budget_years": budget.get("budget_years"),
            "reconciliation_all_passed": budget_all_passed,
            "checks_total": len(budget_checks),
            "checks_passed": sum(
                1 for c in budget_checks if c.get("status") == "PASS"
            ),
            "failed_checks": budget["reconciliation"].get("failed_checks", []),
            "tolerance_pkr_million": budget.get("tolerance_pkr_million"),
        },
        "ops_analytics": {
            "path": str(ops_path),
            "generated_at": ops.get("generated_at"),
            "reconciliation_all_passed": ops_all_passed,
            "checks_total": len(ops_checks),
            "checks_passed": sum(
                1 for c in ops_checks if c.get("status") == "PASS"
            ),
            "failed_checks": ops["reconciliation"].get("failed_checks", []),
            "all_fk_match_master": bool(
                ops["data_quality"].get("all_fk_match_master")
            ),
            "all_data_quality_checks_passed": bool(
                ops["data_quality"].get("all_checks_passed")
            ),
        },
    }

    verification: dict[str, Any] = {
        "generated_at": generated_at,
        "summary_markdown": "executive_summary.md",
        "summary_docx": "executive_summary.docx" if write_docx else None,
        "sources": sources,
        "headline_figure_ids": list(reg.headline_ids),
        "total_figures": len(reg.figures),
        "headline_figures_count": len(reg.headline_ids),
        "verified_figures": sum(
            1 for f in reg.figures if f["verification"] == "PASS"
        ),
        "all_figures_verified": all(
            f["verification"] == "PASS" for f in reg.figures
        ),
        "figures": reg.figures,
        "checks": {
            "all_figures_traceable": not figure_errors,
            "budget_reconciliation_passed": budget_all_passed,
            "ops_reconciliation_passed": ops_all_passed,
            "all_fk_match_master": bool(
                ops["data_quality"].get("all_fk_match_master")
            ),
            "docx_generated": bool(write_docx),
        },
    }
    return markdown, verification

def _clean_inline(text: str) -> str:
    return text.replace("**", "").replace("`", "").strip()


def _docx_paragraph(
    text: str,
    *,
    style: str | None = None,
    bold: bool = False,
    size_half_points: int | None = None,
) -> str:
    ppr = ""
    if style:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
    rpr_parts: list[str] = []
    if bold:
        rpr_parts.append("<w:b/>")
    if size_half_points:
        rpr_parts.append(f'<w:sz w:val="{size_half_points}"/>')
        rpr_parts.append(f'<w:szCs w:val="{size_half_points}"/>')
    rpr = f"<w:rPr>{''.join(rpr_parts)}</w:rPr>" if rpr_parts else ""
    escaped = escape(text)
    return (
        f"<w:p>{ppr}<w:r>{rpr}"
        f'<w:t xml:space="preserve">{escaped}</w:t></w:r></w:p>'
    )


def _docx_table(rows: list[list[str]]) -> str:
    borders = "".join(
        f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="999999"/>'
        for side in ("top", "left", "bottom", "right", "insideH", "insideV")
    )
    parts = [
        "<w:tbl><w:tblPr>"
        '<w:tblStyle w:val="TableGrid"/>'
        '<w:tblW w:w="0" w:type="auto"/>'
        f"<w:tblBorders>{borders}</w:tblBorders>"
        "</w:tblPr>"
    ]
    for row_idx, row in enumerate(rows):
        parts.append("<w:tr>")
        for cell in row:
            parts.append(
                "<w:tc><w:tcPr>"
                '<w:tcW w:w="0" w:type="auto"/>'
                "</w:tcPr>"
                + _docx_paragraph(
                    cell,
                    bold=(row_idx == 0),
                    size_half_points=18,
                )
                + "</w:tc>"
            )
        parts.append("</w:tr>")
    parts.append("</w:tbl>")
    return "".join(parts)


def _markdown_to_docx_body(markdown_text: str) -> list[str]:
    body: list[str] = []
    lines = markdown_text.splitlines()
    i = 0
    while i < len(lines):
        raw_line = lines[i].rstrip()
        stripped = raw_line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("|"):
            table_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            rows: list[list[str]] = []
            for row_idx, row_line in enumerate(table_lines):
                cells = [
                    _clean_inline(c)
                    for c in row_line.strip("|").split("|")
                ]
                if row_idx == 1 and cells and all(
                    re.fullmatch(r":?-{2,}:?", c.replace(" ", ""))
                    for c in cells
                ):
                    continue
                rows.append(cells)
            if rows:
                body.append(_docx_table(rows))
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            title_text = _clean_inline(heading.group(2))
            style = f"Heading{level}"
            size = {1: 36, 2: 28, 3: 24}[level]
            body.append(
                _docx_paragraph(
                    title_text,
                    style=style,
                    bold=True,
                    size_half_points=size,
                )
            )
        elif stripped.startswith("- "):
            body.append(
                _docx_paragraph(
                    "• " + _clean_inline(stripped[2:]),
                    size_half_points=20,
                )
            )
        else:
            body.append(
                _docx_paragraph(_clean_inline(stripped), size_half_points=20)
            )
        i += 1
    return body


def build_docx(markdown_text: str, docx_path: Path) -> Path:
    """Write a minimal valid DOCX rendering of the executive summary."""
    docx_path = Path(docx_path)
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body_xml = "".join(_markdown_to_docx_body(markdown_text))
    sect_pr = (
        "<w:sectPr>"
        '<w:pgSz w:w="12240" w:h="15840"/>'
        '<w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" '
        'w:header="720" w:footer="720" w:gutter="0"/>'
        "</w:sectPr>"
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<w:document xmlns:w="{w_ns}"><w:body>'
        f"{body_xml}{sect_pr}</w:body></w:document>"
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.'
        'wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.'
        'wordprocessingml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.'
        'extended-properties+xml"/>'
        "</Types>"
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '<Relationship Id="rId2" '
        'Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
        'Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" '
        'Target="docProps/app.xml"/>'
        "</Relationships>"
    )

    document_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        "</Relationships>"
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<w:styles xmlns:w="{w_ns}">'
        "<w:docDefaults><w:rPrDefault><w:rPr>"
        '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
        '<w:sz w:val="20"/><w:szCs w:val="20"/>'
        "</w:rPr></w:rPrDefault></w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1">'
        '<w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
        '<w:pPr><w:outlineLvl w:val="0"/></w:pPr>'
        '<w:rPr><w:b/><w:sz w:val="36"/><w:szCs w:val="36"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading2">'
        '<w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>'
        '<w:pPr><w:outlineLvl w:val="1"/></w:pPr>'
        '<w:rPr><w:b/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading3">'
        '<w:name w:val="heading 3"/><w:basedOn w:val="Normal"/>'
        '<w:pPr><w:outlineLvl w:val="2"/></w:pPr>'
        '<w:rPr><w:b/><w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr></w:style>'
        "</w:styles>"
    )

    core_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:title>MEDIFUND AI — Executive Summary</dc:title>"
        "<dc:creator>MEDIFUND AI</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now_utc}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now_utc}</dcterms:modified>'
        "</cp:coreProperties>"
    )
    app_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>MEDIFUND AI Executive Summary Generator</Application>"
        "</Properties>"
    )

    with zipfile.ZipFile(docx_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/_rels/document.xml.rels", document_rels_xml)
        zf.writestr("word/styles.xml", styles_xml)
        zf.writestr("docProps/core.xml", core_xml)
        zf.writestr("docProps/app.xml", app_xml)
    return docx_path


def generate_reports(
    reports_dir: Path | str = DEFAULT_REPORTS_DIR,
    *,
    budget_json: Path | str | None = None,
    ops_json: Path | str | None = None,
    out_dir: Path | str | None = None,
    write_docx: bool = True,
) -> dict[str, Any]:
    reports_dir = Path(reports_dir)
    budget_path = (
        Path(budget_json)
        if budget_json is not None
        else reports_dir / "budget_audit.json"
    )
    ops_path = (
        Path(ops_json)
        if ops_json is not None
        else reports_dir / "ops_analytics.json"
    )
    output_dir = Path(out_dir) if out_dir is not None else reports_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    if not budget_path.is_file():
        raise FileNotFoundError(f"Missing budget audit JSON: {budget_path}")
    if not ops_path.is_file():
        raise FileNotFoundError(f"Missing ops analytics JSON: {ops_path}")

    budget = json.loads(budget_path.read_text(encoding="utf-8"))
    ops = json.loads(ops_path.read_text(encoding="utf-8"))
    markdown, verification = build_summary(
        budget,
        ops,
        budget_path=budget_path,
        ops_path=ops_path,
        write_docx=write_docx,
    )

    md_path = output_dir / "executive_summary.md"
    verification_path = output_dir / "executive_summary_verification.json"
    docx_path = output_dir / "executive_summary.docx" if write_docx else None

    md_path.write_text(markdown, encoding="utf-8")
    if write_docx and docx_path is not None:
        build_docx(markdown, docx_path)
    verification_path.write_text(
        json.dumps(verification, indent=2), encoding="utf-8"
    )
    return {
        "markdown_path": md_path,
        "verification_path": verification_path,
        "docx_path": docx_path,
        "verification": verification,
        "markdown": markdown,
    }


def print_summary(result: dict[str, Any]) -> None:
    verification = result["verification"]
    sources = verification["sources"]
    print("=" * 108)
    print("MEDIFUND AI — Milestone 5 Executive Summary Generation")
    print("=" * 108)
    print(
        f"Figures registered: {verification['total_figures']} | "
        f"headline: {verification['headline_figures_count']} | "
        f"verified: {verification['verified_figures']}/{verification['total_figures']} | "
        f"all_figures_verified={verification['all_figures_verified']}"
    )
    print(
        f"Budget source: {sources['budget_audit']['path']} | "
        f"reconciliation PASS={sources['budget_audit']['reconciliation_all_passed']} "
        f"({sources['budget_audit']['checks_passed']}/"
        f"{sources['budget_audit']['checks_total']} checks)"
    )
    print(
        f"Ops source: {sources['ops_analytics']['path']} | "
        f"reconciliation PASS={sources['ops_analytics']['reconciliation_all_passed']} "
        f"({sources['ops_analytics']['checks_passed']}/"
        f"{sources['ops_analytics']['checks_total']} checks) | "
        f"all_fk_match_master={sources['ops_analytics']['all_fk_match_master']}"
    )
    print(f"Markdown: {result['markdown_path']}")
    print(f"Verification: {result['verification_path']}")
    print(f"DOCX: {result['docx_path'] or 'skipped'}")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Directory containing budget_audit.json and ops_analytics.json",
    )
    parser.add_argument(
        "--budget-json",
        type=Path,
        default=None,
        help="Optional explicit path to budget_audit.json",
    )
    parser.add_argument(
        "--ops-json",
        type=Path,
        default=None,
        help="Optional explicit path to ops_analytics.json",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (defaults to --reports-dir)",
    )
    parser.add_argument(
        "--no-docx",
        action="store_true",
        help="Skip optional DOCX generation",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    result = generate_reports(
        args.reports_dir,
        budget_json=args.budget_json,
        ops_json=args.ops_json,
        out_dir=args.out_dir,
        write_docx=not args.no_docx,
    )
    print_summary(result)
    verification = result["verification"]
    ok = (
        verification["all_figures_verified"]
        and verification["checks"]["all_figures_traceable"]
        and verification["checks"]["budget_reconciliation_passed"]
        and verification["checks"]["ops_reconciliation_passed"]
        and verification["checks"]["all_fk_match_master"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
