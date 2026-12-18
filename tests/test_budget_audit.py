"""Milestone 3 tests: budget, ledger & payables reconciliation."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
CLEAN_DIR = ROOT / "data" / "clean"

sys.path.insert(0, str(SCRIPTS_DIR))
import audit_budget  # noqa: E402


@pytest.fixture(scope="module")
def audit_result(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out_dir = tmp_path_factory.mktemp("budget_audit")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "audit_budget.py"),
            "--clean-dir",
            str(CLEAN_DIR),
            "--out-dir",
            str(out_dir),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    json_path = out_dir / "budget_audit.json"
    md_path = out_dir / "budget_audit.md"
    assert json_path.is_file()
    assert md_path.is_file()
    return {
        "audit": json.loads(json_path.read_text(encoding="utf-8")),
        "markdown": md_path.read_text(encoding="utf-8"),
        "stdout": result.stdout,
        "out_dir": out_dir,
    }


@pytest.fixture(scope="module")
def direct_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    br = pd.read_csv(CLEAN_DIR / "budget_releases.csv")
    ml = pd.read_csv(CLEAN_DIR / "monthly_budget_ledger.csv")
    po = pd.read_csv(CLEAN_DIR / "purchase_orders_invoices.csv")
    return br, ml, po


def test_cli_outputs_json_and_markdown(audit_result: dict) -> None:
    audit = audit_result["audit"]
    assert audit["units"] == "PKR millions (Rs. Million)"
    assert audit["budget_years"] == ["2026-27"]
    assert audit["row_counts"] == {
        "budget_releases": 50,
        "monthly_budget_ledger": 300,
        "purchase_orders_invoices": 200,
    }
    assert audit["duplicate_key_rows"] == {
        "budget_releases": 0,
        "monthly_budget_ledger": 0,
        "purchase_orders_invoices": 0,
    }
    assert set(audit["by_account"]) == {"A03927", "A03305", "A03942"}
    assert audit["reconciliation"]["all_passed"] is True
    assert audit["reconciliation"]["failed_checks"] == []
    assert audit["reconciliation"]["tolerance_pkr_million"] == 0.01
    assert audit_result["markdown"].strip()
    assert "Overall reconciliation: PASS" in audit_result["markdown"]


def test_account_and_total_sums_match_direct_pandas(
    audit_result: dict,
    direct_frames: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
) -> None:
    audit = audit_result["audit"]
    br, ml, po = direct_frames

    for account in ["A03927", "A03305", "A03942"]:
        acct = audit["by_account"][account]
        br_a = br[br["account_code"] == account]
        ml_a = ml[ml["account_code"] == account]
        po_a = po[po["account_code"] == account]

        assert acct["approved_budget_pkr_million"] == pytest.approx(
            br_a["approved_budget_pkr_million"].sum(), abs=1e-2
        )
        assert acct["revised_budget_pkr_million"] == pytest.approx(
            br_a["revised_budget_pkr_million"].sum(), abs=1e-2
        )
        assert acct["cash_releases_pkr_million"] == pytest.approx(
            br_a["cash_releases_pkr_million"].sum(), abs=1e-2
        )
        assert acct["monthly_release_pkr_million"] == pytest.approx(
            ml_a["monthly_release_pkr_million"].sum(), abs=1e-2
        )
        assert acct["committed_pkr_million"] == pytest.approx(
            ml_a["committed_pkr_million"].sum(), abs=1e-2
        )
        assert acct["actual_expenditure_pkr_million"] == pytest.approx(
            ml_a["actual_expenditure_pkr_million"].sum(), abs=1e-2
        )
        assert acct["uncommitted_release_pkr_million"] == pytest.approx(
            ml_a["uncommitted_release_pkr_million"].sum(), abs=1e-2
        )
        assert acct["po_value_pkr_million"] == pytest.approx(
            po_a["po_value_pkr_million"].sum(), abs=1e-2
        )
        assert acct["paid_pkr_million"] == pytest.approx(
            po_a["paid_pkr_million"].sum(), abs=1e-2
        )
        assert acct["payable_exposure_pkr_million"] == pytest.approx(
            po_a["payable_balance_pkr_million"].sum(), abs=1e-2
        )

    totals = audit["totals"]
    assert totals["approved_budget_pkr_million"] == pytest.approx(
        br["approved_budget_pkr_million"].sum(), abs=1e-2
    )
    assert totals["revised_budget_pkr_million"] == pytest.approx(
        br["revised_budget_pkr_million"].sum(), abs=1e-2
    )
    assert totals["cash_releases_pkr_million"] == pytest.approx(
        br["cash_releases_pkr_million"].sum(), abs=1e-2
    )
    assert totals["monthly_release_pkr_million"] == pytest.approx(
        ml["monthly_release_pkr_million"].sum(), abs=1e-2
    )
    assert totals["committed_pkr_million"] == pytest.approx(
        ml["committed_pkr_million"].sum(), abs=1e-2
    )
    assert totals["actual_expenditure_pkr_million"] == pytest.approx(
        ml["actual_expenditure_pkr_million"].sum(), abs=1e-2
    )
    assert totals["uncommitted_release_pkr_million"] == pytest.approx(
        ml["uncommitted_release_pkr_million"].sum(), abs=1e-2
    )
    assert totals["po_value_pkr_million"] == pytest.approx(
        po["po_value_pkr_million"].sum(), abs=1e-2
    )
    assert totals["paid_pkr_million"] == pytest.approx(
        po["paid_pkr_million"].sum(), abs=1e-2
    )
    assert totals["payable_exposure_pkr_million"] == pytest.approx(
        po["payable_balance_pkr_million"].sum(), abs=1e-2
    )


def test_flags_match_direct_calculations(
    audit_result: dict,
    direct_frames: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
) -> None:
    audit = audit_result["audit"]
    br, ml, po = direct_frames
    tolerance = audit["tolerance_pkr_million"]

    for account in ["A03927", "A03305", "A03942"]:
        acct = audit["by_account"][account]
        br_a = br[br["account_code"] == account]
        ml_a = ml[ml["account_code"] == account]
        po_a = po[po["account_code"] == account]

        revised = br_a["revised_budget_pkr_million"].sum()
        cash = br_a["cash_releases_pkr_million"].sum()
        ratio = cash / revised if revised > 0 else None
        assert acct["cash_release_to_revised_ratio"] == pytest.approx(
            ratio, abs=1e-4
        )
        assert acct["release_lag_flag"] is bool(ratio is not None and ratio < 1.0)
        assert acct["release_lag_pkr_million"] == pytest.approx(
            revised - cash, abs=1e-2
        )
        assert acct["ledger_release_reconciles"] is bool(
            abs(ml_a["monthly_release_pkr_million"].sum() - cash) <= tolerance
        )
        if "RELEASE_LAG" in acct["flags"]:
            assert acct["release_lag_flag"] is True

        overrun_mask = ml_a["committed_pkr_million"] > ml_a["monthly_release_pkr_million"]
        expected_overrun_rows = int(overrun_mask.sum())
        expected_overrun_amount = (
            ml_a.loc[overrun_mask, "committed_pkr_million"]
            - ml_a.loc[overrun_mask, "monthly_release_pkr_million"]
        ).sum()
        assert acct["commitment_overrun_row_count"] == expected_overrun_rows
        assert acct["commitment_overrun_amount_pkr_million"] == pytest.approx(
            expected_overrun_amount, abs=1e-4
        )
        assert acct["commitment_overrun_flag"] is bool(expected_overrun_rows > 0)

        payable_mask = po_a["payable_balance_pkr_million"] > 0
        assert acct["payable_po_count"] == int(payable_mask.sum())
        assert acct["payable_exposure_pkr_million"] == pytest.approx(
            po_a.loc[payable_mask, "payable_balance_pkr_million"].sum(), abs=1e-2
        )
        assert acct["payable_exposure_flag"] is bool(payable_mask.any())

    flags = audit["flags"]
    assert set(flags["release_lag_accounts"]) == {"A03927", "A03305", "A03942"}
    assert set(flags["payable_exposure_accounts"]) == {"A03927", "A03305", "A03942"}
    assert len(flags["commitment_overrun_rows"]) == flags["commitment_overrun_row_count"]
    assert flags["commitment_overrun_row_count"] == int(
        (ml["committed_pkr_million"] > ml["monthly_release_pkr_million"]).sum()
    )
    assert sum(
        r["overrun_amount_pkr_million"] for r in flags["commitment_overrun_rows"]
    ) == pytest.approx(flags["commitment_overrun_amount_pkr_million"], abs=1e-2)

    totals = audit["totals"]
    assert totals["cash_release_to_revised_ratio"] == pytest.approx(
        br["cash_releases_pkr_million"].sum() / br["revised_budget_pkr_million"].sum(),
        abs=1e-4,
    )
    assert totals["release_lag_flag"] is True
    assert totals["payable_exposure_flag"] is True


def test_zero_double_counting_and_arithmetic_reconciliation(
    audit_result: dict,
    direct_frames: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
) -> None:
    audit = audit_result["audit"]
    br, ml, po = direct_frames
    tolerance = audit["tolerance_pkr_million"]

    # No duplicate keys / rows counted twice.
    assert (
        br.duplicated(subset=["facility_id", "account_code"]).sum() == 0
    )
    assert (
        ml.duplicated(subset=["facility_id", "account_code", "year_month"]).sum()
        == 0
    )
    assert po.duplicated(subset=["po_id"]).sum() == 0

    # Direct table totals reconcile across the three sources within 0.01 Rs. M.
    assert abs(
        ml["monthly_release_pkr_million"].sum()
        - br["cash_releases_pkr_million"].sum()
    ) <= tolerance
    assert abs(
        po["po_value_pkr_million"].sum()
        - (
            po["paid_pkr_million"].sum()
            + po["payable_balance_pkr_million"].sum()
        )
    ) <= tolerance
    assert abs(
        ml["uncommitted_release_pkr_million"].sum()
        - (
            ml["monthly_release_pkr_million"].sum()
            - ml["committed_pkr_million"].sum()
        )
    ) <= tolerance

    # Sum of per-account values equals direct totals (no double-counting).
    for field in [
        "approved_budget_pkr_million",
        "revised_budget_pkr_million",
        "cash_releases_pkr_million",
        "monthly_release_pkr_million",
        "committed_pkr_million",
        "actual_expenditure_pkr_million",
        "po_value_pkr_million",
        "paid_pkr_million",
        "payable_exposure_pkr_million",
    ]:
        account_sum = sum(d[field] for d in audit["by_account"].values())
        assert account_sum == pytest.approx(audit["totals"][field], abs=1e-2)

    for check in audit["reconciliation"]["checks"]:
        assert check["status"] == "PASS", check
        assert check["abs_difference"] <= check["tolerance"] + 1e-9

    names = {c["name"] for c in audit["reconciliation"]["checks"]}
    assert "ledger_monthly_release_vs_budget_cash_releases" in names
    assert "po_value_vs_paid_plus_payable" in names
    assert "ledger_uncommitted_vs_release_minus_committed" in names
    assert "budget_releases_unique_keys" in names
    assert "monthly_ledger_unique_keys" in names
    assert "purchase_orders_unique_keys" in names


def test_markdown_contains_headline_reconciled_figures(audit_result: dict) -> None:
    md = audit_result["markdown"]
    for expected_text in [
        "MEDIFUND AI — Budget, Ledger & Payables Reconciliation",
        "Approved Budget | 669.8000",
        "Revised Budget | 684.6000",
        "Cash Releases | 434.0100",
        "Monthly Ledger Releases | 434.0095",
        "Committed | 399.8486",
        "Payable Exposure | 553.9400",
        "RELEASE_LAG",
        "COMMITMENT_OVERRUN",
        "PAYABLE_EXPOSURE",
        "Overall reconciliation: PASS",
    ]:
        assert expected_text in md
