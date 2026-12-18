"""Milestone 5 tests: verified executive summary & clean hand-off bundle."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
REPORTS_DIR = ROOT / "reports"
CLEAN_DIR = ROOT / "data" / "clean"
MASTER_DIR = ROOT / "data" / "master"

sys.path.insert(0, str(SCRIPTS_DIR))
import build_handoff_bundle  # noqa: E402
import canonical_schema  # noqa: E402
import generate_executive_summary  # noqa: E402


@pytest.fixture(scope="module")
def summary_outputs(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out_dir = tmp_path_factory.mktemp("executive_summary")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "generate_executive_summary.py"),
            "--reports-dir",
            str(REPORTS_DIR),
            "--out-dir",
            str(out_dir),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    md_path = out_dir / "executive_summary.md"
    docx_path = out_dir / "executive_summary.docx"
    ver_path = out_dir / "executive_summary_verification.json"
    assert md_path.is_file()
    assert docx_path.is_file()
    assert ver_path.is_file()
    return {
        "markdown": md_path.read_text(encoding="utf-8"),
        "docx_path": docx_path,
        "verification": json.loads(ver_path.read_text(encoding="utf-8")),
        "stdout": result.stdout,
        "out_dir": out_dir,
    }


@pytest.fixture(scope="module")
def source_reports() -> dict:
    budget = json.loads(
        (REPORTS_DIR / "budget_audit.json").read_text(encoding="utf-8")
    )
    ops = json.loads(
        (REPORTS_DIR / "ops_analytics.json").read_text(encoding="utf-8")
    )
    return {"budget_audit": budget, "ops_analytics": ops}


def _resolve(data, path):
    current = data
    for part in path.split("."):
        if isinstance(current, list):
            current = current[int(part)]
        else:
            current = current[part]
    return current


def _resolve_source(verification, source_report):
    if source_report.endswith("budget_audit.json"):
        return "budget_audit"
    if source_report.endswith("ops_analytics.json"):
        return "ops_analytics"
    raise AssertionError(f"Unexpected source report {source_report}")


def test_executive_summary_files_and_figures_verified(
    summary_outputs: dict, source_reports: dict
) -> None:
    verification = summary_outputs["verification"]
    markdown = summary_outputs["markdown"]

    assert verification["all_figures_verified"] is True
    assert verification["total_figures"] == verification["verified_figures"]
    assert verification["total_figures"] >= 150
    assert verification["headline_figures_count"] >= 50
    assert len(verification["headline_figure_ids"]) == verification["headline_figures_count"]
    assert verification["checks"] == {
        "all_figures_traceable": True,
        "budget_reconciliation_passed": True,
        "ops_reconciliation_passed": True,
        "all_fk_match_master": True,
        "docx_generated": True,
    }
    assert verification["summary_markdown"] == "executive_summary.md"
    assert verification["summary_docx"] == "executive_summary.docx"

    sources = verification["sources"]
    for key, report_key in (
        ("budget_audit", "budget_audit"),
        ("ops_analytics", "ops_analytics"),
    ):
        checks = source_reports[report_key]["reconciliation"]["checks"]
        assert sources[key]["checks_total"] == len(checks)
        assert sources[key]["checks_passed"] == sum(
            1 for c in checks if c["status"] == "PASS"
        )
        assert sources[key]["reconciliation_all_passed"] is True
        assert sources[key]["failed_checks"] == []

    # Every registered figure re-resolves to its source report JSON value,
    # formats identically, and appears in the Markdown summary.
    for fig in verification["figures"]:
        report = source_reports[_resolve_source(verification, fig["source_report"])]
        if fig["derived"]:
            derivation = fig["derivation"]
            target = _resolve(report, derivation["path"])
            kind = derivation["kind"]
            if kind == "length":
                expected_value = len(target)
            elif kind == "count_where":
                expected_value = sum(
                    1
                    for item in target
                    if str(item.get(derivation["field"]))
                    == str(derivation["equals"])
                )
            elif kind == "sum_field":
                expected_value = sum(
                    float(item.get(derivation["field"], 0) or 0)
                    for item in target
                )
            else:
                raise AssertionError(f"Unknown derivation kind {kind}")
        else:
            expected_value = _resolve(report, fig["json_path"])
        assert float(fig["value"]) == pytest.approx(
            float(expected_value), rel=1e-12, abs=1e-9
        ), fig["id"]
        fmt = fig["format"]
        expected_display = generate_executive_summary.format_number(
            float(fig["value"]),
            decimals=fmt["decimals"],
            comma=fmt["comma"],
            scale=fmt["scale"],
            suffix=fmt["suffix"],
        )
        assert fig["formatted_value"] == expected_display, fig["id"]
        assert fig["verification"] == "PASS", fig["id"]
        assert fig["formatted_value"] in markdown, fig["id"]

    # Every headline figure is present in the verification appendix.
    for figure_id in verification["headline_figure_ids"]:
        assert f"`{figure_id}`" in markdown

    # Headline values side-by-side with audit_budget.py / ops_analytics.py.
    expected_headline_strings = [
        "669.8000",
        "684.6000",
        "434.0100",
        "63.40%",
        "250.5900",
        "434.0095",
        "399.8486",
        "362.6477",
        "34.1609",
        "2.8268",
        "1441.2400",
        "887.3000",
        "553.9400",
        "209,712",
        "295,013,840.00",
        "1,800",
        "14",
        "4.73%",
        "6.33%",
        "240",
        "120",
        "4,208.53",
        "2,627.31",
        "1,581.22",
        "64.00%",
        "21/21 (PASS)",
        "23/23 (PASS)",
        "0.01",
    ]
    for text in expected_headline_strings:
        assert text in markdown, text

    # Headline figures reconcile to exact source-report values.
    budget = source_reports["budget_audit"]
    ops = source_reports["ops_analytics"]
    assert budget["totals"]["payable_exposure_pkr_million"] == pytest.approx(
        553.94
    )
    assert ops["procurement"]["total_bid_value_pkr_million"] == pytest.approx(
        4208.53
    )
    assert budget["totals"]["commitment_overrun_row_count"] == 51
    assert ops["capacity"]["callouts"]["vehari_district"]["visit_count"] == 240
    assert ops["capacity"]["callouts"]["mailsi_tehsil"]["visit_count"] == 120


def test_executive_summary_docx_is_valid_and_contains_headline_figures(
    summary_outputs: dict,
) -> None:
    docx_path = summary_outputs["docx_path"]
    with zipfile.ZipFile(docx_path) as zf:
        assert zf.testzip() is None
        names = set(zf.namelist())
        assert {
            "[Content_Types].xml",
            "_rels/.rels",
            "word/document.xml",
            "word/_rels/document.xml.rels",
            "word/styles.xml",
            "docProps/core.xml",
            "docProps/app.xml",
        }.issubset(names)
        document_xml = zf.read("word/document.xml")

    root = ET.fromstring(document_xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    text = "".join(t.text or "" for t in root.findall(".//w:t", ns))
    assert "MEDIFUND AI — Executive Summary" in text
    assert "Executive Snapshot" in text
    assert "Figure Verification Register" in text
    for value in [
        "669.8000",
        "684.6000",
        "434.0100",
        "553.9400",
        "4,208.53",
        "209,712",
        "21/21 (PASS)",
        "23/23 (PASS)",
    ]:
        assert value in text, value
    tables = root.findall(".//w:tbl", ns)
    assert len(tables) >= 10


def test_no_docx_option_skips_docx(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "generate_executive_summary.py"),
            "--reports-dir",
            str(REPORTS_DIR),
            "--out-dir",
            str(tmp_path),
            "--no-docx",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert (tmp_path / "executive_summary.md").is_file()
    assert not (tmp_path / "executive_summary.docx").exists()
    verification = json.loads(
        (tmp_path / "executive_summary_verification.json").read_text(
            encoding="utf-8"
        )
    )
    assert verification["summary_docx"] is None
    assert verification["checks"]["docx_generated"] is False
    assert verification["all_figures_verified"] is True


def test_handoff_bundle_separates_audited_records_from_synthetic_fixtures(
    tmp_path: Path,
) -> None:
    temp_reports = tmp_path / "reports_src"
    temp_reports.mkdir()
    for name in [
        "budget_audit.json",
        "budget_audit.md",
        "ops_analytics.json",
        "ops_analytics.md",
    ]:
        shutil.copy2(REPORTS_DIR / name, temp_reports / name)
    out_dir = tmp_path / "bundle_out"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "build_handoff_bundle.py"),
            "--root",
            str(ROOT),
            "--reports-dir",
            str(temp_reports),
            "--out-dir",
            str(out_dir),
            "--keep-stage",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr

    zip_path = out_dir / "medifund_handoff_bundle.zip"
    stage_dir = out_dir / "medifund_handoff_bundle"
    assert zip_path.is_file()
    assert stage_dir.is_dir()

    with zipfile.ZipFile(zip_path) as zf:
        assert zf.testzip() is None
        names = zf.namelist()
        prefix = "medifund_handoff_bundle/"
        assert all(name.startswith(prefix) for name in names)
        rel_names = {name[len(prefix) :] for name in names}
        assert "MANIFEST.json" in rel_names
        assert "README.md" in rel_names
        assert "requirements.txt" in rel_names
        assert "pytest.ini" in rel_names
        assert "synthetic_fixtures/README.md" in rel_names

        # Synthetic fixtures are isolated: only documentation, no CSVs.
        synthetic_entries = [
            n for n in rel_names if n.startswith("synthetic_fixtures/")
        ]
        assert synthetic_entries == ["synthetic_fixtures/README.md"]
        assert not any(n.endswith(".csv") for n in synthetic_entries)

        # Audited clean data contains exactly the 8 canonical CSVs, byte-identical.
        clean_entries = sorted(
            n[len("audited_data/clean/") :]
            for n in rel_names
            if n.startswith("audited_data/clean/")
        )
        assert clean_entries == sorted(canonical_schema.SCHEMAS.keys())
        for name in canonical_schema.SCHEMAS:
            bundled = zf.read(f"{prefix}audited_data/clean/{name}")
            assert bundled == (CLEAN_DIR / name).read_bytes()

        master_entries = sorted(
            n[len("audited_data/master/") :]
            for n in rel_names
            if n.startswith("audited_data/master/")
        )
        assert master_entries == sorted(canonical_schema.MASTER_FILES)
        for name in canonical_schema.MASTER_FILES:
            bundled = zf.read(f"{prefix}audited_data/master/{name}")
            assert bundled == (MASTER_DIR / name).read_bytes()

        # No stray data folders or build artifacts in the bundle.
        assert not any(n.startswith("data/") for n in rel_names)
        assert not any(
            "__pycache__" in n
            or n.endswith(".pyc")
            or ".venv/" in n
            or ".git/" in n
            for n in rel_names
        )
        assert not any(
            "/" in n[len("audited_data/clean/") :]
            for n in rel_names
            if n.startswith("audited_data/clean/")
        )

        # Required reports included.
        report_entries = {
            n[len("reports/") :]
            for n in rel_names
            if n.startswith("reports/")
        }
        assert {
            "budget_audit.json",
            "budget_audit.md",
            "ops_analytics.json",
            "ops_analytics.md",
            "executive_summary.md",
            "executive_summary.docx",
            "executive_summary_verification.json",
        }.issubset(report_entries)

        # Dashboard files included so the bundled frontend tests stay runnable.
        assert {
            "streamlit_app.py",
            "dashboard_utils.py",
            "app_pages/overview.py",
            "app_pages/finance.py",
            "app_pages/supply_chain.py",
            "app_pages/capacity.py",
            "app_pages/procurement.py",
            "app_pages/assurance.py",
            ".streamlit/config.toml",
        }.issubset(rel_names)

        # Manifest checksums and classification.
        manifest = json.loads(zf.read(f"{prefix}MANIFEST.json"))
        assert manifest["checks"]["dataset_verification"] == "PASS"
        assert manifest["checks"]["dataset_errors"] == []
        assert manifest["checks"]["clean_csvs_schema_locked"] is True
        assert manifest["checks"]["master_allowlists_verified"] is True
        assert (
            manifest["checks"]["executive_summary_all_figures_verified"] is True
        )
        assert (
            manifest["checks"]["synthetic_fixtures_separated_from_audited_records"]
            is True
        )
        assert manifest["counts"]["audited_clean_csvs"] == 8
        assert manifest["counts"]["audited_master_csvs"] == 3
        assert manifest["counts"]["synthetic_fixture_files"] == 1
        assert len(manifest["files"]) == manifest["counts"][
            "total_files_excluding_manifest"
        ]
        manifest_paths = {f["path"] for f in manifest["files"]}
        assert manifest_paths == rel_names - {"MANIFEST.json"}
        for entry in manifest["files"]:
            data = zf.read(f"{prefix}{entry['path']}")
            assert len(data) == entry["size_bytes"]
            import hashlib

            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
            if entry["path"].startswith("audited_data/"):
                assert entry["category"] == "audited_records"
            elif entry["path"].startswith("synthetic_fixtures/"):
                assert entry["category"] == "synthetic_fixtures"
            elif entry["path"].startswith("reports/"):
                assert entry["category"] == "derived_reports"
            elif (
                entry["path"] in {"streamlit_app.py", "dashboard_utils.py"}
                or entry["path"].startswith("app_pages/")
                or entry["path"] == ".streamlit/config.toml"
            ):
                assert entry["category"] == "dashboard_code"

        readme = zf.read(f"{prefix}README.md").decode("utf-8")
        assert "Synthetic Fixture vs. Audited Record Separation" in readme
        synthetic_readme = zf.read(
            f"{prefix}synthetic_fixtures/README.md"
        ).decode("utf-8")
        assert "Isolated From Audited Records" in synthetic_readme

    # Staged directory mirrors the zip contents.
    assert (stage_dir / "MANIFEST.json").is_file()
    assert (stage_dir / "audited_data" / "clean").is_dir()
    assert (stage_dir / "synthetic_fixtures" / "README.md").is_file()
    assert not list((stage_dir / "synthetic_fixtures").glob("*.csv"))


def test_bundle_module_rejects_missing_report_inputs(tmp_path: Path) -> None:
    empty_reports = tmp_path / "empty_reports"
    empty_reports.mkdir()
    with pytest.raises(FileNotFoundError):
        build_handoff_bundle.build_bundle(
            ROOT, reports_dir=empty_reports, out_dir=tmp_path / "out"
        )
