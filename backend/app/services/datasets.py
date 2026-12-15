"""Datasets and their versions. Raw uploads are written once and never changed."""
import hashlib
import os
import stat
import threading
from collections import OrderedDict
from pathlib import Path

from ..config import settings
from ..db import Tx, log_activity, new_id, now, tx
from ..engine import ingest, parsing, profiling, quality
from ..errors import AppError, not_found

_cache: OrderedDict[str, tuple] = OrderedDict()
_lock = threading.Lock()
VERSION_COLUMNS = "id, dataset_id, version_no, kind, source_version_id, row_count, column_count, quality_score, created_at"


def storage_path(relative: str) -> Path:
    root = settings.storage_dir.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise AppError("Invalid storage path.", 500, "storage")
    return path


def add_version(t: Tx, dataset_id: str, number: int, kind: str, file_path: str, df, types=None, source=None, created=None) -> dict:
    prof = profiling.profile(df, types)
    qual = quality.inspect(df, prof)
    row = dict(id=new_id(), dataset_id=dataset_id, version_no=number, kind=kind, source_version_id=source, file_path=file_path,
               row_count=len(df), column_count=len(df.columns), quality_score=qual["score"], profile_json=prof, quality_json=qual, created_at=created or now())
    t.insert("dataset_versions", **row)
    return row


def create(filename: str, content: bytes, name: str | None, sheet: str | None) -> str:
    ext = ingest.check_upload(filename, content)
    df, sheet = ingest.read_upload(content, ext, sheet)
    dataset_id, clean_name = new_id(), ingest.safe_filename(filename)
    relative = f"raw/{dataset_id}/original.{ext}"
    path = storage_path(relative)
    path.parent.mkdir(parents=True, exist_ok=False)
    with open(path, "xb") as f:  # "x" refuses to overwrite
        f.write(content)
    os.chmod(path, stat.S_IREAD | stat.S_IRGRP)
    try:
        with tx() as t:
            t.insert("datasets", id=dataset_id, name=(name or Path(clean_name).stem).strip()[:200] or "Dataset", original_filename=clean_name, file_type=ext,
                     sheet_name=sheet[:200] if sheet else None, size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), created_at=now())
            add_version(t, dataset_id, 0, "raw", relative, df)
            log_activity(t, "upload", f"Uploaded {clean_name} ({len(df):,} rows, {len(df.columns)} columns)", dataset_id)
    except BaseException:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        path.unlink(missing_ok=True)
        path.parent.rmdir()
        raise
    return dataset_id


def listing(t: Tx) -> list[dict]:
    datasets = t.all("SELECT id, name, original_filename, file_type, sheet_name, size_bytes, created_at FROM datasets ORDER BY created_at DESC")
    versions: dict[str, list] = {}
    for v in t.all(f"SELECT {VERSION_COLUMNS} FROM dataset_versions ORDER BY version_no"):
        versions.setdefault(v["dataset_id"], []).append(v)
    return [d | {"versions": versions.get(d["id"], [])} for d in datasets]


def get(dataset_id: str) -> dict:
    with tx() as t:
        d = t.one("SELECT * FROM datasets WHERE id = %s", (dataset_id,))
        if not d:
            raise not_found("This dataset")
        d["versions"] = t.all(f"SELECT {VERSION_COLUMNS} FROM dataset_versions WHERE dataset_id = %s ORDER BY version_no", (dataset_id,))
    return d


def version(version_id: str, dataset_id: str | None = None) -> dict:
    with tx() as t:
        v = t.one("SELECT v.*, d.name AS dataset_name, d.file_type, d.sheet_name, d.original_filename FROM dataset_versions v "
                  "JOIN datasets d ON d.id = v.dataset_id WHERE v.id = %s", (version_id,))
    if not v or (dataset_id and v["dataset_id"] != dataset_id):
        raise not_found("This dataset version")
    return v


def frames(v: dict) -> tuple:
    """(text frame, typed frame). Versions never change, so they are safe to cache. Treat both as read-only."""
    with _lock:
        if v["id"] in _cache:
            _cache.move_to_end(v["id"])
            return _cache[v["id"]]
    path = storage_path(v["file_path"])
    if not path.exists():
        raise AppError("The stored file for this dataset is missing.", 410, "file_missing")
    df = ingest.read_clean_csv(path) if v["kind"] == "cleaned" else ingest.read_upload(path.read_bytes(), v["file_type"], v["sheet_name"])[0]
    pair = (df, parsing.typed(df, profiling.types_of(v["profile"])))
    with _lock:
        _cache[v["id"]] = pair
        while len(_cache) > 6:
            _cache.popitem(last=False)
    return pair
