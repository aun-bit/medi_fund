"""Entity-scoped upload ingestion for MEDIFUND AI (Milestone 2).

Supports CSV, XLSX/XLS (all worksheets), and PDF (text tables with OCR fallback
for scanned/empty-text pages). Every upload follows the roadmap order:

1. Extract candidate DataFrames from file/sheets/pages.
2. Map headers via aliases into one canonical schema and drop extra columns.
3. Filter entities by project ID regex and master foreign-key allow-lists.
4. Normalize dates/numbers/IDs, deduplicate exact rows, keep latest unique PK.
5. Emit ``ingestion_audit.json`` with rows_in/rows_out/unmapped/dropped_fk_count.

CLI:
    python scripts/ingest_entities.py data/raw/<file> \
        --master-dir data/master --out-dir data/clean
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

# Allow both `python scripts/ingest_entities.py` and test imports.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from canonical_schema import (  # noqa: E402
    CORE_DATE_COLUMNS,
    FOREIGN_KEYS,
    MASTER_FILES,
    NUMERIC_COLUMNS,
    PREFIX_PATTERNS,
    PRIMARY_KEYS,
    SCHEMAS,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MASTER_DIR = ROOT / "data" / "master"
DEFAULT_OUT_DIR = ROOT / "data" / "clean"

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".pdf"}


# ---------------------------------------------------------------------------
# Header normalization and alias mapping
# ---------------------------------------------------------------------------
def _norm_header(name: object) -> str:
    text = str(name).strip().lower().lstrip("\ufeff")
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text


EXPLICIT_ALIASES: dict[str, list[str]] = {
    "facility_id": [
        "facilityid",
        "facility_code",
        "facility_no",
        "facility_number",
        "fac_id",
        "health_facility_id",
        "pk_facility_id",
        "hf_id",
    ],
    "sku": [
        "skuid",
        "sku_id",
        "sku_code",
        "item_code",
        "product_code",
        "stock_keeping_unit",
        "medicine_code",
    ],
    "visit_id": [
        "visitid",
        "visit_code",
        "visit_no",
        "encounter_id",
        "encounterid",
        "patient_visit_id",
    ],
    "order_id": [
        "orderid",
        "movement_id",
        "stock_order_id",
        "order_no",
        "order_code",
        "movement_no",
    ],
    "bid_id": [
        "bidid",
        "bid_no",
        "bid_number",
        "tender_bid_id",
        "vendor_bid_id",
    ],
    "po_id": [
        "poid",
        "po_no",
        "po_number",
        "purchase_order_id",
        "purchase_order_no",
    ],
    "facility_name": ["hospital_name", "name_of_facility", "facility"],
    "district": ["district_name"],
    "tehsil": ["tehsil_name", "sub_district"],
    "province": ["province_name"],
    "level": ["facility_level", "facility_type"],
    "total_beds": ["beds", "total_bed_count"],
    "icu_beds": ["icu_bed_count", "icu_bed"],
    "population_ref": ["population", "population_reference", "catchment_population"],
    "budget_year": ["fiscal_year", "financial_year", "fy"],
    "account_code": ["account", "acct_code", "gl_account", "account_no"],
    "account_head_description": [
        "account_head",
        "account_description",
        "head_of_account",
    ],
    "year_month": ["month", "period", "yyyy_mm", "yearmonth", "month_year"],
    "item_name": [
        "item_description",
        "product_name",
        "medicine_name",
        "description",
    ],
    "category": ["item_category", "group"],
    "supplier": ["manufacturer", "supplier_name", "vendor_name"],
    "unit_cost_pkr": ["unit_price", "unit_cost", "unit_price_pkr"],
    "reorder_point": ["rop", "reorder_level", "re_order_point"],
    "stock_on_hand": ["stock_available", "on_hand"],
    "lead_time_days": ["lead_time", "delivery_lead_time"],
    "visit_date": ["date_of_visit", "encounter_date", "visit_dt"],
    "department": ["dept", "department_name"],
    "admission_type": ["admission"],
    "severity": ["severity_level"],
    "length_of_stay": ["los", "stay_length", "length_of_stay_days"],
    "icu_required": ["icu", "icu_needed"],
    "oxygen_units": ["oxygen", "oxygen_usage"],
    "readmitted_30d": ["readmitted", "readmission_30d", "readmitted_30_days"],
    "order_date": ["order_dt", "movement_date", "ordered_date"],
    "qty": ["quantity", "units", "order_qty"],
    "total_value_pkr": ["total_value", "line_total", "total_value_rs"],
    "status": ["order_status", "bid_status", "state"],
    "lot": ["lot_no", "lot_number"],
    "vendor_name": ["vendor", "contractor_name"],
    "city": ["vendor_city", "location"],
    "knockdown_pass": ["knockdown", "pass", "knockdown_result"],
    "technical_score": ["tech_score", "technical_evaluation_score"],
    "financial_bid_pkr_million": [
        "financial_bid",
        "bid_amount",
        "financial_bid_rs_million",
    ],
    "monthly_release_pkr_million": ["monthly_release"],
    "committed_pkr_million": ["committed", "commitment_pkr_million"],
    "actual_expenditure_pkr_million": [
        "actual_expenditure",
        "actual_spend",
        "expenditure",
    ],
    "uncommitted_release_pkr_million": [
        "uncommitted_release",
        "uncommitted",
    ],
    "po_date": ["po_dt", "purchase_order_date", "invoice_date"],
    "po_value_pkr_million": ["po_value", "purchase_order_value"],
    "paid_pkr_million": ["paid", "paid_amount"],
    "payable_balance_pkr_million": [
        "payable_balance",
        "payable",
        "outstanding_payable",
    ],
    "payment_status": ["payment_state", "paid_status"],
    "last_updated": ["updated_at", "last_update", "update_date"],
    "expiry_date": ["expiry", "exp_date"],
}

_ALIAS_CACHE: dict[str, set[str]] = {}


def _aliases_for(canonical: str) -> set[str]:
    if canonical in _ALIAS_CACHE:
        return _ALIAS_CACHE[canonical]

    names = {canonical}
    if canonical.endswith("_pkr_million"):
        base = canonical[: -len("_pkr_million")]
        names.update(
            {
                f"{base}_pkr_m",
                f"{base}_pkr_millions",
                f"{base}_rs_million",
                f"{base}_rs_millions",
                f"{base}_rs_m",
                f"{base}_million",
                f"{base}_m",
                f"{base}_pkr",
                base,
            }
        )
    elif canonical.endswith("_million"):
        base = canonical[: -len("_million")]
        names.update({f"{base}_m", base})
    elif canonical.endswith("_pkr"):
        base = canonical[: -len("_pkr")]
        names.update({f"{base}_rs", f"{base}_rs_pkr", base})

    names.update(EXPLICIT_ALIASES.get(canonical, []))
    result = {_norm_header(n) for n in names}
    _ALIAS_CACHE[canonical] = result
    return result


@dataclass
class MappingResult:
    table: str | None
    mapped_df: pd.DataFrame | None
    unmapped: list[str]
    missing: list[str]
    source_columns: list[str]


def _pk_prefix_score(df: pd.DataFrame, table: str) -> float:
    """Score ambiguous full-column matches by how many ID cells match prefix."""
    if df is None or df.empty:
        return 0.0
    id_cols = [c for c in SCHEMAS[table] if c in PREFIX_PATTERNS]
    if not id_cols:
        return 0.0
    col = id_cols[0]
    values = df[col].astype(str).str.strip().str.upper()
    return float(values.str.match(PREFIX_PATTERNS[col]).mean())


def map_columns(df: pd.DataFrame) -> MappingResult:
    """Map a candidate DataFrame's headers into a canonical schema."""
    source_columns = [str(c) for c in df.columns]
    normalized_headers = [_norm_header(c) for c in df.columns]

    full_candidates: list[MappingResult] = []
    best_partial: MappingResult | None = None
    best_partial_score = -1

    for table, canonical_cols in SCHEMAS.items():
        mapping: dict[str, int] = {}
        used: set[int] = set()
        for canon in canonical_cols:
            aliases = _aliases_for(canon)
            for idx, header in enumerate(normalized_headers):
                if idx in used:
                    continue
                if header and header in aliases:
                    mapping[canon] = idx
                    used.add(idx)
                    break
        missing = [c for c in canonical_cols if c not in mapping]
        unmapped = [
            source_columns[i] for i in range(len(source_columns)) if i not in used
        ]
        if not missing:
            mapped = pd.DataFrame(
                {
                    canon: df.iloc[:, mapping[canon]].astype(str).str.strip()
                    for canon in canonical_cols
                }
            )
            full_candidates.append(
                MappingResult(
                    table=table,
                    mapped_df=mapped,
                    unmapped=unmapped,
                    missing=[],
                    source_columns=source_columns,
                )
            )
        else:
            score = len(mapping)
            if score > best_partial_score:
                best_partial_score = score
                best_partial = MappingResult(
                    table=table,
                    mapped_df=None,
                    unmapped=unmapped,
                    missing=missing,
                    source_columns=source_columns,
                )

    if full_candidates:
        if len(full_candidates) == 1:
            return full_candidates[0]
        return max(
            full_candidates,
            key=lambda res: _pk_prefix_score(res.mapped_df, res.table or ""),
        )

    if best_partial is not None and best_partial_score > 0:
        return best_partial
    return MappingResult(
        table=None,
        mapped_df=None,
        unmapped=source_columns,
        missing=[],
        source_columns=source_columns,
    )


