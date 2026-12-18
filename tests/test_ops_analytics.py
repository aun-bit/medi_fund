"""Milestone 4 tests: supply-chain, capacity & procurement analytics."""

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
MASTER_DIR = ROOT / "data" / "master"

sys.path.insert(0, str(SCRIPTS_DIR))
import ops_analytics  # noqa: E402


@pytest.fixture(scope="module")
def ops_result(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out_dir = tmp_path_factory.mktemp("ops_analytics")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "ops_analytics.py"),
            "--clean-dir",
            str(CLEAN_DIR),
            "--master-dir",
            str(MASTER_DIR),
            "--out-dir",
            str(out_dir),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    json_path = out_dir / "ops_analytics.json"
    md_path = out_dir / "ops_analytics.md"
    assert json_path.is_file()
    assert md_path.is_file()
    return {
        "audit": json.loads(json_path.read_text(encoding="utf-8")),
        "markdown": md_path.read_text(encoding="utf-8"),
        "stdout": result.stdout,
        "out_dir": out_dir,
    }


@pytest.fixture(scope="module")
def frames() -> dict[str, pd.DataFrame]:
    def _read(name: str) -> pd.DataFrame:
        return pd.read_csv(CLEAN_DIR / name)

    return {
        "fac": _read("facility_master.csv"),
        "sku": _read("sku_master.csv"),
        "sm": _read("stock_movements.csv"),
        "hv": _read("hospital_visits.csv"),
        "vb": _read("vendor_bids.csv"),
    }


def test_cli_outputs_json_and_markdown(ops_result: dict) -> None:
    audit = ops_result["audit"]
    assert audit["row_counts"] == {
        "facility_master": 50,
        "sku_master": 50,
        "stock_movements": 1800,
        "hospital_visits": 1500,
        "vendor_bids": 50,
    }
    assert audit["reconciliation"]["all_passed"] is True
    assert audit["reconciliation"]["failed_checks"] == []
    assert len(audit["reconciliation"]["checks"]) == 23
    assert audit["data_quality"]["all_fk_match_master"] is True
    assert audit["data_quality"]["all_checks_passed"] is True
    assert ops_result["markdown"].strip()
    assert "MEDIFUND AI — Supply-Chain, Capacity & Procurement Analytics" in ops_result["markdown"]


def test_supply_chain_reorder_alerts_match_direct_calculation(
    ops_result: dict, frames: dict[str, pd.DataFrame]
) -> None:
    audit = ops_result["audit"]["supply_chain"]
    sku = frames["sku"]
    sm = frames["sm"]

    low = sku[sku["stock_on_hand"] <= sku["reorder_point"]]
    assert audit["sku_count"] == len(sku)
    assert audit["reorder_alert_count"] == len(low) == 14
    assert len(audit["reorder_point_alerts"]) == 14
    assert len(audit["top_at_risk_skus"]) == 10
    assert audit["total_stock_movement_count"] == len(sm)
    assert audit["total_qty_ordered"] == pytest.approx(sm["qty"].sum(), abs=1e-2)
    assert audit["total_stock_movement_value_pkr"] == pytest.approx(
        sm["total_value_pkr"].sum(), abs=1e-2
    )
    assert audit["status_movement_counts"] == {
        "Delivered": 1240,
        "In Transit": 266,
        "Pending Release": 294,
    }
    assert [d["sku"] for d in audit["top_at_risk_skus"]] == [
        "PK-SKU-028",
        "PK-SKU-041",
        "PK-SKU-048",
        "PK-SKU-004",
        "PK-SKU-007",
        "PK-SKU-010",
        "PK-SKU-017",
        "PK-SKU-031",
        "PK-SKU-033",
        "PK-SKU-009",
    ]

    # Per-SKU movement totals and status splits sum to direct movement totals.
    summary = {d["sku"]: d for d in audit["sku_summary"]}
    assert set(summary) == set(sku["sku"])
    sm_grouped = sm.groupby("sku")
    assert sum(d["movement_count"] for d in summary.values()) == len(sm)
    assert sum(d["total_value_pkr"] for d in summary.values()) == pytest.approx(
        sm["total_value_pkr"].sum(), abs=1e-2
    )
    for sku_id, d in summary.items():
        sub = sm[sm["sku"] == sku_id]
        assert d["movement_count"] == len(sub)
        assert d["delivered_qty"] == pytest.approx(
            sub.loc[sub["status"] == "Delivered", "qty"].sum(), abs=1e-2
        )
        assert d["in_transit_qty"] == pytest.approx(
            sub.loc[sub["status"] == "In Transit", "qty"].sum(), abs=1e-2
        )
        assert d["pending_release_qty"] == pytest.approx(
            sub.loc[sub["status"] == "Pending Release", "qty"].sum(), abs=1e-2
        )


