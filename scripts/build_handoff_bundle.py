"""Milestone 5: Build the clean hand-off archive.

The bundle separates audited records from synthetic fixtures and derived
reports:

- ``audited_data/clean`` + ``audited_data/master``: schema-locked audited CSVs
- ``reports``: reconciled JSON/Markdown outputs and executive summary
- ``scripts`` + ``tests`` + ``requirements.txt``: reproducible pipeline/tests
- ``streamlit_app.py`` + ``dashboard_utils.py`` + ``app_pages/`` +
  ``.streamlit/config.toml``: read-only Streamlit analytics dashboard
- ``synthetic_fixtures``: documentation-only isolation area; pytest fixtures
  are generated in temporary directories at runtime and never mixed with
  audited records.

A SHA-256 ``MANIFEST.json`` classifies every bundled file.  The bundle is
staged under the output directory and zipped as
``medifund_handoff_bundle.zip``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import generate_executive_summary  # noqa: E402
import verify_datasets  # noqa: E402

REPORT_FILES = [
    "budget_audit.json",
    "budget_audit.md",
    "ops_analytics.json",
    "ops_analytics.md",
    "executive_summary.md",
    "executive_summary.docx",
    "executive_summary_verification.json",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _bundle_readme(
    *,
    bundle_name: str,
    generated_at: str,
    clean_count: int,
    master_count: int,
    report_count: int,
    script_count: int,
    test_count: int,
    dashboard_count: int,
) -> str:
    lines = [
        "# MEDIFUND AI — Clean Hand-Off Bundle",
        "",
        f"Generated: {generated_at}",
        "",
        "## Contents & Classification",
        "",
        f"- `audited_data/clean/` — {clean_count} schema-locked canonical audited CSVs.",
        f"- `audited_data/master/` — {master_count} master allow-list CSVs used for entity-scoped filtering.",
        f"- `reports/` — {report_count} reconciled report files (JSON, Markdown, DOCX executive summary + verification register).",
        f"- `scripts/` — {script_count} reproducible pipeline scripts.",
        f"- `streamlit_app.py`, `dashboard_utils.py`, `app_pages/`, `.streamlit/config.toml` — {dashboard_count} Streamlit dashboard files.",
        f"- `tests/` — {test_count} regression test modules; synthetic CSV/XLSX/PDF fixtures are generated only in temporary pytest directories at runtime.",
        "- `synthetic_fixtures/` — reserved isolation area; contains documentation only and never holds audited records.",
        "- `MANIFEST.json` — SHA-256 checksums and classification for every bundled file (manifest itself excluded from the file list).",
        "",
        "## Synthetic Fixture vs. Audited Record Separation",
        "",
        "- Audited records live only under `audited_data/clean/` and `audited_data/master/` and are byte-identical copies of the verified repository CSVs.",
        "- Derived reports live only under `reports/`.",
        "- No synthetic fixture rows are written into `audited_data/`; tests create fixtures in temporary directories and this bundle keeps `synthetic_fixtures/` separate.",
        "",
        "## Reproduction Commands",
        "",
        "```powershell",
        "python scripts/verify_datasets.py",
        "python scripts/ingest_entities.py <upload-file> --master-dir data/master --out-dir data/clean",
        "python scripts/audit_budget.py",
        "python scripts/ops_analytics.py",
        "python scripts/generate_executive_summary.py",
        "python scripts/build_handoff_bundle.py",
        "python -m pytest -v",
        "streamlit run streamlit_app.py",
        "```",
        "",
    ]
    return "\n".join(lines)


def _synthetic_fixtures_readme() -> str:
    return "\n".join(
        [
            "# Synthetic Fixtures — Isolated From Audited Records",
            "",
            "This directory is reserved exclusively for synthetic test fixtures.",
            "",
            "- Audited records are stored only in `audited_data/clean/` and `audited_data/master/`.",
            "- Regression tests generate synthetic CSV, XLSX, and PDF fixtures in temporary pytest directories at runtime.",
            "- Synthetic rows are never merged into `audited_data/clean/` or any audited report.",
            "- No audited record is stored in this directory.",
            "",
        ]
    )


def build_bundle(
    root: Path | str = ROOT,
    *,
    reports_dir: Path | str | None = None,
    out_dir: Path | str | None = None,
    bundle_name: str = "medifund_handoff_bundle",
    keep_stage: bool = False,
) -> dict[str, Any]:
    root = Path(root)
    reports_dir = Path(reports_dir) if reports_dir is not None else root / "reports"
    out_dir = Path(out_dir) if out_dir is not None else reports_dir
    clean_dir = root / "data" / "clean"
    master_dir = root / "data" / "master"
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # 1. Regression gate: canonical datasets must pass Milestone 1 verifier.
    results, errors_global, _master_df = verify_datasets.verify(
        clean_dir, master_dir
    )
    failed = [r for r in results if r.status != "PASS"]
    if errors_global or failed:
        problems = list(errors_global) + [
            f"{r.file}: {', '.join(r.errors) or 'status FAIL'}" for r in failed
        ]
        raise RuntimeError(
            "Dataset verification failed; refusing to build hand-off bundle: "
            + "; ".join(problems)
        )

    # 2. Ensure audited report inputs exist and refresh the executive summary.
    missing_reports = [
        name
        for name in ("budget_audit.json", "budget_audit.md", "ops_analytics.json", "ops_analytics.md")
        if not (reports_dir / name).is_file()
    ]
    if missing_reports:
        raise FileNotFoundError(
            f"Missing required reports in {reports_dir}: {', '.join(missing_reports)}"
        )
    summary_result = generate_executive_summary.generate_reports(
        reports_dir, write_docx=True
    )
    verification = summary_result["verification"]
    if not verification["all_figures_verified"]:
        raise RuntimeError(
            "Executive summary figure verification failed; refusing to bundle"
        )

    # 3. Stage the clean bundle layout.  By default staging happens in a
    # temporary directory (cleaned after zipping) so duplicate test modules
    # are never left inside the repository where pytest would collect them.
    out_dir.mkdir(parents=True, exist_ok=True)
    temp_parent: Path | None = None
    if keep_stage:
        stage_root = out_dir / bundle_name
        if stage_root.exists():
            shutil.rmtree(stage_root)
        stage_root.mkdir(parents=True)
    else:
        temp_parent = Path(tempfile.mkdtemp(prefix=f"{bundle_name}_"))
        stage_root = temp_parent / bundle_name
        stage_root.mkdir(parents=True)

    entries: list[dict[str, Any]] = []

    def register_file(dest: Path, dest_rel: str, category: str, subcategory: str) -> None:
        entries.append(
            {
                "path": dest_rel,
                "category": category,
                "subcategory": subcategory,
                "size_bytes": dest.stat().st_size,
                "sha256": sha256_file(dest),
            }
        )

    def copy_bundled(
        source: Path, dest_rel: str, category: str, subcategory: str
    ) -> None:
        dest = stage_root / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        if sha256_file(source) != sha256_file(dest):
            raise RuntimeError(f"Copy checksum mismatch for {source}")
        register_file(dest, dest_rel, category, subcategory)

    clean_files = sorted(clean_dir.glob("*.csv"))
    master_files = sorted(master_dir.glob("*.csv"))
    if len(clean_files) != len(verify_datasets.SCHEMAS):
        raise RuntimeError(
            f"Expected {len(verify_datasets.SCHEMAS)} clean CSVs, found {len(clean_files)}"
        )
    if len(master_files) != len(verify_datasets.MASTER_FILES):
        raise RuntimeError(
            f"Expected {len(verify_datasets.MASTER_FILES)} master CSVs, found {len(master_files)}"
        )

    for path in clean_files:
        copy_bundled(
            path,
            f"audited_data/clean/{path.name}",
            "audited_records",
            "clean_csv",
        )
    for path in master_files:
        copy_bundled(
            path,
            f"audited_data/master/{path.name}",
            "audited_records",
            "master_allowlist",
        )
    for name in REPORT_FILES:
        source = reports_dir / name
        if not source.is_file():
            raise FileNotFoundError(f"Missing report file for bundle: {source}")
        copy_bundled(
            source,
            f"reports/{name}",
            "derived_reports",
            Path(name).suffix.lstrip(".") or "report",
        )
    script_files = sorted((root / "scripts").glob("*.py"))
    for path in script_files:
        copy_bundled(
            path,
            f"scripts/{path.name}",
            "pipeline_code",
            "script",
        )
    test_files = sorted((root / "tests").glob("*.py"))
    for path in test_files:
        copy_bundled(
            path,
            f"tests/{path.name}",
            "test_code",
            "generates_synthetic_fixtures_at_runtime",
        )
    requirements_path = root / "requirements.txt"
    if requirements_path.is_file():
        copy_bundled(
            requirements_path,
            "requirements.txt",
            "documentation",
            "dependency_manifest",
        )
    pytest_ini_path = root / "pytest.ini"
    if pytest_ini_path.is_file():
        copy_bundled(
            pytest_ini_path,
            "pytest.ini",
            "pipeline_code",
            "test_configuration",
        )
    dashboard_files = [
        root / "streamlit_app.py",
        root / "dashboard_utils.py",
        *sorted((root / "app_pages").glob("*.py")),
    ]
    for path in dashboard_files:
        if not path.is_file():
            raise FileNotFoundError(f"Missing dashboard file for bundle: {path}")
        copy_bundled(
            path,
            path.relative_to(root).as_posix(),
            "dashboard_code",
            "frontend",
        )
    theme_path = root / ".streamlit" / "config.toml"
    if not theme_path.is_file():
        raise FileNotFoundError(f"Missing dashboard theme for bundle: {theme_path}")
    copy_bundled(
        theme_path,
        ".streamlit/config.toml",
        "dashboard_code",
        "theme",
    )

    # Synthetic fixture isolation documentation.
    synthetic_readme = stage_root / "synthetic_fixtures" / "README.md"
    synthetic_readme.parent.mkdir(parents=True, exist_ok=True)
    synthetic_readme.write_text(_synthetic_fixtures_readme(), encoding="utf-8")
    register_file(
        synthetic_readme,
        "synthetic_fixtures/README.md",
        "synthetic_fixtures",
        "isolation_documentation",
    )

    # Root README (counts derived from actually staged files).
    clean_count = sum(1 for e in entries if e["subcategory"] == "clean_csv")
    master_count = sum(1 for e in entries if e["subcategory"] == "master_allowlist")
    report_count = sum(1 for e in entries if e["category"] == "derived_reports")
    script_count = sum(
        1
        for e in entries
        if e["category"] == "pipeline_code" and e["subcategory"] == "script"
    )
    test_count = sum(1 for e in entries if e["category"] == "test_code")
    dashboard_count = sum(
        1 for e in entries if e["category"] == "dashboard_code"
    )
    bundle_readme = stage_root / "README.md"
    bundle_readme.write_text(
        _bundle_readme(
            bundle_name=bundle_name,
            generated_at=generated_at,
            clean_count=clean_count,
            master_count=master_count,
            report_count=report_count,
            script_count=script_count,
            test_count=test_count,
            dashboard_count=dashboard_count,
        ),
        encoding="utf-8",
    )
    register_file(bundle_readme, "README.md", "documentation", "bundle_guide")

    entries.sort(key=lambda e: e["path"])
    category_counts: dict[str, int] = {}
    for entry in entries:
        category_counts[entry["category"]] = (
            category_counts.get(entry["category"], 0) + 1
        )

    manifest: dict[str, Any] = {
        "bundle_name": bundle_name,
        "generated_at": generated_at,
        "root_folder": bundle_name,
        "description": (
            "Clean MEDIFUND AI hand-off bundle separating audited records, "
            "derived reports, pipeline/test/dashboard code, and "
            "synthetic-fixture isolation."
        ),
        "classification": {
            "audited_records": [
                "audited_data/clean/*.csv",
                "audited_data/master/*.csv",
            ],
            "derived_reports": ["reports/*"],
            "pipeline_code": ["scripts/*.py", "pytest.ini", "requirements.txt"],
            "dashboard_code": [
                "streamlit_app.py",
                "dashboard_utils.py",
                "app_pages/*.py",
                ".streamlit/config.toml",
            ],
            "test_code": ["tests/*.py"],
            "synthetic_fixtures": ["synthetic_fixtures/README.md"],
            "documentation": ["README.md"],
        },
        "counts": {
            "audited_clean_csvs": clean_count,
            "audited_master_csvs": master_count,
            "derived_report_files": report_count,
            "pipeline_scripts": script_count,
            "dashboard_files": dashboard_count,
            "test_files": test_count,
            "synthetic_fixture_files": sum(
                1 for e in entries if e["category"] == "synthetic_fixtures"
            ),
            "total_files_excluding_manifest": len(entries),
            "by_category": dict(sorted(category_counts.items())),
        },
        "checks": {
            "dataset_verification": "PASS",
            "dataset_errors": [],
            "clean_csvs_schema_locked": True,
            "master_allowlists_verified": True,
            "executive_summary_all_figures_verified": bool(
                verification["all_figures_verified"]
            ),
            "executive_summary_total_figures": verification["total_figures"],
            "executive_summary_verified_figures": verification[
                "verified_figures"
            ],
            "synthetic_fixtures_separated_from_audited_records": True,
        },
        "files": entries,
    }
    manifest_path = stage_root / "MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # 4. Create deterministic-path zip archive.
    zip_path = out_dir / f"{bundle_name}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(stage_root.rglob("*")):
            if not path.is_file():
                continue
            arcname = f"{bundle_name}/{path.relative_to(stage_root).as_posix()}"
            zf.write(path, arcname)

    kept_stage_dir = stage_root if keep_stage else None
    if temp_parent is not None:
        shutil.rmtree(temp_parent, ignore_errors=True)

    return {
        "bundle_name": bundle_name,
        "stage_dir": kept_stage_dir,
        "zip_path": zip_path,
        "zip_size_bytes": zip_path.stat().st_size,
        "zip_sha256": sha256_file(zip_path),
        "manifest": manifest,
        "summary_result": summary_result,
    }


def print_summary(result: dict[str, Any]) -> None:
    manifest = result["manifest"]
    print("=" * 108)
    print("MEDIFUND AI — Milestone 5 Clean Hand-Off Bundle")
    print("=" * 108)
    print("| Category | Files |")
    print("| :--- | ---: |")
    for category, count in manifest["counts"]["by_category"].items():
        print(f"| {category} | {count} |")
    print(
        f"| total (excluding MANIFEST.json) | "
        f"{manifest['counts']['total_files_excluding_manifest']} |"
    )
    print()
    print(
        f"Dataset verification: {manifest['checks']['dataset_verification']} | "
        f"executive summary figures verified: "
        f"{manifest['checks']['executive_summary_verified_figures']}/"
        f"{manifest['checks']['executive_summary_total_figures']} "
        f"(all={manifest['checks']['executive_summary_all_figures_verified']}) | "
        f"synthetic fixtures separated: "
        f"{manifest['checks']['synthetic_fixtures_separated_from_audited_records']}"
    )
    print(
        f"Stage dir: {result['stage_dir'] or 'temporary (cleaned after zip)'}"
    )
    print(
        f"Archive: {result['zip_path']} "
        f"({result['zip_size_bytes']:,} bytes, sha256={result['zip_sha256']})"
    )


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--reports-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--bundle-name", default="medifund_handoff_bundle")
    parser.add_argument(
        "--keep-stage",
        action="store_true",
        help="Keep the exploded staging directory next to the zip archive",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    result = build_bundle(
        args.root,
        reports_dir=args.reports_dir,
        out_dir=args.out_dir,
        bundle_name=args.bundle_name,
        keep_stage=args.keep_stage,
    )
    print_summary(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
