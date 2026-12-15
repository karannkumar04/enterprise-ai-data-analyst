"""Validate and read uploaded CSV and Excel files."""
import csv
import io
import re
import warnings
import zipfile
from datetime import date, datetime, time
from pathlib import Path

import pandas as pd

from ..config import settings
from ..errors import AppError

ROW_COLUMN = "__source_row"  # keeps the original row number in cleaned files


def safe_filename(name: str) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    stem, dot, ext = base.rpartition(".")
    stem = re.sub(r"[^\w\- ]+", "_", stem, flags=re.UNICODE).strip(" _")[:80] or "dataset"
    return f"{stem}.{ext.lower()}" if dot else stem


def check_upload(filename: str, content: bytes) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in {".csv", ".xlsx"}:
        raise AppError("Upload a .csv or .xlsx file. Older .xls files can be saved as .xlsx in Excel first.", 415, "file_type")
    if not content:
        raise AppError("This file is empty.", 422, "empty_file")
    if ext == ".xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                if "xl/workbook.xml" not in z.namelist():
                    raise AppError("This file isn't a valid Excel workbook.", 422, "bad_file")
                if sum(i.file_size for i in z.infolist()) > settings.max_upload_mb * 1024 * 1024 * 12:
                    raise AppError("This workbook is too large once unpacked.", 413, "too_large")
        except zipfile.BadZipFile:
            raise AppError("This file isn't a valid Excel workbook. It may be password-protected or renamed.", 422, "bad_file")
    elif content[:4] in (b"PK\x03\x04", b"%PDF", b"\xd0\xcf\x11\xe0"):
        raise AppError("This file has a .csv name but isn't a text file.", 422, "bad_file")
    return ext[1:]


def _decode(content: bytes) -> str:
    encodings = ["utf-16"] if content[:2] in (b"\xff\xfe", b"\xfe\xff") else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise AppError("The text encoding wasn't recognised. Save the file as CSV UTF-8 and try again.", 422, "encoding")
    if "\x00" in text:
        raise AppError("This file contains binary data, so it can't be read as CSV.", 422, "bad_file")
    return text


def _csv_rows(text: str) -> list[list]:
    first = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max([",", ";", "\t", "|"], key=first.count)
    csv.field_size_limit(1_000_000)
    try:
        return list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
    except csv.Error as exc:
        raise AppError(f"The CSV couldn't be read: {exc}.", 422, "bad_file")


def _cell(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d") if value.time() == time(0) else value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)
    return str(value)


def _excel_rows(content: bytes, sheet: str | None) -> tuple[list[list], str]:
    from openpyxl import load_workbook

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:
        raise AppError("Excel couldn't open this workbook. It may be damaged or password-protected.", 422, "bad_file")
    try:
        names = [w.title for w in book.worksheets]
        if sheet is None:
            if len(names) > 1:
                raise AppError("This workbook has several sheets. Choose one to import.", 422, "sheet_required", sheets=names)
            sheet = names[0] if names else None
        if sheet not in names:
            raise AppError("That sheet isn't in the workbook.", 422, "sheet_required", sheets=names)
        rows = []
        for row in book[sheet].iter_rows(values_only=True):
            rows.append([_cell(v) for v in row])
            if len(rows) > settings.max_rows + 50:
                break
        return rows, sheet
    finally:
        book.close()


def _headers(raw: list) -> list[str]:
    seen, out = set(), []
    for i, value in enumerate(raw):
        base = re.sub(r"\s+", " ", str(value or "")).strip()[:120] or f"Column {i + 1}"
        if base == ROW_COLUMN:
            base = "source_row"
        name, n = base, 2
        while name.lower() in seen:
            name, n = f"{base} ({n})", n + 1
        seen.add(name.lower())
        out.append(name)
    return out


def read_upload(content: bytes, ext: str, sheet: str | None = None) -> tuple[pd.DataFrame, str | None]:
    """Every cell comes back as text (or None), exactly as it was in the file."""
    if ext == "csv":
        rows, sheet = _csv_rows(_decode(content)), None
    else:
        rows, sheet = _excel_rows(content, sheet)
    blank = lambda row: all(v is None or not str(v).strip() for v in row)
    numbered = [(i + 1, row) for i, row in enumerate(rows) if not blank(row)]
    if len(numbered) < 2:
        raise AppError("The file needs a header row and at least one row of data.", 422, "empty_file")
    header = list(numbered[0][1])
    while header and not str(header[-1] or "").strip() and all(len(r) < len(header) or r[len(header) - 1] in (None, "") for _, r in numbered[1:]):
        header.pop()
    width = len(header)
    if width > settings.max_columns:
        raise AppError(f"This file has {width} columns. The limit is {settings.max_columns}.", 413, "too_large")
    if len(numbered) - 1 > settings.max_rows:
        raise AppError(f"This file has more than {settings.max_rows:,} rows, which is the limit.", 413, "too_large")
    data = []
    for line, row in numbered[1:]:
        if len(row) > width and not blank(row[width:]):
            raise AppError(f"Row {line} has {len(row)} values but the header has {width}. Check for an unquoted separator.", 422, "row_shape")
        row = list(row[:width]) + [None] * (width - len(row))
        data.append([None if v == "" else v for v in row])
    return pd.DataFrame(data, columns=_headers(header), index=[line for line, _ in numbered[1:]], dtype=object), sheet


def write_clean_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    out.insert(0, ROW_COLUMN, df.index)
    with open(path, "x", encoding="utf-8", newline="") as f:  # "x" refuses to overwrite
        out.to_csv(f, index=False, lineterminator="\n")


def read_clean_csv(path: Path) -> pd.DataFrame:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    frame = pd.DataFrame([[None if v == "" else v for v in r] for r in rows[1:]], columns=rows[0], dtype=object)
    index = frame.pop(ROW_COLUMN).astype(int)
    frame.index = index.tolist()
    return frame


def export_csv(df: pd.DataFrame) -> str:
    """CSV for download. Text that a spreadsheet would run as a formula gets a leading apostrophe."""
    from .parsing import number_parts

    def safe(v):
        return "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v and not number_parts(v.strip()) and v.strip() not in ("-", "--") else v

    out = df.map(safe)
    out.columns = [safe(c) for c in out.columns]
    return out.to_csv(index=False, lineterminator="\r\n")
