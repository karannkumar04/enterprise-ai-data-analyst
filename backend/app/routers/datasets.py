from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response

from ..config import settings
from ..db import jsonable, tx
from ..engine import ingest
from ..engine.analytics import Data
from ..errors import AppError
from ..schemas import ApproveRequest, PlanRequest, RowsRequest
from ..services import cleaning, datasets

router = APIRouter(prefix="/api")


def _attachment(name: str) -> dict:
    ascii_name = name.encode("ascii", "ignore").decode().replace('"', "") or "download"
    return {"Content-Disposition": f'attachment; filename="{ascii_name}"'}


@router.get("/datasets")
def list_datasets():
    with tx() as t:
        return datasets.listing(t)


@router.post("/datasets", status_code=201)
def upload_dataset(file: UploadFile = File(...), name: str = Form(default=""), sheet: str = Form(default="")):
    limit = settings.max_upload_mb * 1024 * 1024
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise AppError(f"This file is larger than the {settings.max_upload_mb} MB limit.", 413, "too_large")
    return datasets.get(datasets.create(file.filename or "", content, name.strip() or None, sheet or None))


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str):
    return datasets.get(dataset_id)


@router.get("/versions/{version_id}")
def get_version(version_id: str):
    v = datasets.version(version_id)
    return {k: v[k] for k in ("id", "dataset_id", "dataset_name", "version_no", "kind", "row_count", "column_count", "quality_score", "profile", "quality", "created_at")} | {"estimates": cleaning.estimates(v)}


@router.post("/rows")
def query_rows(body: RowsRequest):
    v = datasets.version(body.version_id)
    text, typed = datasets.frames(v)
    d = Data(typed, v["profile"], body.filters.model_dump() if body.filters else None)
    index = d.frame.index
    if body.sort_by:
        index = d.frame[d.need(body.sort_by)].sort_values(ascending=not body.sort_desc, na_position="last", kind="stable").index
    start = (body.page - 1) * body.page_size
    part = text.loc[index[start : start + body.page_size]]
    return jsonable({"rows": [{"row": int(i), "values": r} for i, r in zip(part.index, part.to_dict("records"))], "total": len(index), "page": body.page, "page_size": body.page_size, **d.scope()})


@router.get("/versions/{version_id}/download")
def download_version(version_id: str, original: bool = Query(default=False)):
    v = datasets.version(version_id)
    if original:
        if v["kind"] != "raw":
            raise AppError("Only the raw version has an original file.", 422)
        return FileResponse(datasets.storage_path(v["file_path"]), media_type="application/octet-stream", headers=_attachment(v["original_filename"]))
    label = "raw" if v["kind"] == "raw" else f"cleaned_v{v['version_no']}"
    body = "\ufeff" + ingest.export_csv(datasets.frames(v)[0])
    return Response(body.encode("utf-8"), media_type="text/csv; charset=utf-8", headers=_attachment(f"{ingest.safe_filename(v['dataset_name'])}_{label}.csv"))


@router.get("/versions/{version_id}/suggestions")
def cleaning_suggestions(version_id: str):
    return jsonable(cleaning.suggestions(datasets.version(version_id)["dataset_id"], version_id))


@router.post("/cleaning/plans", status_code=201)
def preview_cleaning(body: PlanRequest):
    dataset_id = datasets.version(body.version_id)["dataset_id"]
    return jsonable(cleaning.preview(dataset_id, body.version_id, [o.model_dump() for o in body.operations]))


@router.post("/cleaning/plans/{plan_id}/approve")
def approve_cleaning(plan_id: str, body: ApproveRequest):
    return cleaning.approve(plan_id, body.approved_review_steps)


@router.post("/cleaning/plans/{plan_id}/reject")
def reject_cleaning(plan_id: str):
    return cleaning.reject(plan_id)


@router.get("/datasets/{dataset_id}/cleaning-log")
def cleaning_log(dataset_id: str):
    return cleaning.logs(dataset_id)
