"""Milestone 2 tests: entity-scoped CSV / XLSX / PDF + OCR ingestion."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
MASTER_DIR = ROOT / "data" / "master"

sys.path.insert(0, str(SCRIPTS_DIR))
import ingest_entities  # noqa: E402
from canonical_schema import SCHEMAS  # noqa: E402


VISIT_COLUMNS = SCHEMAS["hospital_visits.csv"]


def _write_csv(path: Path, columns: list[str], rows: list[list[str]]) -> None:
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False)


def _make_minimal_pdf(path: Path, lines: list[str]) -> None:
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    if lines:
        content_lines = ["BT", "/F1 10 Tf", "40 750 Td", "12 TL"]
        for line in lines:
            content_lines.append(f"({esc(line)}) Tj")
            content_lines.append("T*")
        content_lines.append("ET")
        content = "\n".join(content_lines)
    else:
        content = "BT ET"
    content_bytes = content.encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            f"<< /Length {len(content_bytes)} >>\nstream\n".encode("latin-1")
            + content_bytes
            + b"\nendstream"
        ),
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for num, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{num} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_offset = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )
    path.write_bytes(bytes(out))


def test_csv_messy_upload_prunes_extra_cols_filters_entities_and_dedupes(
    tmp_path: Path,
) -> None:
    fixture = tmp_path / "messy_visits.csv"
    columns = [
        "Visit ID",
        "Facility Code",
        "Date of Visit",
        "Department",
        "Admission Type",
        "Severity",
        "Length of Stay",
        "ICU Required",
        "Oxygen Units",
        "Readmitted 30d",
        "Notes",
        "Internal Code",
    ]
    rows = [
        [
            "PK-VIS-9001", "PK-FAC-001", "2026-07-15", "Emergency", "OPD",
            "Mild", "1", "No", "2", "No", "note1", "x1",
        ],
        [  # exact duplicate row
            "PK-VIS-9001", "PK-FAC-001", "2026-07-15", "Emergency", "OPD",
            "Mild", "1", "No", "2", "No", "note1", "x1",
        ],
        [
            "PK-VIS-9002", "PK-FAC-002", "15/07/2026", "General Medicine",
            "Inpatient", "Mild", "3", "No", "5", "No", "note2", "x2",
        ],
        [  # same PK, later row should win
            "PK-VIS-9002", "PK-FAC-002", "2026-07-16", "General Medicine",
            "Inpatient", "Severe", "4", "Yes", "10", "No", "note3", "x3",
        ],
        [  # non-project ID
            "BAD-ID", "PK-FAC-001", "2026-07-17", "Emergency", "OPD",
            "Mild", "1", "No", "0", "No", "note4", "x4",
        ],
        [  # valid prefix but unknown master facility FK
            "PK-VIS-9003", "PK-FAC-999", "2026-07-18", "Emergency", "OPD",
            "Mild", "1", "No", "0", "No", "note5", "x5",
        ],
        [  # unparseable core date
            "PK-VIS-9004", "PK-FAC-001", "not-a-date", "Emergency", "OPD",
            "Mild", "1", "No", "0", "No", "note6", "x6",
        ],
    ]
    _write_csv(fixture, columns, rows)

    out_dir = tmp_path / "clean_out"
    audit = ingest_entities.ingest_files(
        [fixture], master_dir=MASTER_DIR, out_dir=out_dir
    )

    assert audit["rows_in"] == 7
    assert audit["rows_out"] == 2
    assert audit["dropped_invalid_id_count"] == 1
    assert audit["dropped_fk_count"] == 1
    assert audit["dropped_unparseable_date_count"] == 1
    assert audit["dropped_exact_duplicate_count"] == 1
    assert audit["dropped_pk_duplicate_count"] == 1
    assert "Notes" in audit["unmapped"]
    assert "Internal Code" in audit["unmapped"]

    out_csv = out_dir / "hospital_visits.csv"
    assert out_csv.is_file()
    df = pd.read_csv(out_csv, dtype=str, keep_default_na=False)
    assert list(df.columns) == VISIT_COLUMNS  # zero extra columns
    assert set(df["visit_id"]) == {"PK-VIS-9001", "PK-VIS-9002"}

    row1 = df.set_index("visit_id").loc["PK-VIS-9001"]
    assert row1["visit_date"] == "2026-07-15"
    row2 = df.set_index("visit_id").loc["PK-VIS-9002"]
    assert row2["visit_date"] == "2026-07-16"  # standardized ISO
    assert row2["severity"] == "Severe"  # kept latest duplicate PK row
    assert row2["icu_required"] == "Yes"

    audit_file = out_dir / "ingestion_audit.json"
    assert audit_file.is_file()
    saved = json.loads(audit_file.read_text(encoding="utf-8"))
    assert saved["rows_in"] == 7
    assert saved["rows_out"] == 2
    assert saved["dropped_fk_count"] == 1
    assert saved["unmapped_count"] == len(saved["unmapped"]) >= 2


def test_xlsx_all_sheets_are_traversed(tmp_path: Path) -> None:
    from openpyxl import Workbook

    workbook_path = tmp_path / "multi_sheet.xlsx"
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "VisitsA"
    ws1.append(VISIT_COLUMNS)
    ws1.append([
        "PK-VIS-9301", "PK-FAC-001", "2026-08-01", "Emergency", "OPD",
        "Mild", "1", "No", "2", "No",
    ])
    ws2 = wb.create_sheet("VisitsB")
    ws2.append([c.upper() for c in VISIT_COLUMNS])
    ws2.append([
        "PK-VIS-9302", "PK-FAC-002", "2026-08-02", "General Medicine",
        "Inpatient", "Moderate", "2", "No", "3", "No",
    ])
    ws3 = wb.create_sheet("Junk")
    ws3.append(["foo", "bar"])
    ws3.append(["baz", "qux"])
    wb.save(workbook_path)

    out_dir = tmp_path / "clean_out"
    audit = ingest_entities.ingest_files(
        [workbook_path], master_dir=MASTER_DIR, out_dir=out_dir
    )

    parts = [b["part"] for b in audit["files"][0]["blocks"]]
    assert "sheet:VisitsA" in parts
    assert "sheet:VisitsB" in parts
    assert "sheet:Junk" in parts
    assert audit["rows_in"] == 3  # 1 + 1 + 1 data rows across all sheets
    assert audit["rows_out"] == 2

    df = pd.read_csv(out_dir / "hospital_visits.csv", dtype=str, keep_default_na=False)
    assert list(df.columns) == VISIT_COLUMNS
    assert set(df["visit_id"]) == {"PK-VIS-9301", "PK-VIS-9302"}


def test_pdf_embedded_text_table_extraction(tmp_path: Path) -> None:
    pdf_path = tmp_path / "visits_report.pdf"
    header = "|".join(VISIT_COLUMNS)
    rows = [
        "|".join([
            "PK-VIS-9401", "PK-FAC-001", "2026-09-01", "Emergency", "OPD",
            "Mild", "1", "No", "2", "No",
        ]),
        "|".join([
            "PK-VIS-9402", "PK-FAC-002", "2026-09-02", "General Medicine",
            "Inpatient", "Moderate", "2", "No", "3", "No",
        ]),
    ]
    _make_minimal_pdf(pdf_path, [header, *rows])

    out_dir = tmp_path / "clean_out"
    audit = ingest_entities.ingest_files(
        [pdf_path], master_dir=MASTER_DIR, out_dir=out_dir
    )
    assert audit["rows_in"] == 2
    assert audit["rows_out"] == 2

    df = pd.read_csv(out_dir / "hospital_visits.csv", dtype=str, keep_default_na=False)
    assert list(df.columns) == VISIT_COLUMNS
    assert set(df["visit_id"]) == {"PK-VIS-9401", "PK-VIS-9402"}


def test_scanned_pdf_routes_to_ocr_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_path = tmp_path / "scanned_blank.pdf"
    _make_minimal_pdf(pdf_path, [])

    ocr_text = "\n".join(
        [
            "|".join(VISIT_COLUMNS),
            "|".join([
                "PK-VIS-9501", "PK-FAC-001", "2026-10-01", "Emergency", "OPD",
                "Mild", "1", "No", "2", "No",
            ]),
        ]
    )
    calls: list[int] = []

    def fake_ocr_page(page: object) -> str:
        calls.append(1)
        return ocr_text

    monkeypatch.setattr(ingest_entities, "_ocr_page", fake_ocr_page)

    out_dir = tmp_path / "clean_out"
    audit = ingest_entities.ingest_files(
        [pdf_path], master_dir=MASTER_DIR, out_dir=out_dir
    )
    assert calls, "OCR fallback should be invoked for empty-text PDF page"
    assert audit["rows_in"] == 1
    assert audit["rows_out"] == 1
    block = audit["files"][0]["blocks"][0]
    assert block["extraction"]["ocr_attempted"] is True
    assert block["extraction"]["ocr_success"] is True
    assert block["part"].startswith("page:1:ocr")

    df = pd.read_csv(out_dir / "hospital_visits.csv", dtype=str, keep_default_na=False)
    assert list(df.columns) == VISIT_COLUMNS
    assert df.loc[0, "visit_id"] == "PK-VIS-9501"


def test_cli_ingests_and_writes_audit(tmp_path: Path) -> None:
    fixture = tmp_path / "cli_upload.csv"
    columns = VISIT_COLUMNS + ["Extra Col"]
    _write_csv(
        fixture,
        columns,
        [
            [
                "PK-VIS-9601", "PK-FAC-001", "2026-11-01", "Emergency", "OPD",
                "Mild", "1", "No", "2", "No", "extra",
            ]
        ],
    )
    out_dir = tmp_path / "cli_out"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "ingest_entities.py"),
            str(fixture),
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
    assert "rows_in=1 rows_out=1" in result.stdout
    assert (out_dir / "hospital_visits.csv").is_file()
    audit = json.loads((out_dir / "ingestion_audit.json").read_text(encoding="utf-8"))
    assert audit["rows_in"] == 1
    assert audit["rows_out"] == 1
    assert audit["unmapped"] == ["Extra Col"]