# ---------------------------------------------------------------------------
# Extraction: CSV, XLSX/XLS (all sheets), PDF tables + OCR fallback
# ---------------------------------------------------------------------------
@dataclass
class ExtractedBlock:
    source: str
    format: str
    part: str
    df: pd.DataFrame
    meta: dict[str, Any] = field(default_factory=dict)


def _clean_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        if isinstance(value, datetime) and value.time() == datetime.min.time():
            return value.strftime("%Y-%m-%d")
        return value.isoformat()
    if isinstance(value, float) and pd.isna(value):
        return ""
    return str(value).strip()


def _rows_to_df(rows: Iterable[Iterable[Any]]) -> pd.DataFrame | None:
    cleaned: list[list[str]] = []
    for row in rows:
        cells = [_clean_cell(v) for v in row]
        cleaned.append(cells)
    # Drop fully empty rows and trim trailing empty columns.
    cleaned = [r for r in cleaned if any(c != "" for c in r)]
    if not cleaned:
        return None
    max_cols = max(len(r) for r in cleaned)
    cleaned = [r + [""] * (max_cols - len(r)) for r in cleaned]
    while max_cols > 0 and all(r[max_cols - 1] == "" for r in cleaned):
        max_cols -= 1
        cleaned = [r[:max_cols] for r in cleaned]
    if max_cols == 0 or len(cleaned) < 2:
        return None
    header = cleaned[0]
    # Ensure unique, non-empty header labels.
    seen: dict[str, int] = {}
    unique_header: list[str] = []
    for i, h in enumerate(header):
        label = h.strip() or f"column_{i + 1}"
        if label in seen:
            seen[label] += 1
            label = f"{label}_{seen[label]}"
        else:
            seen[label] = 1
        unique_header.append(label)
    return pd.DataFrame(cleaned[1:], columns=unique_header)


