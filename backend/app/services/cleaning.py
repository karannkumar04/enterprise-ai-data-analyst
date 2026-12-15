"""Preview → approve → apply. A plan is fixed when previewed, can be decided once, and never edits its source."""
from ..db import dumps, log_activity, new_id, now, tx
from ..engine import cleaning, ingest, profiling, quality
from ..errors import AppError, not_found
from . import datasets


def _summary(q: dict, df) -> dict:
    return {"score": q["score"], "columns": len(df.columns), **q["totals"]}


def suggestions(dataset_id: str, version_id: str) -> list[dict]:
    v = datasets.version(version_id, dataset_id)
    return cleaning.suggest(datasets.frames(v)[0], profiling.types_of(v["profile"]))


def preview(dataset_id: str, version_id: str, operations: list[dict]) -> dict:
    v = datasets.version(version_id, dataset_id)
    df, types = datasets.frames(v)[0], profiling.types_of(v["profile"])
    after, steps, changes, removed = cleaning.run(df, operations, types)
    if not any(s["affected"] for s in steps):
        raise AppError("These steps wouldn't change anything in this version.", 422, "no_changes")
    q = quality.inspect(after, profiling.profile(after, types))
    result = {"before": _summary(v["quality"], df), "after": _summary(q, after), "steps": steps, "changes": changes[:120], "removed_rows": removed[:60]}
    plan_id = new_id()
    with tx() as t:
        t.insert("cleaning_plans", id=plan_id, dataset_id=dataset_id, source_version_id=version_id, status="pending",
                 operations_json=[{k: s[k] for k in ("type", "column", "params")} for s in steps], preview_json=result, created_at=now())
        log_activity(t, "cleaning_preview", f"Previewed {len(steps)} cleaning steps for {v['dataset_name']}", dataset_id)
    return {"plan_id": plan_id, "status": "pending", **result}


def _plan(plan_id: str) -> dict:
    with tx() as t:
        plan = t.one("SELECT * FROM cleaning_plans WHERE id = %s", (plan_id,))
    if not plan:
        raise not_found("This cleaning plan")
    return plan


def approve(plan_id: str, approved_steps: list[str]) -> dict:
    plan = _plan(plan_id)
    if plan["status"] != "pending":
        raise AppError("This plan has already been decided. Create a new preview.", 409, "already_decided")
    needed = {s["id"]: s["description"] for s in plan["preview"]["steps"] if s["risk"] == "review"}
    waiting = [text for key, text in needed.items() if key not in approved_steps]
    if waiting:
        raise AppError("Approve each step marked for review first.", 409, "approval_needed", steps=waiting)
    with tx() as t:  # claims the plan, so a double click can't apply it twice
        if t.execute("UPDATE cleaning_plans SET status = %s WHERE id = %s AND status = %s", ("applying", plan_id, "pending")) != 1:
            raise AppError("This plan has already been decided. Create a new preview.", 409, "already_decided")
    path = None
    try:
        v = datasets.version(plan["source_version_id"])
        types = profiling.types_of(v["profile"])
        after, steps, _, _ = cleaning.run(datasets.frames(v)[0], plan["operations"], types)
        with tx() as t:
            number = t.one("SELECT MAX(version_no) AS n FROM dataset_versions WHERE dataset_id = %s", (v["dataset_id"],))["n"] + 1
            relative = f"cleaned/{v['dataset_id']}/v{number}_{plan_id[:8]}.csv"
            path = datasets.storage_path(relative)
            ingest.write_clean_csv(after, path)
            new = datasets.add_version(t, v["dataset_id"], number, "cleaned", relative, after, types, source=v["id"])
            for i, s in enumerate(steps, 1):
                t.insert("cleaning_logs", id=new_id(), dataset_id=v["dataset_id"], plan_id=plan_id, source_version_id=v["id"], result_version_id=new["id"], step_no=i,
                         operation=s["type"], column_name=s["column"], params_json=s["params"], risk=s["risk"], description=s["description"][:600],
                         affected_count=s["affected"], created_at=now())
            t.execute("UPDATE cleaning_plans SET status = %s, result_version_id = %s, approved_operations_json = %s, decided_at = %s WHERE id = %s",
                      ("applied", new["id"], dumps(sorted(needed)), now(), plan_id))
            log_activity(t, "cleaning_applied", f"Created cleaned version {number} of {v['dataset_name']}", v["dataset_id"], {"steps": len(steps)})
        return {"version_id": new["id"], "version_no": number, "quality_score": new["quality_score"], "row_count": new["row_count"]}
    except BaseException:
        if path:
            path.unlink(missing_ok=True)
        with tx() as t:
            t.execute("UPDATE cleaning_plans SET status = %s, decided_at = %s WHERE id = %s", ("failed", now(), plan_id))
        raise


def reject(plan_id: str) -> dict:
    plan = _plan(plan_id)
    with tx() as t:
        if t.execute("UPDATE cleaning_plans SET status = %s, decided_at = %s WHERE id = %s AND status = %s", ("rejected", now(), plan_id, "pending")) != 1:
            raise AppError("This plan has already been decided.", 409, "already_decided")
        log_activity(t, "cleaning_rejected", "Discarded a cleaning plan. No data was changed", plan["dataset_id"])
    return {"status": "rejected"}


def lineage(v: dict) -> list[dict]:
    """The steps that led to this version, oldest first, following its source versions."""
    steps, found = logs(v["dataset_id"]) if v["source_version_id"] else [], []
    while v and v["source_version_id"]:
        found = [s for s in steps if s["result_version_id"] == v["id"]] + found
        v = datasets.version(v["source_version_id"])
    return found


def estimates(v: dict) -> dict[str, int]:
    """{column: number of cells filled with an estimate} for this version."""
    out: dict[str, int] = {}
    for s in lineage(v):
        if s["operation"] == "fill_missing":
            out[s["column_name"]] = out.get(s["column_name"], 0) + s["affected_count"]
    return out


def logs(dataset_id: str) -> list[dict]:
    with tx() as t:
        return t.all("SELECT l.*, s.version_no AS source_version_no, r.version_no AS result_version_no FROM cleaning_logs l "
                     "JOIN dataset_versions s ON s.id = l.source_version_id JOIN dataset_versions r ON r.id = l.result_version_id "
                     "WHERE l.dataset_id = %s ORDER BY r.version_no DESC, l.step_no", (dataset_id,))
