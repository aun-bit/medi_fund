"""Milestone 4: Supply-chain, capacity & procurement analytics.

Produces JSON + Markdown reports from canonical clean tables:
- Reorder-point alerts by joining ``stock_movements.csv`` + ``sku_master.csv``.
- ICU/readmission rollups (facility/district + Vehari & Mailsi callouts) by
  joining ``hospital_visits.csv`` + ``facility_master.csv``.
- Lot 1 / Lot 2 responsive vs non-responsive counts and bid totals from
  ``vendor_bids.csv``.

All foreign keys are verified against ``data/master/`` allow-lists and join
row-preservation checks guard against dropped/double-counted rows.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLEAN_DIR = ROOT / "data" / "clean"
DEFAULT_MASTER_DIR = ROOT / "data" / "master"
DEFAULT_OUT_DIR = ROOT / "reports"

TOLERANCE = 0.01
EPS = 1e-9


def _r(value: Any, digits: int = 6) -> float:
    return round(float(value), digits)


def _rate(num: float, den: float, digits: int = 2) -> float | None:
    if den is None or float(den) == 0:
        return None
    return round(float(num) / float(den) * 100.0, digits)


def _int(value: Any) -> int:
    return int(round(float(value)))


def _read_num(path: Path, numeric_cols: list[str]) -> pd.DataFrame:
    df = pd.read_csv(path)
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_tables(
    clean_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    clean_dir = Path(clean_dir)
    fac = _read_num(
        clean_dir / "facility_master.csv",
        ["total_beds", "icu_beds", "population_ref"],
    )
    sku = _read_num(
        clean_dir / "sku_master.csv",
        ["unit_cost_pkr", "reorder_point", "stock_on_hand", "lead_time_days"],
    )
    sm = _read_num(
        clean_dir / "stock_movements.csv",
        ["qty", "unit_price_pkr", "total_value_pkr"],
    )
    hv = _read_num(
        clean_dir / "hospital_visits.csv",
        ["length_of_stay", "oxygen_units"],
    )
    vb = _read_num(
        clean_dir / "vendor_bids.csv",
        ["technical_score", "financial_bid_pkr_million"],
    )
    return fac, sku, sm, hv, vb


def _load_master_keys(
    master_dir: Path,
) -> dict[str, set[str]]:
    master_dir = Path(master_dir)
    keys: dict[str, set[str]] = {}
    for filename, col in (
        ("facility_master.csv", "facility_id"),
        ("sku_master.csv", "sku"),
        ("vendor_bids.csv", "bid_id"),
    ):
        path = master_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Missing master allow-list: {path}")
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        if col not in df.columns:
            raise ValueError(f"Master {filename} missing key column {col}")
        keys[col] = {v.strip() for v in df[col].astype(str) if v.strip()}
    return keys


def _check_record(
    name: str,
    description: str,
    expected: float,
    actual: float,
    tolerance: float = TOLERANCE,
    unit: str = "rows",
) -> dict[str, Any]:
    diff = float(actual) - float(expected)
    abs_diff = abs(diff)
    passed = abs_diff <= tolerance + EPS
    return {
        "name": name,
        "description": description,
        "expected": _r(expected),
        "actual": _r(actual),
        "difference": _r(diff),
        "abs_difference": _r(abs_diff),
        "tolerance": _r(tolerance),
        "unit": unit,
        "status": "PASS" if passed else "FAIL",
    }


def _supply_chain(
    sku: pd.DataFrame,
    sm: pd.DataFrame,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sm = sm.copy()
    sm["_qty_delivered"] = sm["qty"].where(sm["status"].eq("Delivered"), 0.0)
    sm["_qty_in_transit"] = sm["qty"].where(sm["status"].eq("In Transit"), 0.0)
    sm["_qty_pending"] = sm["qty"].where(
        sm["status"].eq("Pending Release"), 0.0
    )
    sm["_delivered_count"] = sm["status"].eq("Delivered").astype(int)
    sm["_in_transit_count"] = sm["status"].eq("In Transit").astype(int)
    sm["_pending_count"] = sm["status"].eq("Pending Release").astype(int)

    mov_agg = sm.groupby("sku", as_index=False).agg(
        movement_count=("order_id", "size"),
        delivered_movement_count=("_delivered_count", "sum"),
        in_transit_movement_count=("_in_transit_count", "sum"),
        pending_release_movement_count=("_pending_count", "sum"),
        total_qty_ordered=("qty", "sum"),
        delivered_qty=("_qty_delivered", "sum"),
        in_transit_qty=("_qty_in_transit", "sum"),
        pending_release_qty=("_qty_pending", "sum"),
        total_value_pkr=("total_value_pkr", "sum"),
        first_order_date=("order_date", "min"),
        last_order_date=("order_date", "max"),
    )

    merged = sku.merge(mov_agg, on="sku", how="left", validate="one_to_one")
    fill_zero_cols = [
        "movement_count",
        "delivered_movement_count",
        "in_transit_movement_count",
        "pending_release_movement_count",
        "total_qty_ordered",
        "delivered_qty",
        "in_transit_qty",
        "pending_release_qty",
        "total_value_pkr",
    ]
    for col in fill_zero_cols:
        merged[col] = merged[col].fillna(0.0)
    for col in ("first_order_date", "last_order_date"):
        merged[col] = merged[col].fillna("")

    merged["reorder_gap_units"] = (
        merged["reorder_point"] - merged["stock_on_hand"]
    )
    merged["reorder_shortfall_pct"] = [
        round(float(gap) / float(rop) * 100.0, 2) if rop and rop > 0 else None
        for gap, rop in zip(
            merged["reorder_gap_units"], merged["reorder_point"]
        )
    ]
    merged["stock_to_reorder_ratio"] = [
        round(float(stock) / float(rop), 4) if rop and rop > 0 else None
        for stock, rop in zip(merged["stock_on_hand"], merged["reorder_point"])
    ]
    merged["reorder_alert"] = merged["stock_on_hand"] <= merged["reorder_point"]

    sku_summary: list[dict[str, Any]] = []
    for _, row in merged.sort_values("sku").iterrows():
        sku_summary.append(
            {
                "sku": str(row["sku"]),
                "item_name": str(row["item_name"]),
                "account_code": str(row["account_code"]),
                "category": str(row["category"]),
                "supplier": str(row["supplier"]),
                "unit_cost_pkr": _r(row["unit_cost_pkr"]),
                "stock_on_hand": _int(row["stock_on_hand"]),
                "reorder_point": _int(row["reorder_point"]),
                "lead_time_days": _int(row["lead_time_days"]),
                "reorder_alert": bool(row["reorder_alert"]),
                "reorder_gap_units": _int(row["reorder_gap_units"]),
                "reorder_shortfall_pct": row["reorder_shortfall_pct"],
                "stock_to_reorder_ratio": row["stock_to_reorder_ratio"],
                "movement_count": _int(row["movement_count"]),
                "delivered_movement_count": _int(row["delivered_movement_count"]),
                "in_transit_movement_count": _int(row["in_transit_movement_count"]),
                "pending_release_movement_count": _int(
                    row["pending_release_movement_count"]
                ),
                "total_qty_ordered": _r(row["total_qty_ordered"]),
                "delivered_qty": _r(row["delivered_qty"]),
                "in_transit_qty": _r(row["in_transit_qty"]),
                "pending_release_qty": _r(row["pending_release_qty"]),
                "total_value_pkr": _r(row["total_value_pkr"]),
                "first_order_date": str(row["first_order_date"]),
                "last_order_date": str(row["last_order_date"]),
            }
        )

    alerts = [d for d in sku_summary if d["reorder_alert"]]
    alerts.sort(
        key=lambda d: (
            -(d["reorder_shortfall_pct"] if d["reorder_shortfall_pct"] is not None else -1e9),
            d["stock_on_hand"],
            d["sku"],
        )
    )
    top_at_risk = alerts[:10]

    supply_chain = {
        "sku_count": int(len(sku)),
        "reorder_alert_count": int(len(alerts)),
        "total_stock_movement_count": int(len(sm)),
        "total_qty_ordered": _r(sm["qty"].sum()),
        "total_stock_movement_value_pkr": _r(sm["total_value_pkr"].sum()),
        "status_movement_counts": {
            str(k): int(v)
            for k, v in sorted(sm["status"].value_counts().items())
        },
        "sku_summary": sku_summary,
        "reorder_point_alerts": alerts,
        "top_at_risk_skus": top_at_risk,
    }

    checks = [
        _check_record(
            "supply_chain_movement_rows_preserved",
            "All stock_movements rows join to sku_master (no dropped/double-counted rows)",
            float(len(sm)),
            float(merged["movement_count"].sum()),
        ),
        _check_record(
            "supply_chain_qty_sum_preserved",
            "Sum of per-SKU qty equals direct stock_movements qty sum",
            float(sm["qty"].sum()),
            float(merged["total_qty_ordered"].sum()),
            TOLERANCE,
            "units",
        ),
        _check_record(
            "supply_chain_value_sum_preserved",
            "Sum of per-SKU movement value equals direct stock_movements total_value_pkr sum",
            float(sm["total_value_pkr"].sum()),
            float(merged["total_value_pkr"].sum()),
            TOLERANCE,
            "PKR",
        ),
    ]
    return supply_chain, checks


def _capacity_callout(
    fac_df: pd.DataFrame,
) -> dict[str, Any]:
    visits = int(fac_df["visit_count"].sum())
    icu = int(fac_df["icu_required_count"].sum())
    readm = int(fac_df["readmitted_30d_count"].sum())
    return {
        "facility_count": int(fac_df["facility_id"].nunique()),
        "facility_ids": sorted(fac_df["facility_id"].astype(str).tolist()),
        "visit_count": visits,
        "icu_required_count": icu,
        "icu_required_rate_pct": _rate(icu, visits),
        "readmitted_30d_count": readm,
        "readmission_rate_pct": _rate(readm, visits),
        "total_beds": int(fac_df["total_beds"].sum()),
        "icu_beds": int(fac_df["icu_beds"].sum()),
        "total_oxygen_units": _r(fac_df["total_oxygen_units"].sum()),
    }


def _capacity(
    fac: pd.DataFrame,
    hv: pd.DataFrame,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    hv = hv.copy()
    hv["_icu"] = hv["icu_required"].eq("Yes").astype(int)
    hv["_readmit"] = hv["readmitted_30d"].eq("Yes").astype(int)

    hv_agg = hv.groupby("facility_id", as_index=False).agg(
        visit_count=("visit_id", "size"),
        icu_required_count=("_icu", "sum"),
        readmitted_30d_count=("_readmit", "sum"),
        total_oxygen_units=("oxygen_units", "sum"),
        avg_length_of_stay=("length_of_stay", "mean"),
    )
    by_fac_df = fac.merge(hv_agg, on="facility_id", how="left", validate="one_to_one")
    for col in (
        "visit_count",
        "icu_required_count",
        "readmitted_30d_count",
        "total_oxygen_units",
    ):
        by_fac_df[col] = by_fac_df[col].fillna(0.0)
    by_fac_df["avg_length_of_stay"] = by_fac_df["avg_length_of_stay"].fillna(0.0)
    by_fac_df["icu_required_rate_pct"] = [
        _rate(icu, visits)
        for icu, visits in zip(
            by_fac_df["icu_required_count"], by_fac_df["visit_count"]
        )
    ]
    by_fac_df["readmission_rate_pct"] = [
        _rate(rd, visits)
        for rd, visits in zip(
            by_fac_df["readmitted_30d_count"], by_fac_df["visit_count"]
        )
    ]

    by_facility: list[dict[str, Any]] = []
    for _, row in by_fac_df.sort_values("facility_id").iterrows():
        by_facility.append(
            {
                "facility_id": str(row["facility_id"]),
                "facility_name": str(row["facility_name"]),
                "district": str(row["district"]),
                "tehsil": str(row["tehsil"]),
                "province": str(row["province"]),
                "level": str(row["level"]),
                "total_beds": _int(row["total_beds"]),
                "icu_beds": _int(row["icu_beds"]),
                "population_ref": _int(row["population_ref"]),
                "visit_count": _int(row["visit_count"]),
                "icu_required_count": _int(row["icu_required_count"]),
                "icu_required_rate_pct": row["icu_required_rate_pct"],
                "readmitted_30d_count": _int(row["readmitted_30d_count"]),
                "readmission_rate_pct": row["readmission_rate_pct"],
                "avg_length_of_stay": _r(row["avg_length_of_stay"]),
                "total_oxygen_units": _r(row["total_oxygen_units"]),
            }
        )

    district_agg = by_fac_df.groupby("district", as_index=False).agg(
        facility_count=("facility_id", "nunique"),
        visit_count=("visit_count", "sum"),
        icu_required_count=("icu_required_count", "sum"),
        readmitted_30d_count=("readmitted_30d_count", "sum"),
        total_beds=("total_beds", "sum"),
        icu_beds=("icu_beds", "sum"),
        total_oxygen_units=("total_oxygen_units", "sum"),
    )
    by_district: list[dict[str, Any]] = []
    for _, row in district_agg.sort_values("district").iterrows():
        by_district.append(
            {
                "district": str(row["district"]),
                "facility_count": _int(row["facility_count"]),
                "visit_count": _int(row["visit_count"]),
                "icu_required_count": _int(row["icu_required_count"]),
                "icu_required_rate_pct": _rate(
                    row["icu_required_count"], row["visit_count"]
                ),
                "readmitted_30d_count": _int(row["readmitted_30d_count"]),
                "readmission_rate_pct": _rate(
                    row["readmitted_30d_count"], row["visit_count"]
                ),
                "total_beds": _int(row["total_beds"]),
                "icu_beds": _int(row["icu_beds"]),
                "total_oxygen_units": _r(row["total_oxygen_units"]),
            }
        )

    vehari_district_df = by_fac_df[by_fac_df["district"] == "Vehari"]
    mailsi_tehsil_df = by_fac_df[by_fac_df["tehsil"] == "Mailsi"]
    vehari_tehsil_df = by_fac_df[by_fac_df["tehsil"] == "Vehari"]

    total_visits = int(len(hv))
    total_icu = int(hv["_icu"].sum())
    total_readmit = int(hv["_readmit"].sum())
    capacity = {
        "facility_count": int(len(fac)),
        "district_count": int(fac["district"].nunique()),
        "total_visits": total_visits,
        "total_icu_required": total_icu,
        "icu_required_rate_pct": _rate(total_icu, total_visits),
        "total_readmitted_30d": total_readmit,
        "readmission_rate_pct": _rate(total_readmit, total_visits),
        "by_facility": by_facility,
        "by_district": by_district,
        "callouts": {
            "vehari_district": _capacity_callout(vehari_district_df),
            "mailsi_tehsil": _capacity_callout(mailsi_tehsil_df),
            "vehari_tehsil": _capacity_callout(vehari_tehsil_df),
        },
        "vehari_mailsi_facilities": [
            d
            for d in by_facility
            if d["district"] == "Vehari"
        ],
    }

    checks = [
        _check_record(
            "capacity_visit_rows_preserved",
            "All hospital_visits rows join to facility_master",
            float(total_visits),
            float(by_fac_df["visit_count"].sum()),
        ),
        _check_record(
            "capacity_icu_count_preserved",
            "Sum of per-facility ICU-required counts equals direct visit count",
            float(total_icu),
            float(by_fac_df["icu_required_count"].sum()),
        ),
        _check_record(
            "capacity_readmission_count_preserved",
            "Sum of per-facility 30-day readmission counts equals direct visit count",
            float(total_readmit),
            float(by_fac_df["readmitted_30d_count"].sum()),
        ),
        _check_record(
            "capacity_district_visit_sum_preserved",
            "Sum of district visit counts equals total visits",
            float(total_visits),
            float(sum(d["visit_count"] for d in by_district)),
        ),
        _check_record(
            "capacity_vehari_district_visit_sum",
            "Vehari district callout visit count equals direct filtered visit count",
            float(
                len(
                    hv[
                        hv["facility_id"].isin(
                            set(vehari_district_df["facility_id"])
                        )
                    ]
                )
            ),
            float(capacity["callouts"]["vehari_district"]["visit_count"]),
        ),
        _check_record(
            "capacity_mailsi_tehsil_visit_sum",
            "Mailsi tehsil callout visit count equals direct filtered visit count",
            float(
                len(
                    hv[
                        hv["facility_id"].isin(set(mailsi_tehsil_df["facility_id"]))
                    ]
                )
            ),
            float(capacity["callouts"]["mailsi_tehsil"]["visit_count"]),
        ),
    ]
    return capacity, checks


def _procurement(
    vb: pd.DataFrame,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    vb = vb.copy()
    vb["_responsive"] = vb["status"].eq("Responsive")
    vb["_non_responsive"] = vb["status"].eq("Non-Responsive")
    vb["_knockdown_pass"] = vb["knockdown_pass"].eq("Yes")

    by_lot_rows: list[dict[str, Any]] = []
    by_lot_status: list[dict[str, Any]] = []
    for lot in sorted(vb["lot"].unique()):
        lot_df = vb[vb["lot"] == lot]
        resp = lot_df[lot_df["_responsive"]]
        nonresp = lot_df[lot_df["_non_responsive"]]
        by_lot_rows.append(
            {
                "lot": str(lot),
                "bid_count": int(len(lot_df)),
                "responsive_count": int(len(resp)),
                "non_responsive_count": int(len(nonresp)),
                "responsive_rate_pct": _rate(len(resp), len(lot_df)),
                "total_bid_value_pkr_million": _r(
                    lot_df["financial_bid_pkr_million"].sum()
                ),
                "responsive_bid_value_pkr_million": _r(
                    resp["financial_bid_pkr_million"].sum()
                ),
                "non_responsive_bid_value_pkr_million": _r(
                    nonresp["financial_bid_pkr_million"].sum()
                ),
                "avg_technical_score": _r(lot_df["technical_score"].mean()),
                "avg_technical_score_responsive": (
                    None if resp.empty else _r(resp["technical_score"].mean())
                ),
                "avg_technical_score_non_responsive": (
                    None if nonresp.empty else _r(nonresp["technical_score"].mean())
                ),
                "knockdown_pass_count": int(lot_df["_knockdown_pass"].sum()),
                "knockdown_fail_count": int((~lot_df["_knockdown_pass"]).sum()),
            }
        )
        for status in sorted(lot_df["status"].unique()):
            sub = lot_df[lot_df["status"] == status]
            by_lot_status.append(
                {
                    "lot": str(lot),
                    "status": str(status),
                    "bid_count": int(len(sub)),
                    "bid_value_pkr_million": _r(
                        sub["financial_bid_pkr_million"].sum()
                    ),
                    "avg_technical_score": _r(sub["technical_score"].mean()),
                }
            )

    resp_all = vb[vb["_responsive"]]
    nonresp_all = vb[vb["_non_responsive"]]
    procurement = {
        "vendor_count": int(vb["vendor_name"].nunique()),
        "total_bids": int(len(vb)),
        "total_bid_value_pkr_million": _r(vb["financial_bid_pkr_million"].sum()),
        "responsive_count": int(len(resp_all)),
        "non_responsive_count": int(len(nonresp_all)),
        "responsive_rate_pct": _rate(len(resp_all), len(vb)),
        "responsive_bid_value_pkr_million": _r(
            resp_all["financial_bid_pkr_million"].sum()
        ),
        "non_responsive_bid_value_pkr_million": _r(
            nonresp_all["financial_bid_pkr_million"].sum()
        ),
        "knockdown_pass_count": int(vb["_knockdown_pass"].sum()),
        "knockdown_fail_count": int((~vb["_knockdown_pass"]).sum()),
        "avg_technical_score": _r(vb["technical_score"].mean()),
        "by_lot": by_lot_rows,
        "by_lot_status": by_lot_status,
    }

    checks = [
        _check_record(
            "procurement_lot_bid_count_preserved",
            "Sum of per-lot bid counts equals total vendor_bids rows",
            float(len(vb)),
            float(sum(row["bid_count"] for row in by_lot_rows)),
        ),
        _check_record(
            "procurement_lot_bid_value_preserved",
            "Sum of per-lot bid values equals direct vendor_bids value sum",
            float(vb["financial_bid_pkr_million"].sum()),
            float(
                sum(
                    row["total_bid_value_pkr_million"]
                    for row in by_lot_rows
                )
            ),
            TOLERANCE,
            "PKR millions",
        ),
        _check_record(
            "procurement_responsive_count_preserved",
            "Responsive + non-responsive counts equal total vendor_bids rows",
            float(len(vb)),
            float(len(resp_all) + len(nonresp_all)),
        ),
    ]
    return procurement, checks


def _data_quality(
    fac: pd.DataFrame,
    sku: pd.DataFrame,
    sm: pd.DataFrame,
    hv: pd.DataFrame,
    vb: pd.DataFrame,
    master_keys: dict[str, set[str]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    fac_ids = set(fac["facility_id"].astype(str))
    sku_ids = set(sku["sku"].astype(str))
    bid_ids = set(vb["bid_id"].astype(str))

    fk_specs = [
        (
            "stock_movements_facility_fk",
            "stock_movements.facility_id -> facility_master (master allow-list)",
            sm["facility_id"].astype(str),
            master_keys["facility_id"],
        ),
        (
            "stock_movements_sku_fk",
            "stock_movements.sku -> sku_master (master allow-list)",
            sm["sku"].astype(str),
            master_keys["sku"],
        ),
        (
            "hospital_visits_facility_fk",
            "hospital_visits.facility_id -> facility_master (master allow-list)",
            hv["facility_id"].astype(str),
            master_keys["facility_id"],
        ),
        (
            "facility_master_master_match",
            "Clean facility_master IDs match master facility_master allow-list",
            fac["facility_id"].astype(str),
            master_keys["facility_id"],
        ),
        (
            "sku_master_master_match",
            "Clean sku_master SKUs match master sku_master allow-list",
            sku["sku"].astype(str),
            master_keys["sku"],
        ),
        (
            "vendor_bids_master_match",
            "Clean vendor_bids IDs match master vendor_bids allow-list",
            vb["bid_id"].astype(str),
            master_keys["bid_id"],
        ),
    ]
    fk_checks: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    for name, desc, series, allowed in fk_specs:
        orphans = int((~series.isin(allowed)).sum())
        fk_checks.append(
            {
                "name": name,
                "description": desc,
                "orphan_rows": orphans,
                "status": "PASS" if orphans == 0 else "FAIL",
            }
        )
        checks.append(
            _check_record(name, desc, 0.0, float(orphans), EPS, "rows")
        )

    # Ensure clean master contents are covered by master allow-lists too.
    clean_master_coverage = [
        (
            "clean_facility_ids_in_master",
            "All clean facility_master facility_ids exist in master allow-list",
            fac_ids,
            master_keys["facility_id"],
        ),
        (
            "clean_sku_ids_in_master",
            "All clean sku_master sku values exist in master allow-list",
            sku_ids,
            master_keys["sku"],
        ),
        (
            "clean_bid_ids_in_master",
            "All clean vendor_bids bid_id values exist in master allow-list",
            bid_ids,
            master_keys["bid_id"],
        ),
    ]
    for name, desc, values, allowed in clean_master_coverage:
        missing = len(values - allowed)
        checks.append(_check_record(name, desc, 0.0, float(missing), EPS, "rows"))
        fk_checks.append(
            {
                "name": name,
                "description": desc,
                "orphan_rows": missing,
                "status": "PASS" if missing == 0 else "FAIL",
            }
        )

    # Join coverage checks: every row in movement/visit tables must resolve.
    sm_unmatched = int((~sm["sku"].astype(str).isin(sku_ids)).sum())
    hv_unmatched = int((~hv["facility_id"].astype(str).isin(fac_ids)).sum())
    checks.append(
        _check_record(
            "stock_movements_join_coverage",
            "Every stock_movements row joins to sku_master",
            0.0,
            float(sm_unmatched),
            EPS,
            "rows",
        )
    )
    checks.append(
        _check_record(
            "hospital_visits_join_coverage",
            "Every hospital_visits row joins to facility_master",
            0.0,
            float(hv_unmatched),
            EPS,
            "rows",
        )
    )

    data_quality = {
        "master_allowlist_counts": {
            "facility_ids": len(master_keys["facility_id"]),
            "skus": len(master_keys["sku"]),
            "bid_ids": len(master_keys["bid_id"]),
        },
        "foreign_key_checks": fk_checks,
        "checks": checks,
        "all_fk_match_master": all(c["status"] == "PASS" for c in fk_checks),
        "all_checks_passed": all(c["status"] == "PASS" for c in checks),
    }
    return data_quality, checks


def build_analytics(
    fac: pd.DataFrame,
    sku: pd.DataFrame,
    sm: pd.DataFrame,
    hv: pd.DataFrame,
    vb: pd.DataFrame,
    clean_dir: Path,
    master_dir: Path,
    master_keys: dict[str, set[str]],
    tolerance: float = TOLERANCE,
) -> dict[str, Any]:
    supply_chain, sc_checks = _supply_chain(sku, sm)
    capacity, cap_checks = _capacity(fac, hv)
    procurement, proc_checks = _procurement(vb)
    data_quality, dq_checks = _data_quality(fac, sku, sm, hv, vb, master_keys)

    all_checks = dq_checks + sc_checks + cap_checks + proc_checks
    for check in all_checks:
        if check["tolerance"] == 0.0:
            check["tolerance"] = EPS

    reconciliation = {
        "tolerance": _r(tolerance),
        "checks": all_checks,
        "all_passed": all(c["status"] == "PASS" for c in all_checks),
        "failed_checks": [c["name"] for c in all_checks if c["status"] != "PASS"],
    }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "clean_dir": str(clean_dir),
        "master_dir": str(master_dir),
        "units": {
            "stock_values": "PKR (unit_cost_pkr, total_value_pkr)",
            "vendor_bids": "PKR millions (financial_bid_pkr_million)",
            "rates": "percent",
        },
        "row_counts": {
            "facility_master": int(len(fac)),
            "sku_master": int(len(sku)),
            "stock_movements": int(len(sm)),
            "hospital_visits": int(len(hv)),
            "vendor_bids": int(len(vb)),
        },
        "data_quality": data_quality,
        "supply_chain": supply_chain,
        "capacity": capacity,
        "procurement": procurement,
        "reconciliation": reconciliation,
    }


def render_markdown(audit: dict[str, Any]) -> str:
    lines: list[str] = []
    sc = audit["supply_chain"]
    cap = audit["capacity"]
    proc = audit["procurement"]
    dq = audit["data_quality"]

    lines.append("# MEDIFUND AI — Supply-Chain, Capacity & Procurement Analytics")
    lines.append("")
    lines.append(f"Generated: {audit['generated_at']}  ")
    lines.append("Scope: Pakistan-only, canonical clean data + master allow-lists  ")
    lines.append("Units: stock values in PKR; vendor bids in PKR millions; rates in %")
    lines.append("")

    lines.append("## Data Quality & Master Foreign Keys")
    lines.append("")
    lines.append(
        f"- All FK checks against `data/master/`: "
        f"**{'PASS' if dq['all_fk_match_master'] else 'FAIL'}**"
    )
    lines.append(
        f"- Master allow-list counts: facilities={dq['master_allowlist_counts']['facility_ids']}, "
        f"SKUs={dq['master_allowlist_counts']['skus']}, "
        f"bid IDs={dq['master_allowlist_counts']['bid_ids']}"
    )
    lines.append("")
    lines.append("| FK / Coverage Check | Orphan Rows | Status |")
    lines.append("| :--- | ---: | :---: |")
    for c in dq["foreign_key_checks"]:
        lines.append(f"| {c['name']} | {c['orphan_rows']} | {c['status']} |")
    lines.append("")

    lines.append("## Supply-Chain Reorder-Point Alerts")
    lines.append("")
    lines.append(
        f"- SKUs monitored: **{sc['sku_count']}**; reorder-point alerts: "
        f"**{sc['reorder_alert_count']}**"
    )
    lines.append(
        f"- Stock movement rows: **{sc['total_stock_movement_count']}**; "
        f"total qty ordered: **{sc['total_qty_ordered']:,.0f}**; "
        f"total movement value: **Rs. {sc['total_stock_movement_value_pkr']:,.2f}**"
    )
    lines.append("")
    lines.append("### Top At-Risk SKUs (stock_on_hand <= reorder_point)")
    lines.append("")
    lines.append(
        "| Rank | SKU | Item | Category | Stock | Reorder Point | Gap | "
        "Shortfall % | Lead Days | Movements | Qty Ordered | Value (PKR) |"
    )
    lines.append(
        "| ---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    for i, d in enumerate(sc["top_at_risk_skus"], start=1):
        shortfall = (
            "—"
            if d["reorder_shortfall_pct"] is None
            else f"{d['reorder_shortfall_pct']:.2f}%"
        )
        lines.append(
            f"| {i} | {d['sku']} | {d['item_name']} | {d['category']} | "
            f"{d['stock_on_hand']} | {d['reorder_point']} | "
            f"{d['reorder_gap_units']} | {shortfall} | {d['lead_time_days']} | "
            f"{d['movement_count']} | {d['total_qty_ordered']:,.0f} | "
            f"{d['total_value_pkr']:,.2f} |"
        )
    lines.append("")

    lines.append("## Capacity: ICU & 30-Day Readmission Rollups")
    lines.append("")
    lines.append(f"- Total hospital visits: **{cap['total_visits']:,}**")
    lines.append(
        f"- ICU required: **{cap['total_icu_required']}** "
        f"({cap['icu_required_rate_pct']:.2f}%)"
    )
    lines.append(
        f"- 30-day readmissions: **{cap['total_readmitted_30d']}** "
        f"({cap['readmission_rate_pct']:.2f}%)"
    )
    lines.append(
        f"- Facilities: **{cap['facility_count']}** across "
        f"**{cap['district_count']}** districts"
    )
    lines.append("")
    lines.append("### Vehari & Mailsi Callouts")
    lines.append("")
    lines.append(
        "| Scope | Facilities | Visits | ICU Required | ICU Rate % | "
        "Readmitted 30d | Readmission Rate % | Beds | ICU Beds |"
    )
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    callout_labels = {
        "vehari_district": "Vehari District",
        "mailsi_tehsil": "Mailsi Tehsil",
        "vehari_tehsil": "Vehari Tehsil",
    }
    for key in ("vehari_district", "mailsi_tehsil", "vehari_tehsil"):
        c = cap["callouts"][key]
        icu_rate = (
            "—" if c["icu_required_rate_pct"] is None else f"{c['icu_required_rate_pct']:.2f}%"
        )
        rd_rate = (
            "—" if c["readmission_rate_pct"] is None else f"{c['readmission_rate_pct']:.2f}%"
        )
        lines.append(
            f"| {callout_labels[key]} | {c['facility_count']} | {c['visit_count']} | "
            f"{c['icu_required_count']} | {icu_rate} | "
            f"{c['readmitted_30d_count']} | {rd_rate} | {c['total_beds']} | "
            f"{c['icu_beds']} |"
        )
    lines.append("")
    lines.append("### Vehari / Mailsi Facility Detail")
    lines.append("")
    lines.append(
        "| Facility | Tehsil | Visits | ICU Required | ICU Rate % | "
        "Readmitted 30d | Readmission Rate % |"
    )
    lines.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: |")
    for d in cap["vehari_mailsi_facilities"]:
        icu_rate = (
            "—"
            if d["icu_required_rate_pct"] is None
            else f"{d['icu_required_rate_pct']:.2f}%"
        )
        rd_rate = (
            "—"
            if d["readmission_rate_pct"] is None
            else f"{d['readmission_rate_pct']:.2f}%"
        )
        lines.append(
            f"| {d['facility_id']} — {d['facility_name']} | {d['tehsil']} | "
            f"{d['visit_count']} | {d['icu_required_count']} | {icu_rate} | "
            f"{d['readmitted_30d_count']} | {rd_rate} |"
        )
    lines.append("")
    lines.append("### District Rollup")
    lines.append("")
    lines.append(
        "| District | Facilities | Visits | ICU Required | ICU Rate % | "
        "Readmitted 30d | Readmission Rate % |"
    )
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for d in cap["by_district"]:
        lines.append(
            f"| {d['district']} | {d['facility_count']} | {d['visit_count']} | "
            f"{d['icu_required_count']} | {d['icu_required_rate_pct']:.2f}% | "
            f"{d['readmitted_30d_count']} | {d['readmission_rate_pct']:.2f}% |"
        )
    lines.append("")

    lines.append("## Procurement: Lot 1 & Lot 2 Vendor Bid Summary")
    lines.append("")
    lines.append(
        f"- Total bids: **{proc['total_bids']}**; responsive: "
        f"**{proc['responsive_count']}** ({proc['responsive_rate_pct']:.2f}%); "
        f"non-responsive: **{proc['non_responsive_count']}**"
    )
    lines.append(
        f"- Total bid value: **Rs. {proc['total_bid_value_pkr_million']:,.2f} M** "
        f"(Responsive: Rs. {proc['responsive_bid_value_pkr_million']:,.2f} M; "
        f"Non-Responsive: Rs. {proc['non_responsive_bid_value_pkr_million']:,.2f} M)"
    )
    lines.append(
        f"- Knockdown pass: **{proc['knockdown_pass_count']}**; "
        f"fail: **{proc['knockdown_fail_count']}**"
    )
    lines.append("")
    lines.append(
        "| Lot | Bids | Responsive | Non-Responsive | Responsive % | "
        "Total Bid (Rs. M) | Responsive Bid (Rs. M) | Non-Responsive Bid (Rs. M) |"
    )
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for d in proc["by_lot"]:
        lines.append(
            f"| {d['lot']} | {d['bid_count']} | {d['responsive_count']} | "
            f"{d['non_responsive_count']} | "
            f"{d['responsive_rate_pct'] if d['responsive_rate_pct'] is not None else 0:.2f}% | "
            f"{d['total_bid_value_pkr_million']:.2f} | "
            f"{d['responsive_bid_value_pkr_million']:.2f} | "
            f"{d['non_responsive_bid_value_pkr_million']:.2f} |"
        )
    lines.append("")

    lines.append("## Reconciliation Summary")
    lines.append("")
    lines.append(
        f"Checks passed: "
        f"{sum(c['status'] == 'PASS' for c in audit['reconciliation']['checks'])}/"
        f"{len(audit['reconciliation']['checks'])} — "
        f"**{'PASS' if audit['reconciliation']['all_passed'] else 'FAIL'}**"
    )
    lines.append("")
    lines.append("| Check | Expected | Actual | Abs Diff | Status |")
    lines.append("| :--- | ---: | ---: | ---: | :---: |")
    for c in audit["reconciliation"]["checks"]:
        lines.append(
            f"| {c['name']} | {c['expected']:.4f} | {c['actual']:.4f} | "
            f"{c['abs_difference']:.4f} | {c['status']} |"
        )
    lines.append("")
    return "\n".join(lines)


def print_summary(audit: dict[str, Any]) -> None:
    print("=" * 112)
    print("MEDIFUND AI — Milestone 4 Supply-Chain, Capacity & Procurement Analytics")
    print("=" * 112)
    sc = audit["supply_chain"]
    cap = audit["capacity"]
    proc = audit["procurement"]
    print(
        f"Supply-chain: SKUs={sc['sku_count']} reorder_alerts={sc['reorder_alert_count']} "
        f"movements={sc['total_stock_movement_count']} "
        f"value_pkr={sc['total_stock_movement_value_pkr']:.2f}"
    )
    print("Top at-risk SKUs:")
    print("| Rank | SKU | Stock | Reorder Point | Shortfall % | Lead Days |")
    print("| ---: | :--- | ---: | ---: | ---: | ---: |")
    for i, d in enumerate(sc["top_at_risk_skus"][:5], start=1):
        sf = (
            "—"
            if d["reorder_shortfall_pct"] is None
            else f"{d['reorder_shortfall_pct']:.2f}%"
        )
        print(
            f"| {i} | {d['sku']} | {d['stock_on_hand']} | "
            f"{d['reorder_point']} | {sf} | {d['lead_time_days']} |"
        )
    print()
    print(
        f"Capacity: visits={cap['total_visits']} icu={cap['total_icu_required']} "
        f"({cap['icu_required_rate_pct']:.2f}%) readmitted_30d="
        f"{cap['total_readmitted_30d']} ({cap['readmission_rate_pct']:.2f}%)"
    )
    vc = cap["callouts"]["vehari_district"]
    mc = cap["callouts"]["mailsi_tehsil"]
    print(
        f"Vehari district: visits={vc['visit_count']} icu={vc['icu_required_count']} "
        f"readmitted={vc['readmitted_30d_count']}; Mailsi tehsil: "
        f"visits={mc['visit_count']} icu={mc['icu_required_count']} "
        f"readmitted={mc['readmitted_30d_count']}"
    )
    print(
        f"Procurement: bids={proc['total_bids']} responsive={proc['responsive_count']} "
        f"non_responsive={proc['non_responsive_count']} "
        f"bid_total_rs_m={proc['total_bid_value_pkr_million']:.4f}"
    )
    for d in proc["by_lot"]:
        print(
            f"  {d['lot']}: bids={d['bid_count']} responsive={d['responsive_count']} "
            f"non_responsive={d['non_responsive_count']} "
            f"responsive_rs_m={d['responsive_bid_value_pkr_million']:.2f} "
            f"non_responsive_rs_m={d['non_responsive_bid_value_pkr_million']:.2f}"
        )
    print()
    rec = audit["reconciliation"]
    print(
        f"Data quality FK match master: "
        f"{'PASS' if audit['data_quality']['all_fk_match_master'] else 'FAIL'}"
    )
    print(
        f"Reconciliation: {'PASS' if rec['all_passed'] else 'FAIL'} "
        f"({sum(c['status'] == 'PASS' for c in rec['checks'])}/"
        f"{len(rec['checks'])} checks passed)"
    )
    if rec["failed_checks"]:
        print("FAILED CHECKS: " + ", ".join(rec["failed_checks"]))


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--clean-dir",
        type=Path,
        default=DEFAULT_CLEAN_DIR,
        help="Directory with canonical clean CSVs",
    )
    parser.add_argument(
        "--master-dir",
        type=Path,
        default=DEFAULT_MASTER_DIR,
        help="Directory with master allow-list CSVs",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Directory for ops_analytics.json and ops_analytics.md",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=TOLERANCE,
        help="Reconciliation tolerance (default 0.01)",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    fac, sku, sm, hv, vb = load_tables(args.clean_dir)
    master_keys = _load_master_keys(args.master_dir)
    audit = build_analytics(
        fac,
        sku,
        sm,
        hv,
        vb,
        clean_dir=args.clean_dir,
        master_dir=args.master_dir,
        master_keys=master_keys,
        tolerance=args.tolerance,
    )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "ops_analytics.json"
    md_path = out_dir / "ops_analytics.md"
    json_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(audit), encoding="utf-8")

    print_summary(audit)
    print(f"JSON: {json_path}")
    print(f"Markdown: {md_path}")
    return 0 if audit["reconciliation"]["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
