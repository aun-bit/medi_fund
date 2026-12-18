"""Milestone 5 tests: live mutations, audit trail, reset, and headless UI flows.

Covers required roadmap tests:
  - test_full_demo_flow_95_to_105_to_paid
  - test_ui_duplicate_invoice_shows_error
  - test_reset_restores_seed_state
Plus duplicate PO rejection, blank invoice acceptance, and headless render checks.
"""

from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.calculator import compute_budget_summary
from src.loader import load_data

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app.py"
DATA_DIR = ROOT / "data"

DEPT_FILTER_LABEL = "Department / Account Filter (All, Finance, Medicine, Procurement)"
INVOICE_LABEL = "Invoice ID (optional, unique if provided)"


def _run_app() -> AppTest:
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run()
    assert not at.exception
    return at


def _md(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def _text(at: AppTest, label: str):
    return next(w for w in at.text_input if w.label == label)


def _select(at: AppTest, label: str):
    return next(w for w in at.selectbox if w.label == label)


def _number(at: AppTest, label: str):
    return next(w for w in at.number_input if w.label == label)


def _button(at: AppTest, label_contains: str):
    return next(b for b in at.button if label_contains in b.label)


def _submit_po(
    at: AppTest,
    po_id: str,
    *,
    invoice_id: str = "",
    bill_status: str = "Open Order",
    account_code: str = "MED-001",
    order_value: float = 10.0,
    item_name: str = "Emergency Medicine Batch",
    vendor: str = "Alpha Pharma",
) -> float:
    _text(at, "PO ID (unique)").set_value(po_id)
    _text(at, "Item Name").set_value(item_name)
    _text(at, "Vendor").set_value(vendor)
    _text(at, INVOICE_LABEL).set_value(invoice_id)
    _select(at, "Account Code").select(account_code)
    _select(at, "Bill Status").select(bill_status)
    _number(at, "Order Value (Rs. Million)").set_value(order_value)
    t0 = time.perf_counter()
    _button(at, "Submit Open Order").click()
    at.run()
    return time.perf_counter() - t0


def _mark_paid(at: AppTest, po_id: str) -> float:
    _select(at, "Unpaid Bill PO ID").select(po_id)
    t0 = time.perf_counter()
    _button(at, "Mark as Paid").click()
    at.run()
    return time.perf_counter() - t0


def test_full_demo_flow_95_to_105_to_paid():
    at = _run_app()

    # Baseline: MED-001 at 95.0% exposure -> Orange.
    md_initial = _md(at)
    assert "95.00%" in md_initial
    assert "MED-001" in md_initial
    assert "Orange" in md_initial
    assert "Last Successful Update" in md_initial
    assert at.session_state["audit_log"] == []

    before_summary = compute_budget_summary(
        at.session_state["finance_df"], at.session_state["orders_df"]
    )
    med_before = before_summary.set_index("account_code").loc["MED-001"]
    assert med_before["Budget_Exposure"] == pytest.approx(95.0)
    assert med_before["Exposure_Pct"] == pytest.approx(95.0)
    assert med_before["Status"] == "Orange"

    # Step 1: add PO-104 (Open Order, Rs. 10.0M, MED-001) -> 105.0% Red.
    elapsed_add = _submit_po(at, "PO-104", order_value=10.0)
    assert elapsed_add < 5.0
    assert not at.exception
    orders_after_add = at.session_state["orders_df"]
    assert len(orders_after_add) == 10
    assert (orders_after_add["po_id"] == "PO-104").any()

    after_add_summary = compute_budget_summary(
        at.session_state["finance_df"], orders_after_add
    )
    med_after_add = after_add_summary.set_index("account_code").loc["MED-001"]
    assert med_after_add["Budget_Exposure"] == pytest.approx(105.0)
    assert med_after_add["Exposure_Pct"] == pytest.approx(105.0)
    assert med_after_add["Status"] == "Red"

    md_add = _md(at)
    assert "105.00%" in md_add
    assert "RED" in md_add
    assert "Rs. 5.00M" in md_add
    assert "ADD_PO" in md_add
    assert "PO-104" in md_add
    assert "ACCEPTED" in md_add

    audit_after_add = at.session_state["audit_log"]
    assert any(
        entry["action_type"] == "ADD_PO"
        and entry["reference_id"] == "PO-104"
        and entry["status"] == "ACCEPTED"
        for entry in audit_after_add
    )

    # Step 2: mark PO-102 (Unpaid Bill, Rs. 20.0M) as Paid -> exposure stays 105.
    elapsed_pay = _mark_paid(at, "PO-102")
    assert elapsed_pay < 5.0
    assert not at.exception
    orders_after_paid = at.session_state["orders_df"]
    po102 = orders_after_paid.set_index("po_id").loc["PO-102"]
    assert po102["bill_status"] == "Paid"
    assert po102["paid_amount_pkr"] == pytest.approx(po102["order_value_pkr"])
    assert po102["paid_amount_pkr"] == pytest.approx(20.0)

    after_paid_summary = compute_budget_summary(
        at.session_state["finance_df"], orders_after_paid
    )
    med_after_paid = after_paid_summary.set_index("account_code").loc["MED-001"]
    assert med_after_paid["Paid"] == pytest.approx(80.0)
    assert med_after_paid["Unpaid_Bills"] == pytest.approx(0.0)
    assert med_after_paid["Open_Orders"] == pytest.approx(25.0)
    assert med_after_paid["Budget_Exposure"] == pytest.approx(
        med_after_add["Budget_Exposure"]
    )
    assert med_after_paid["Budget_Exposure"] == pytest.approx(105.0)
    assert med_after_paid["Exposure_Pct"] == pytest.approx(105.0)
    assert med_after_paid["Status"] == "Red"

    audit_after_paid = at.session_state["audit_log"]
    assert any(
        entry["action_type"] == "MARK_PAID"
        and entry["reference_id"] == "PO-102"
        and entry["status"] == "ACCEPTED"
        for entry in audit_after_paid
    )
    md_paid = _md(at)
    assert "MARK_PAID" in md_paid
    assert "PO-102" in md_paid
    assert "105.00%" in md_paid
    assert at.session_state["last_updated_at"]


def test_ui_duplicate_invoice_shows_error():
    at = _run_app()
    initial_count = len(at.session_state["orders_df"])

    # INV-501 already belongs to PO-101; submitting it again must be rejected.
    elapsed = _submit_po(
        at,
        "PO-777",
        invoice_id="INV-501",
        order_value=5.0,
    )
    assert elapsed < 5.0
    assert not at.exception
    assert len(at.error) >= 1
    error_text = " ".join(e.value for e in at.error)
    assert "duplicate non-empty invoice_id" in error_text
    assert "INV-501" in error_text

    # Rejected mutation must not change orders or create a duplicate row.
    assert len(at.session_state["orders_df"]) == initial_count

    audit = at.session_state["audit_log"]
    assert len(audit) == 1
    entry = audit[0]
    assert entry["action_type"] == "ADD_PO"
    assert entry["reference_id"] == "PO-777"
    assert entry["status"] == "REJECTED"
    assert "INV-501" in entry["notes"]
    assert "duplicate" in entry["notes"].lower()

    md = _md(at)
    assert "Decision & Validation Audit Log" in md
    assert "REJECTED" in md
    assert "PO-777" in md
    assert "INV-501" in md


def test_ui_duplicate_po_id_rejected_and_audited():
    at = _run_app()

    _submit_po(at, "PO-101", invoice_id="", order_value=5.0)
    assert not at.exception
    assert len(at.error) >= 1
    error_text = " ".join(e.value for e in at.error)
    assert "duplicate po_id" in error_text
    assert "PO-101" in error_text
    assert len(at.session_state["orders_df"]) == 9

    entry = at.session_state["audit_log"][-1]
    assert entry["action_type"] == "ADD_PO"
    assert entry["reference_id"] == "PO-101"
    assert entry["status"] == "REJECTED"
    assert "duplicate" in entry["notes"].lower()


def test_ui_multiple_blank_invoices_allowed():
    at = _run_app()

    _submit_po(at, "PO-801", invoice_id="", order_value=1.0)
    assert not at.exception
    _submit_po(at, "PO-802", invoice_id="", order_value=2.0)
    assert not at.exception
    assert not at.error

    orders = at.session_state["orders_df"]
    assert len(orders) == 11
    assert {"PO-801", "PO-802"}.issubset(set(orders["po_id"]))
    accepted = [
        entry
        for entry in at.session_state["audit_log"]
        if entry["action_type"] == "ADD_PO" and entry["status"] == "ACCEPTED"
    ]
    assert [entry["reference_id"] for entry in accepted] == ["PO-801", "PO-802"]


def test_reset_restores_seed_state():
    at = _run_app()
    seed_finance, seed_orders, seed_stock = load_data(DATA_DIR)

    # Apply a department/search filter before mutating; reset should clear it.
    _select(at, DEPT_FILTER_LABEL).select("MED-001").run()
    _text(at, "Search Purchase Orders").set_value("PO-102").run()
    assert not at.exception

    # Mutate twice, then create a rejection entry as well.
    _submit_po(at, "PO-104", order_value=10.0)
    assert not at.exception
    _mark_paid(at, "PO-102")
    assert not at.exception
    _submit_po(at, "PO-777", invoice_id="INV-501", order_value=5.0)
    assert not at.exception

    assert len(at.session_state["orders_df"]) == 10
    assert len(at.session_state["audit_log"]) == 3
    assert any(
        entry["status"] == "REJECTED" for entry in at.session_state["audit_log"]
    )

    t0 = time.perf_counter()
    _button(at, "Reset to Seed Data").click()
    at.run()
    assert time.perf_counter() - t0 < 5.0
    assert not at.exception

    pd.testing.assert_frame_equal(at.session_state["finance_df"], seed_finance)
    pd.testing.assert_frame_equal(at.session_state["orders_df"], seed_orders)
    pd.testing.assert_frame_equal(at.session_state["stock_df"], seed_stock)
    assert at.session_state["audit_log"] == []

    md = _md(at)
    assert "No decisions or validation events recorded" in md
    assert "95.00%" in md
    assert "PO-104" not in md
    assert "PO-777" not in md
    assert _select(at, DEPT_FILTER_LABEL).value == "All"
    assert _text(at, "Search Purchase Orders").value == ""


def test_headless_ui_renders_without_errors():
    at = _run_app()
    md = _md(at)

    assert not at.exception
    assert not at.error
    assert "Decision & Validation Audit Log" in md
    assert "No decisions or validation events recorded" in md
    for account in ("MED-001", "MED-002", "EMG-003"):
        assert account in md
    assert "Finance" in md and "Medicine" in md and "Procurement" in md
    assert "Rs. Million" in md and "Rs. M" in md
    assert "100%" in md and "threshold" in md.lower()
    assert len(at.get("vega_lite_chart")) == 2
    assert len(at.get("download_button")) == 2


def test_rendered_markdown_has_no_literal_html_tags():
    """Custom HTML must render as markup, never as visible literal tags."""
    at = _run_app()
    assert not at.exception
    visible_text = []
    for element in at.markdown:
        source = element.value
        # HTML blocks must be flush-left; 4+ leading spaces render as code.
        for line in source.splitlines():
            assert not re.match(r"^[ \t]{4,}<(?:div|span)\b", line), (
                f"Indented HTML would render literally: {line!r}"
            )
        # AppTest stores raw Markdown/HTML source, so strip valid tags and
        # inspect visible text for escaped or literal tags.
        visible = html.unescape(re.sub(r"<[^>]+>", "", source))
        visible_text.append(visible)
    rendered = "\n".join(visible_text)
    assert "<div class=" not in rendered
    assert "<span class=" not in rendered


def test_chart_specs_avoid_invalid_scale_bindings_and_dotted_fields():
    """Altair specs must not bind nominal scales or use dotted field names."""
    at = _run_app()
    charts = at.get("vega_lite_chart")
    assert len(charts) == 2
    specs = [json.loads(chart.proto.spec) for chart in charts]
    for spec in specs:
        assert "params" not in spec
        assert "bind" not in json.dumps(spec)
    commitment_spec = json.dumps(specs[1])
    assert "Amount_Rs_M" in commitment_spec
    assert "Amount (Rs. M)" not in commitment_spec