def _extract_csv(path: Path) -> list[ExtractedBlock]:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
            break
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except pd.errors.EmptyDataError:
            return []
    else:  # pragma: no cover - defensive
        raise RuntimeError(f"Unable to read CSV {path}: {last_error}")

    df = df.dropna(how="all")
    if df.empty:
        return []
    df.columns = [str(c).strip() for c in df.columns]
    return [ExtractedBlock(source=str(path), format="csv", part="csv", df=df)]


def _extract_xlsx_openpyxl(path: Path) -> list[tuple[str, pd.DataFrame]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "openpyxl is required to ingest .xlsx files (pip install openpyxl)"
        ) from exc

    workbook = load_workbook(filename=str(path), read_only=True, data_only=True)
    sheets: list[tuple[str, pd.DataFrame]] = []
    try:
        for ws in workbook.worksheets:
            rows = [list(row) for row in ws.iter_rows(values_only=True)]
            df = _rows_to_df(rows)
            if df is not None:
                sheets.append((ws.title, df))
    finally:
        workbook.close()
    return sheets


def _extract_xls_xlrd(path: Path) -> list[tuple[str, pd.DataFrame]]:
    try:
        import xlrd
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("xlrd is required to ingest .xls files (pip install xlrd)") from exc

    book = xlrd.open_workbook(str(path))
    sheets: list[tuple[str, pd.DataFrame]] = []
    for sheet in book.sheets():
        rows = [
            [sheet.cell_value(r, c) for c in range(sheet.ncols)]
            for r in range(sheet.nrows)
        ]
        df = _rows_to_df(rows)
        if df is not None:
            sheets.append((sheet.name, df))
    return sheets


