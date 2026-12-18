"""Shared data loading, formatting, and chart builders for the MEDIFUND AI dashboard.

The dashboard is a read-only presentation layer over the audited report
artifacts in ``reports/``.  Every number shown in the UI comes from
``budget_audit.json``, ``ops_analytics.json``, or
``executive_summary_verification.json``; loaders are cached by file mtime so
re-running the pipeline refreshes the dashboard without a server restart.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
REPORTS_DIR = ROOT / "reports"

REPORT_FILES = {
    "budget_audit.json": "Budget audit report (JSON)",
    "budget_audit.md": "Budget audit report (Markdown)",
    "ops_analytics.json": "Ops analytics report (JSON)",
    "ops_analytics.md": "Ops analytics report (Markdown)",
    "executive_summary.md": "Executive summary (Markdown)",
    "executive_summary.docx": "Executive summary (Word)",
    "executive_summary_verification.json": "Figure verification register (JSON)",
    "medifund_handoff_bundle.zip": "Clean hand-off bundle (ZIP)",
}

MIME_TYPES = {
    ".json": "application/json",
    ".md": "text/markdown",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".zip": "application/zip",
    ".csv": "text/csv",
}


def report_path(name: str) -> Path:
    """Return the path to a report file, raising a friendly error if missing."""
    path = REPORTS_DIR / name
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing report file {path}. Run the pipeline scripts first: "
            "verify_datasets.py, audit_budget.py, ops_analytics.py, "
            "generate_executive_summary.py, build_handoff_bundle.py."
        )
    return path


def report_available(name: str) -> bool:
    return (REPORTS_DIR / name).is_file()


@st.cache_data(show_spinner=False)
def _load_json_cached(name: str, mtime_ns: int) -> dict[str, Any]:
    return json.loads(report_path(name).read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def _load_bytes_cached(name: str, mtime_ns: int) -> bytes:
    return report_path(name).read_bytes()


@st.cache_data(show_spinner=False)
def _load_text_cached(name: str, mtime_ns: int) -> str:
    return report_path(name).read_text(encoding="utf-8")


def load_json_report(name: str) -> dict[str, Any]:
    path = report_path(name)
    return _load_json_cached(name, path.stat().st_mtime_ns)


def load_budget() -> dict[str, Any]:
    return load_json_report("budget_audit.json")


def load_ops() -> dict[str, Any]:
    return load_json_report("ops_analytics.json")


def load_verification() -> dict[str, Any]:
    return load_json_report("executive_summary_verification.json")


def load_report_bytes(name: str) -> bytes:
    path = report_path(name)
    return _load_bytes_cached(name, path.stat().st_mtime_ns)


def load_report_text(name: str) -> str:
    path = report_path(name)
    return _load_text_cached(name, path.stat().st_mtime_ns)


def mime_type_for(name: str) -> str:
    return MIME_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")


# ---------------------------------------------------------------------------
# Number formatting (always in the units reported by the audited JSON files)
# ---------------------------------------------------------------------------


def fmt_int(value: float | int) -> str:
    return f"{value:,.0f}"


def fmt_pkr_m(value: float, decimals: int = 2) -> str:
    return f"Rs. {value:,.{decimals}f}M"


def fmt_pkr(value: float) -> str:
    return f"PKR {value:,.0f}"


def fmt_pct(value: float, decimals: int = 2) -> str:
    return f"{value:,.{decimals}f}%"


def fmt_ratio_pct(value: float, decimals: int = 2) -> str:
    return f"{value * 100:,.{decimals}f}%"


# ---------------------------------------------------------------------------
# Apache ECharts option builders (data always in ``dataset.source``)
# ---------------------------------------------------------------------------


def _axes(
    category: str,
    values: Sequence[str],
    *,
    horizontal: bool,
    value_format: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if horizontal:
        return (
            {"type": "value", "axisLabel": {"formatter": value_format}},
            {"type": "category", "inverse": True},
        )
    return (
        {"type": "category", "axisLabel": {"interval": 0}},
        {"type": "value", "axisLabel": {"formatter": value_format}},
    )


def bar_option(
    df: pd.DataFrame,
    category: str,
    value: str,
    *,
    horizontal: bool = False,
    value_format: str = "%,.2f",
    series_name: str | None = None,
    show_labels: bool = False,
) -> dict[str, Any]:
    """Single-series bar chart over a dataframe."""
    if horizontal:
        encode = {"x": value, "y": category}
    else:
        encode = {"x": category, "y": value}
    series: dict[str, Any] = {
        "type": "bar",
        "name": series_name or value,
        "encode": encode,
    }
    if show_labels:
        series["label"] = {
            "show": True,
            "position": "right" if horizontal else "top",
            "formatter": value_format,
        }
    x_axis, y_axis = _axes(
        category, [value], horizontal=horizontal, value_format=value_format
    )
    return {
        "dataset": {"source": df},
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "shadow"},
            "valueFormatter": value_format,
        },
        "grid": {"containLabel": True},
        "xAxis": x_axis,
        "yAxis": y_axis,
        "series": [series],
    }


def multi_bar_option(
    df: pd.DataFrame,
    category: str,
    value_cols: Sequence[str],
    *,
    labels: Sequence[str] | None = None,
    horizontal: bool = False,
    value_format: str = "%,.2f",
    stacked: bool = False,
) -> dict[str, Any]:
    """Grouped or stacked multi-series bar chart."""
    display_labels = list(labels) if labels is not None else list(value_cols)
    series: list[dict[str, Any]] = []
    for col, label in zip(value_cols, display_labels):
        if horizontal:
            encode = {"x": col, "y": category}
        else:
            encode = {"x": category, "y": col}
        item: dict[str, Any] = {"type": "bar", "name": label, "encode": encode}
        if stacked:
            item["stack"] = "total"
        series.append(item)
    x_axis, y_axis = _axes(
        category,
        list(value_cols),
        horizontal=horizontal,
        value_format=value_format,
    )
    return {
        "dataset": {"source": df},
        "legend": {},
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "shadow"},
            "valueFormatter": value_format,
        },
        "grid": {"containLabel": True},
        "xAxis": x_axis,
        "yAxis": y_axis,
        "series": series,
    }


def donut_option(
    df: pd.DataFrame,
    name_col: str,
    value_col: str,
    *,
    value_format: str = "%,d",
) -> dict[str, Any]:
    """Donut chart for small categorical counts."""
    return {
        "dataset": {"source": df},
        "tooltip": {"trigger": "item", "valueFormatter": value_format},
        "legend": {"bottom": 0, "type": "scroll"},
        "series": [
            {
                "type": "pie",
                "radius": ["50%", "76%"],
                "center": ["50%", "44%"],
                "avoidLabelOverlap": True,
                "encode": {"itemName": name_col, "value": value_col},
                "label": {"formatter": "{b}: {c}"},
                "labelLine": {"length": 8, "length2": 8},
            }
        ],
    }


def horizontal_bar_height(row_count: int) -> int:
    """Height that keeps horizontal bar labels readable."""
    return max(220, 70 + 24 * max(row_count, 1))