def test_capacity_icu_and_readmission_rollups(
    ops_result: dict, frames: dict[str, pd.DataFrame]
) -> None:
    cap = ops_result["audit"]["capacity"]
    fac = frames["fac"]
    hv = frames["hv"]

    assert cap["facility_count"] == len(fac) == 50
    assert cap["total_visits"] == len(hv) == 1500
    assert cap["total_icu_required"] == int((hv["icu_required"] == "Yes").sum()) == 71
    assert cap["total_readmitted_30d"] == int(
        (hv["readmitted_30d"] == "Yes").sum()
    ) == 95
    assert cap["icu_required_rate_pct"] == pytest.approx(71 / 1500 * 100, abs=1e-2)
    assert cap["readmission_rate_pct"] == pytest.approx(95 / 1500 * 100, abs=1e-2)

    # Per-facility and district rollups preserve totals.
    assert sum(d["visit_count"] for d in cap["by_facility"]) == 1500
    assert sum(d["icu_required_count"] for d in cap["by_facility"]) == 71
    assert sum(d["readmitted_30d_count"] for d in cap["by_facility"]) == 95
    assert sum(d["visit_count"] for d in cap["by_district"]) == 1500
    assert sum(d["icu_required_count"] for d in cap["by_district"]) == 71
    assert sum(d["readmitted_30d_count"] for d in cap["by_district"]) == 95

    # Vehari district & Mailsi tehsil callouts match direct facility filters.
    vehari_ids = set(fac.loc[fac["district"] == "Vehari", "facility_id"])
    mailsi_ids = set(fac.loc[fac["tehsil"] == "Mailsi", "facility_id"])
    vehari_hv = hv[hv["facility_id"].isin(vehari_ids)]
    mailsi_hv = hv[hv["facility_id"].isin(mailsi_ids)]

    assert cap["callouts"]["vehari_district"]["facility_count"] == 8
    assert cap["callouts"]["vehari_district"]["visit_count"] == len(vehari_hv) == 240
    assert cap["callouts"]["vehari_district"]["icu_required_count"] == int(
        (vehari_hv["icu_required"] == "Yes").sum()
    )
    assert cap["callouts"]["vehari_district"]["readmitted_30d_count"] == int(
        (vehari_hv["readmitted_30d"] == "Yes").sum()
    )

    assert cap["callouts"]["mailsi_tehsil"]["facility_count"] == 4
    assert cap["callouts"]["mailsi_tehsil"]["facility_ids"] == sorted(mailsi_ids)
    assert cap["callouts"]["mailsi_tehsil"]["visit_count"] == len(mailsi_hv) == 120
    assert cap["callouts"]["mailsi_tehsil"]["icu_required_count"] == int(
        (mailsi_hv["icu_required"] == "Yes").sum()
    )
    assert cap["callouts"]["mailsi_tehsil"]["readmitted_30d_count"] == int(
        (mailsi_hv["readmitted_30d"] == "Yes").sum()
    )

    vehari_names = {d["facility_id"] for d in cap["vehari_mailsi_facilities"]}
    assert vehari_names == vehari_ids