def _extract_excel(path: Path) -> list[ExtractedBlock]:
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        sheets = _extract_xlsx_openpyxl(path)
    elif suffix == ".xls":
        sheets = _extract_xls_xlrd(path)
    else:  # pragma: no cover
        raise ValueError(f"Unsupported Excel extension: {suffix}")
    return [
        ExtractedBlock(
            source=str(path),
            format=suffix.lstrip("."),
            part=f"sheet:{name}",
            df=df,
        )
        for name, df in sheets
    ]


def _split_delimited_line(line: str, kind: str) -> list[str] | None:
    if kind == "pipe":
        if "|" not in line:
            return None
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        return parts
    if kind == "tab":
        if "\t" not in line:
            return None
        parts = [p.strip() for p in line.rstrip("\n").split("\t")]
        return parts
    if kind == "comma":
        try:
            parts = next(csv.reader([line]))
        except csv.Error:
            return None
        parts = [p.strip() for p in parts]
        return parts if len(parts) >= 2 else None
    if kind == "multi_space":
        parts = [p.strip() for p in re.split(r"\s{2,}", line.strip())]
        return parts if len(parts) >= 2 else None
    return None


def _parse_text_tables(text: str) -> list[pd.DataFrame]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []

    for kind in ("pipe", "tab", "comma", "multi_space"):
        parsed_lines: list[tuple[int, list[str]]] = []
        for idx, line in enumerate(lines):
            parts = _split_delimited_line(line, kind)
            if parts is not None and len(parts) >= 2:
                parsed_lines.append((idx, parts))
        if len(parsed_lines) < 2:
            continue

        # Use the widest consistent block; first parsed line is the header.
        header_idx, header_parts = parsed_lines[0]
        header_len = len(header_parts)
        rows: list[list[str]] = []
        for _, parts in parsed_lines[1:]:
            if len(parts) == header_len:
                rows.append(parts)
            elif len(parts) < header_len:
                rows.append(parts + [""] * (header_len - len(parts)))
            else:
                rows.append(parts[:header_len])
        if not rows:
            continue

        seen: dict[str, int] = {}
        header: list[str] = []
        for i, h in enumerate(header_parts):
            label = h.strip() or f"column_{i + 1}"
            if label in seen:
                seen[label] += 1
                label = f"{label}_{seen[label]}"
            else:
                seen[label] = 1
            header.append(label)
        # Avoid keeping a heading line above unrelated title text as part of df;
        # only header line itself is used.
        _ = header_idx
        return [pd.DataFrame(rows, columns=header)]
    return []


def _ocr_image(image: Any) -> str:
    """Run OCR on a Pillow image via pytesseract (optional dependency)."""
    try:
        import pytesseract
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "pytesseract is required for scanned PDF OCR "
            "(pip install pytesseract + Tesseract binary)"
        ) from exc
    return pytesseract.image_to_string(image)


def _ocr_page(page: Any) -> str:
    """Render a pdfplumber page and OCR it. Tests may patch this helper."""
    image = page.to_image(resolution=200).original
    return _ocr_image(image)


