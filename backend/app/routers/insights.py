from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from ..config import settings
from ..db import jsonable, log_activity, new_id, now, tx
from ..engine import analytics
from ..errors import not_found
from ..schemas import AskRequest, CompareRequest, OverviewRequest, ReportRequest
from ..services import assistant, datasets, reports
from .datasets import _attachment

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    try:
        with tx() as t:
            t.one("SELECT 1 AS ok")
        database = True
    except Exception:
        database = False
    return {"database": database, "database_engine": settings.db_engine, "ai_configured": bool(settings.anthropic_api_key), "model": settings.anthropic_model,
            "max_upload_mb": settings.max_upload_mb}


@router.get("/dashboard")
def dashboard():
    with tx() as t:
        one = lambda sql: t.one(sql)["n"] or 0
        latest = t.all("SELECT d.id, d.name, d.file_type, d.created_at, v.id AS version_id, v.version_no, v.kind, v.row_count, v.column_count, v.quality_score, r.quality_score AS raw_score "
                       "FROM datasets d JOIN dataset_versions v ON v.dataset_id = d.id JOIN dataset_versions r ON r.dataset_id = d.id AND r.version_no = 0 "
                       "WHERE v.version_no = (SELECT MAX(x.version_no) FROM dataset_versions x WHERE x.dataset_id = d.id) ORDER BY d.created_at DESC")
        return {"totals": {"datasets": len(latest), "rows": sum(d["row_count"] for d in latest),
                           "average_quality": round(sum(d["quality_score"] for d in latest) / len(latest), 1) if latest else None,
                           "cells_cleaned": int(one("SELECT SUM(affected_count) AS n FROM cleaning_logs")),
                           "questions": one("SELECT COUNT(*) AS n FROM messages WHERE sender = 'user'"), "reports": one("SELECT COUNT(*) AS n FROM reports")},
                "recent_datasets": latest[:8],
                "activity": t.all("SELECT a.id, a.kind, a.message, a.dataset_id, a.created_at FROM activity_log a ORDER BY a.created_at DESC LIMIT 12")}


def _data(body) -> tuple:
    v = datasets.version(body.version_id)
    return v, analytics.Data(datasets.frames(v)[1], v["profile"], body.filters.model_dump() if body.filters else None)


def _save(v: dict, kind: str, title: str, params: dict, result: dict) -> str:
    analysis_id = new_id()
    with tx() as t:
        t.insert("analyses", id=analysis_id, dataset_id=v["dataset_id"], version_id=v["id"], kind=kind, title=title[:300], params_json=params, result_json=result, created_at=now())
        log_activity(t, "analysis", f"Saved analysis: {title}"[:500], v["dataset_id"], {"analysis_id": analysis_id})
    return analysis_id


@router.post("/analytics/overview")
def overview(body: OverviewRequest):
    v, d = _data(body)
    result = jsonable(analytics.overview(d, body.metric, body.date_column, body.group_by, body.split_by, body.agg, body.grain))
    if body.save:
        c = result["choices"]
        title = analytics.label(c["agg"], c["metric"]) + (f" by {c['group_by']}" if c["group_by"] else "") + (f" over {c['date_column']}" if c["date_column"] else "")
        result["analysis_id"] = _save(v, "overview", title, body.model_dump(exclude={"save"}), result)
    return result


@router.post("/analytics/compare")
def compare(body: CompareRequest):
    _, d = _data(body)
    return jsonable(analytics.compare(d, body.agg, body.metric, body.column, body.a, body.b))


@router.post("/assistant/ask")
def ask(body: AskRequest):
    return assistant.ask(body.version_id, body.question, body.conversation_id)


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str):
    return assistant.conversation(conversation_id)


@router.get("/reports")
def list_reports():
    with tx() as t:
        return t.all("SELECT r.id, r.title, r.format, r.size_bytes, r.created_at, r.dataset_id, d.name AS dataset_name, v.version_no, v.kind FROM reports r "
                     "JOIN datasets d ON d.id = r.dataset_id JOIN dataset_versions v ON v.id = r.version_id ORDER BY r.created_at DESC LIMIT 200")


@router.post("/reports", status_code=201)
def create_report(body: ReportRequest):
    return reports.create(body.model_dump())


@router.get("/reports/{report_id}/download")
def download_report(report_id: str):
    with tx() as t:
        r = t.one("SELECT * FROM reports WHERE id = %s", (report_id,))
    path = datasets.storage_path(r["file_path"]) if r else None
    if not path or not path.exists():
        raise not_found("This report")
    kind = "application/pdf" if r["format"] == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in r["title"]).strip() or "report"
    return FileResponse(path, media_type=kind, headers=_attachment(f"{safe}.{r['format']}"))


@router.get("/history")
def history(dataset_id: str | None = Query(default=None)):
    where, params = ("WHERE x.dataset_id = %s", (dataset_id,)) if dataset_id else ("", ())
    with tx() as t:
        return {
            "analyses": t.all(f"SELECT x.id, x.dataset_id, x.version_id, x.kind, x.title, x.params_json, x.created_at, d.name AS dataset_name FROM analyses x JOIN datasets d ON d.id = x.dataset_id {where} ORDER BY x.created_at DESC LIMIT 100", params),
            "conversations": t.all(f"SELECT x.id, x.dataset_id, x.version_id, x.title, x.created_at, d.name AS dataset_name FROM conversations x JOIN datasets d ON d.id = x.dataset_id {where} ORDER BY x.created_at DESC LIMIT 100", params),
            "activity": t.all(f"SELECT x.id, x.dataset_id, x.kind, x.message, x.created_at, d.name AS dataset_name FROM activity_log x LEFT JOIN datasets d ON d.id = x.dataset_id {where} ORDER BY x.created_at DESC LIMIT 200", params),
        }