def test_procurement_lot_level_responsive_vs_non_responsive(
    ops_result: dict, frames: dict[str, pd.DataFrame]
) -> None:
    proc = ops_result["audit"]["procurement"]
    vb = frames["vb"]

    assert proc["total_bids"] == len(vb) == 50
    assert proc["responsive_count"] == int((vb["status"] == "Responsive").sum()) == 32
    assert proc["non_responsive_count"] == int(
        (vb["status"] == "Non-Responsive").sum()
    ) == 18
    assert proc["responsive_count"] + proc["non_responsive_count"] == proc["total_bids"]
    assert proc["total_bid_value_pkr_million"] == pytest.approx(
        vb["financial_bid_pkr_million"].sum(), abs=1e-2
    )
    assert proc["responsive_bid_value_pkr_million"] + proc[
        "non_responsive_bid_value_pkr_million"
    ] == pytest.approx(proc["total_bid_value_pkr_million"], abs=1e-2)

    by_lot = {d["lot"]: d for d in proc["by_lot"]}
    assert set(by_lot) == {"Lot 1 - Security", "Lot 2 - Janitorial"}
    for lot, d in by_lot.items():
        sub = vb[vb["lot"] == lot]
        resp = sub[sub["status"] == "Responsive"]
        nonresp = sub[sub["status"] == "Non-Responsive"]
        assert d["bid_count"] == len(sub) == 25
        assert d["responsive_count"] == len(resp) == 16
        assert d["non_responsive_count"] == len(nonresp) == 9
        assert d["total_bid_value_pkr_million"] == pytest.approx(
            sub["financial_bid_pkr_million"].sum(), abs=1e-2
        )
        assert d["responsive_bid_value_pkr_million"] == pytest.approx(
            resp["financial_bid_pkr_million"].sum(), abs=1e-2
        )
        assert d["non_responsive_bid_value_pkr_million"] == pytest.approx(
            nonresp["financial_bid_pkr_million"].sum(), abs=1e-2
        )
    assert by_lot["Lot 1 - Security"]["knockdown_pass_count"] == 25
    assert by_lot["Lot 2 - Janitorial"]["knockdown_pass_count"] == 20
    assert by_lot["Lot 2 - Janitorial"]["knockdown_fail_count"] == 5


def test_data_quality_fk_checks_against_master(
    ops_result: dict, frames: dict[str, pd.DataFrame]
) -> None:
    dq = ops_result["audit"]["data_quality"]
    assert dq["all_fk_match_master"] is True
    assert all(c["orphan_rows"] == 0 for c in dq["foreign_key_checks"])
    assert all(c["status"] == "PASS" for c in dq["checks"])

    master_fac = pd.read_csv(MASTER_DIR / "facility_master.csv", dtype=str)
    master_sku = pd.read_csv(MASTER_DIR / "sku_master.csv", dtype=str)
    master_bids = pd.read_csv(MASTER_DIR / "vendor_bids.csv", dtype=str)
    assert dq["master_allowlist_counts"] == {
        "facility_ids": master_fac["facility_id"].nunique(),
        "skus": master_sku["sku"].nunique(),
        "bid_ids": master_bids["bid_id"].nunique(),
    }
    assert set(frames["sm"]["facility_id"]).issubset(set(master_fac["facility_id"]))
    assert set(frames["sm"]["sku"]).issubset(set(master_sku["sku"]))
    assert set(frames["hv"]["facility_id"]).issubset(set(master_fac["facility_id"]))


def test_markdown_contains_headline_figures(ops_result: dict) -> None:
    md = ops_result["markdown"]
    for expected_text in [
        "reorder-point alerts: **14**",
        "Total hospital visits: **1,500**",
        "ICU required: **71**",
        "30-day readmissions: **95**",
        "Vehari District",
        "Mailsi Tehsil",
        "Lot 1 - Security",
        "Lot 2 - Janitorial",
        "Checks passed: 23/23",
    ]:
        assert expected_text in md