def _extract_pdf(path: Path) -> list[ExtractedBlock]:
    try:
        import pdfplumber
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "pdfplumber is required to ingest PDF uploads (pip install pdfplumber)"
        ) from exc

    blocks: list[ExtractedBlock] = []
    with pdfplumber.open(str(path)) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            added_for_page = False

            # 1) Ruled/bordered table extraction.
            tables: list[list[list[Any]]] = []
            try:
                tables = page.extract_tables() or []
            except Exception:  # pragma: no cover - malformed table robustness
                tables = []
            for table_no, table in enumerate(tables, start=1):
                if not table or len(table) < 2:
                    continue
                df = _rows_to_df(table)
                if df is not None:
                    blocks.append(
                        ExtractedBlock(
                            source=str(path),
                            format="pdf",
                            part=f"page:{page_no}:table:{table_no}",
                            df=df,
                        )
                    )
                    added_for_page = True

            # 2) Embedded text table blocks.
            text = ""
            if not added_for_page:
                try:
                    text = page.extract_text() or ""
                except Exception:  # pragma: no cover
                    text = ""
                if text.strip():
                    for j, df in enumerate(_parse_text_tables(text), start=1):
                        blocks.append(
                            ExtractedBlock(
                                source=str(path),
                                format="pdf",
                                part=f"page:{page_no}:text:{j}",
                                df=df,
                            )
                        )
                        added_for_page = True
                    if not added_for_page:
                        # 3) Whitespace-column table strategy as text fallback.
                        try:
                            text_tables = page.extract_tables(
                                {
                                    "vertical_strategy": "text",
                                    "horizontal_strategy": "text",
                                }
                            ) or []
                        except Exception:  # pragma: no cover
                            text_tables = []
                        for tno, table in enumerate(text_tables, start=1):
                            if not table or len(table) < 2:
                                continue
                            df = _rows_to_df(table)
                            if df is not None:
                                blocks.append(
                                    ExtractedBlock(
                                        source=str(path),
                                        format="pdf",
                                        part=f"page:{page_no}:text-table:{tno}",
                                        df=df,
                                    )
                                )
                                added_for_page = True

            # 4) Scanned page (no embedded text/tables) -> OCR fallback.
            if not added_for_page and not text.strip():
                meta: dict[str, Any] = {
                    "ocr_attempted": True,
                    "ocr_success": False,
                }
                ocr_text = ""
                try:
                    ocr_text = _ocr_page(page) or ""
                    meta["ocr_success"] = bool(ocr_text.strip())
                except Exception as exc:
                    meta["ocr_error"] = str(exc)
                if ocr_text.strip():
                    for j, df in enumerate(_parse_text_tables(ocr_text), start=1):
                        blocks.append(
                            ExtractedBlock(
                                source=str(path),
                                format="pdf",
                                part=f"page:{page_no}:ocr:{j}",
                                df=df,
                                meta=dict(meta),
                            )
                        )
                        added_for_page = True
                if not added_for_page:
                    blocks.append(
                        ExtractedBlock(
                            source=str(path),
                            format="pdf",
                            part=f"page:{page_no}:ocr",
                            df=pd.DataFrame(),
                            meta=dict(meta),
                        )
                    )
    return blocks


def extract_file(path: Path) -> list[ExtractedBlock]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _extract_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return _extract_excel(path)
    if suffix == ".pdf":
        return _extract_pdf(path)
    raise ValueError(f"Unsupported file format: {path.suffix or path.name}")


# ---------------------------------------------------------------------------
# Entity-scoped filtering + normalization + hygiene
# ---------------------------------------------------------------------------
def load_master_allowlists(master_dir: Path) -> dict[tuple[str, str], set[str]]:
    master_dir = Path(master_dir)
    if not master_dir.is_dir():
        raise FileNotFoundError(f"Master directory not found: {master_dir}")
    allowlists: dict[tuple[str, str], set[str]] = {}
    mapping = {
        "facility_master.csv": "facility_id",
        "sku_master.csv": "sku",
        "vendor_bids.csv": "bid_id",
    }
    for filename in MASTER_FILES:
        path = master_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Missing master allow-list: {path}")
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        col = mapping[filename]
        if col not in df.columns:
            raise ValueError(f"Master {filename} missing required key column {col}")
        allowlists[(filename, col)] = {
            v.strip().upper() for v in df[col].astype(str) if v.strip()
        }
    return allowlists


def _filter_entities(
    df: pd.DataFrame,
    table: str,
    master_allowlists: dict[tuple[str, str], set[str]],
) -> tuple[pd.DataFrame, dict[str, int]]:
    stats = {"dropped_invalid_id_count": 0, "dropped_fk_count": 0}
    if df.empty:
        return df.reset_index(drop=True), stats

    id_cols = [c for c in df.columns if c in PREFIX_PATTERNS]
    fk_requirements = {
        child_col: (master_file, master_col)
        for (child_file, child_col), (master_file, master_col) in FOREIGN_KEYS.items()
        if child_file == table
    }

    keep_indices: list[int] = []
    for idx, row in df.iterrows():
        row_values = {c: str(row[c]).strip().upper() for c in df.columns}
        invalid_id = any(
            not PREFIX_PATTERNS[col].match(row_values[col]) for col in id_cols
        )
        if invalid_id:
            stats["dropped_invalid_id_count"] += 1
            continue

        fk_orphan = False
        for col, (master_file, master_col) in fk_requirements.items():
            allowed = master_allowlists.get((master_file, master_col), set())
            if row_values[col] not in allowed:
                fk_orphan = True
                break
        if fk_orphan:
            stats["dropped_fk_count"] += 1
            continue
        keep_indices.append(idx)

    return df.loc[keep_indices].reset_index(drop=True), stats


_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%b %d, %Y",
    "%Y%m%d",
    "%m/%d/%Y",
)


def _parse_date(value: Any) -> str | None:
    s = str(value).strip()
    if not s or s.lower() in {"nan", "none", "null", "na"}:
        return None
    iso_match = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if iso_match:
        try:
            return datetime.strptime(iso_match.group(1), "%Y-%m-%d").date().isoformat()
        except ValueError:
            pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    try:
        parsed = pd.to_datetime(s, dayfirst=True, errors="coerce")
    except Exception:  # pragma: no cover
        return None
    if pd.isna(parsed):
        return None
    return parsed.date().isoformat()


def _parse_year_month(value: Any) -> str | None:
    s = str(value).strip()
    if not s or s.lower() in {"nan", "none", "null", "na"}:
        return None
    m = re.match(r"^(\d{4})[-/](\d{1,2})(?:[-/]\d{1,2})?$", s)
    if not m:
        m = re.match(r"^(\d{1,2})[-/](\d{4})$", s)
        if m:
            year, month = m.group(2), m.group(1)
        else:
            return None
    else:
        year, month = m.group(1), m.group(2)
    month_int = int(month)
    if not 1 <= month_int <= 12:
        return None
    return f"{int(year):04d}-{month_int:02d}"


def _normalize_number(value: Any) -> str:
    raw = str(value).strip()
    if not raw or raw.lower() in {"nan", "none", "null", "na"}:
        return ""
    s = raw
    negative_parens = s.startswith("(") and s.endswith(")")
    if negative_parens:
        s = s[1:-1].strip()
    for token in ("₨", "Rs.", "Rs", "PKR", "pkr", "$"):
        s = s.replace(token, "")
    s = s.replace(",", "").replace(" ", "").strip()
    if s.endswith("%"):
        s = s[:-1]
    try:
        dec = Decimal(s)
    except (InvalidOperation, ValueError, ArithmeticError):
        return raw
    if negative_parens:
        dec = -dec
    out = format(dec, "f")
    if "." in out:
        out = out.rstrip("0").rstrip(".")
    if out in {"-0", "+0", ""}:
        out = "0"
    return out


def _normalize_and_dedupe(
    df: pd.DataFrame,
    table: str,
) -> tuple[pd.DataFrame, dict[str, int]]:
    stats = {
        "dropped_unparseable_date_count": 0,
        "dropped_missing_value_count": 0,
        "dropped_exact_duplicate_count": 0,
        "dropped_pk_duplicate_count": 0,
    }
    if df.empty:
        return df[SCHEMAS[table]].copy(), stats

    work = df.copy()

    # Strip and normalize missing tokens / ID casing.
    for col in work.columns:
        series = work[col].astype(str).map(lambda v: v.strip())
        series = series.replace(
            {
                "nan": "",
                "NaN": "",
                "None": "",
                "NULL": "",
                "null": "",
                "NA": "",
            }
        )
        if col in PREFIX_PATTERNS or col == "account_code":
            series = series.str.upper()
        work[col] = series

    # Standardize core dates; drop rows with unparseable core dates.
    date_cols = [
        c
        for c in work.columns
        if c in CORE_DATE_COLUMNS or c.endswith("_date")
    ]
    valid_mask = pd.Series(True, index=work.index)
    for col in date_cols:
        parsed = work[col].map(_parse_date)
        valid_mask &= parsed.notna()
        work[col] = parsed
    if "year_month" in work.columns:
        parsed_month = work["year_month"].map(_parse_year_month)
        valid_mask &= parsed_month.notna()
        work["year_month"] = parsed_month
    if date_cols or "year_month" in work.columns:
        invalid_count = int((~valid_mask).sum())
        stats["dropped_unparseable_date_count"] += invalid_count
        work = work.loc[valid_mask].reset_index(drop=True)

    # Normalize numeric columns.
    for col in NUMERIC_COLUMNS.get(table, []):
        if col in work.columns:
            work[col] = work[col].map(_normalize_number)

    # Drop rows with any missing/blank canonical value (keeps clean CSV zero-null).
    blank_mask = pd.Series(False, index=work.index)
    for col in work.columns:
        blank_mask |= work[col].astype(str).str.strip() == ""
    if blank_mask.any():
        stats["dropped_missing_value_count"] += int(blank_mask.sum())
        work = work.loc[~blank_mask].reset_index(drop=True)

    # Deduplicate exact rows first.
    before_exact = len(work)
    work = work.drop_duplicates(keep="first")
    stats["dropped_exact_duplicate_count"] += before_exact - len(work)

    # Enforce PK uniqueness keeping the latest (last) occurrence.
    pk_cols = PRIMARY_KEYS[table]
    before_pk = len(work)
    work = work.drop_duplicates(subset=pk_cols, keep="last")
    stats["dropped_pk_duplicate_count"] += before_pk - len(work)

    work = work.reset_index(drop=True)[SCHEMAS[table]]
    return work, stats


def _write_clean_table(
    out_dir: Path,
    table: str,
    new_rows: pd.DataFrame,
) -> tuple[Path, int]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / table
    canonical_cols = SCHEMAS[table]

    if path.exists():
        existing = pd.read_csv(path, dtype=str, keep_default_na=False)
        if list(existing.columns) != canonical_cols:
            raise ValueError(
                f"Existing {path} schema mismatch: expected {canonical_cols}, "
                f"got {list(existing.columns)}"
            )
        combined = pd.concat([existing, new_rows[canonical_cols]], ignore_index=True)
    else:
        combined = new_rows[canonical_cols].copy()

    combined = combined.drop_duplicates(keep="first")
    combined = combined.drop_duplicates(subset=PRIMARY_KEYS[table], keep="last")
    combined = combined[canonical_cols]
    combined.to_csv(path, index=False)
    return path, len(combined)


def ingest_files(
    inputs: Iterable[str | Path],
    master_dir: str | Path = DEFAULT_MASTER_DIR,
    out_dir: str | Path = DEFAULT_OUT_DIR,
) -> dict[str, Any]:
    """Ingest one or more uploads and write canonical clean CSVs + audit JSON."""
    master_path = Path(master_dir)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    master_allowlists = load_master_allowlists(master_path)

    input_paths: list[Path] = []
    for raw in inputs:
        candidate = Path(raw)
        if candidate.is_dir():
            input_paths.extend(
                sorted(
                    p
                    for p in candidate.iterdir()
                    if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
                )
            )
        else:
            input_paths.append(candidate)

    file_audits: list[dict[str, Any]] = []
    target_files: dict[str, dict[str, Any]] = {}

    for path in input_paths:
        file_audit: dict[str, Any] = {
            "source": str(path),
            "format": path.suffix.lower().lstrip("."),
            "rows_in": 0,
            "rows_out": 0,
            "unmapped": [],
            "dropped_fk_count": 0,
            "dropped_invalid_id_count": 0,
            "dropped_unparseable_date_count": 0,
            "dropped_missing_value_count": 0,
            "dropped_exact_duplicate_count": 0,
            "dropped_pk_duplicate_count": 0,
            "blocks": [],
            "errors": [],
        }

        if not path.is_file():
            file_audit["errors"].append(f"File not found: {path}")
            file_audits.append(file_audit)
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            file_audit["errors"].append(
                f"Unsupported extension {path.suffix!r}; supported: "
                f"{sorted(SUPPORTED_EXTENSIONS)}"
            )
            file_audits.append(file_audit)
            continue

        try:
            blocks = extract_file(path)
        except Exception as exc:
            file_audit["errors"].append(f"Extraction failed: {exc}")
            file_audits.append(file_audit)
            continue

        for block in blocks:
            rows_in = int(len(block.df))
            file_audit["rows_in"] += rows_in
            block_audit: dict[str, Any] = {
                "part": block.part,
                "rows_in": rows_in,
                "rows_out": 0,
                "target_table": None,
                "unmapped": [],
                "missing_columns": [],
                "dropped_fk_count": 0,
                "dropped_invalid_id_count": 0,
                "dropped_unparseable_date_count": 0,
                "dropped_missing_value_count": 0,
                "dropped_exact_duplicate_count": 0,
                "dropped_pk_duplicate_count": 0,
                "status": "skipped",
            }
            if block.meta:
                block_audit["extraction"] = dict(block.meta)

            if block.df.empty:
                block_audit["reason"] = "empty block"
                if block.meta and block.meta.get("ocr_error"):
                    file_audit["errors"].append(
                        f"{block.part}: OCR failed: {block.meta['ocr_error']}"
                    )
                file_audit["blocks"].append(block_audit)
                continue

            mapped = map_columns(block.df)
            block_audit["unmapped"] = mapped.unmapped
            block_audit["missing_columns"] = mapped.missing
            file_audit["unmapped"].extend(mapped.unmapped)

            if mapped.mapped_df is None or mapped.table is None:
                block_audit["reason"] = (
                    "no canonical schema matched"
                    if mapped.table is None
                    else f"missing canonical columns: {mapped.missing}"
                )
                if mapped.table is not None:
                    block_audit["candidate_table"] = mapped.table
                file_audit["blocks"].append(block_audit)
                continue

            table = mapped.table
            block_audit["target_table"] = table

            filtered, filter_stats = _filter_entities(
                mapped.mapped_df, table, master_allowlists
            )
            cleaned, hygiene_stats = _normalize_and_dedupe(filtered, table)

            for key in (
                "dropped_fk_count",
                "dropped_invalid_id_count",
                "dropped_unparseable_date_count",
                "dropped_missing_value_count",
                "dropped_exact_duplicate_count",
                "dropped_pk_duplicate_count",
            ):
                block_audit[key] = int(filter_stats.get(key, 0) + hygiene_stats.get(key, 0))
                file_audit[key] += block_audit[key]

            rows_out = int(len(cleaned))
            block_audit["rows_out"] = rows_out
            file_audit["rows_out"] += rows_out
            block_audit["status"] = "ingested"

            if rows_out > 0:
                written_path, total_rows = _write_clean_table(out_path, table, cleaned)
                target_files[table] = {
                    "path": str(written_path),
                    "rows_after_merge": total_rows,
                }
            file_audit["blocks"].append(block_audit)

        file_audits.append(file_audit)

    all_unmapped = sorted(
        {col for fa in file_audits for col in fa.get("unmapped", []) if str(col)}
    )
    aggregate_keys = [
        "rows_in",
        "rows_out",
        "dropped_fk_count",
        "dropped_invalid_id_count",
        "dropped_unparseable_date_count",
        "dropped_missing_value_count",
        "dropped_exact_duplicate_count",
        "dropped_pk_duplicate_count",
    ]
    audit: dict[str, Any] = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "master_dir": str(master_path),
        "out_dir": str(out_path),
        "rows_in": sum(int(fa["rows_in"]) for fa in file_audits),
        "rows_out": sum(int(fa["rows_out"]) for fa in file_audits),
        "unmapped": all_unmapped,
        "unmapped_count": len(all_unmapped),
        "dropped_fk_count": sum(int(fa["dropped_fk_count"]) for fa in file_audits),
        "dropped_invalid_id_count": sum(
            int(fa["dropped_invalid_id_count"]) for fa in file_audits
        ),
        "dropped_unparseable_date_count": sum(
            int(fa["dropped_unparseable_date_count"]) for fa in file_audits
        ),
        "dropped_missing_value_count": sum(
            int(fa["dropped_missing_value_count"]) for fa in file_audits
        ),
        "dropped_exact_duplicate_count": sum(
            int(fa["dropped_exact_duplicate_count"]) for fa in file_audits
        ),
        "dropped_pk_duplicate_count": sum(
            int(fa["dropped_pk_duplicate_count"]) for fa in file_audits
        ),
        "files": file_audits,
        "target_files": target_files,
    }
    _ = aggregate_keys
    audit_path = out_path / "ingestion_audit.json"
    audit_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return audit


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", help="Upload file(s) or directory")
    parser.add_argument(
        "--master-dir",
        type=Path,
        default=DEFAULT_MASTER_DIR,
        help="Directory with 3 master allow-list CSVs",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for canonical clean CSVs + ingestion_audit.json",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    audit = ingest_files(args.inputs, args.master_dir, args.out_dir)
    print(
        f"rows_in={audit['rows_in']} rows_out={audit['rows_out']} "
        f"unmapped={audit['unmapped_count']} "
        f"dropped_fk_count={audit['dropped_fk_count']}"
    )
    print(f"audit: {Path(args.out_dir) / 'ingestion_audit.json'}")
    errors = [e for fa in audit["files"] for e in fa.get("errors", [])]
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
