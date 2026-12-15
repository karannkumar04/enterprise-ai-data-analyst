import hashlib
import io

from openpyxl import Workbook, load_workbook

from app.config import settings
from app.db import tx
from app.services import datasets
from conftest import SAMPLE


def rows(api, version, **body):
    return api.post("/api/rows", json={"version_id": version, **body}).json()


def test_upload_profile_and_preview(api, sample):
    v = api.get(f"/api/versions/{sample['versions'][0]['id']}").json()
    assert v["row_count"] == 1223 and v["kind"] == "raw"
    assert {c["name"]: c["type"] for c in v["profile"]["columns"]} == {"Order ID": "identifier", "Order Date": "date", "Department": "category", "Category": "category", "Region": "category",
                                                                       "Quantity": "number", "Unit Price": "number", "Revenue": "number", "Customer Email": "text"}
    page = rows(api, v["id"], page=2, page_size=10)
    assert page["total"] == 1223 and page["rows"][0]["row"] == 12


def test_bad_uploads_are_refused(upload):
    cases = [("", "a.csv", 422), ("a,b\n", "a.csv", 422), ("a,b\n1,2,3\n", "a.csv", 422), ("x", "a.exe", 415), ("not a zip", "a.xlsx", 422), (b"PK\x03\x04zzz", "a.csv", 422), (b"a,b\n\x00,1\n", "a.csv", 422), ('a,b\n"1,2\n', "a.csv", 422)]
    for content, name, status in cases:
        r = upload(content, name)
        assert r.status_code == status and r.json()["error"]["message"], name


def test_file_name_cannot_escape_storage(api, upload):
    d = upload("a,b\n1,2\n", "../../../evil.csv").json()
    assert d["original_filename"] == "evil.csv"
    with tx() as t:
        path = t.one("SELECT file_path FROM dataset_versions WHERE dataset_id = %s", (d["id"],))["file_path"]
    assert path == f"raw/{d['id']}/original.csv"


def test_sql_in_input_is_just_text(api):
    name = "x'); DROP TABLE datasets; --"
    d = api.post("/api/datasets", files={"file": ("a.csv", b"a,b\n1,2\n")}, data={"name": name}).json()
    assert api.get(f"/api/datasets/{d['id']}").json()["name"] == name
    assert api.get("/api/datasets/' OR '1'='1").status_code == 404


def test_excel_upload_asks_for_sheet(upload):
    book = Workbook()
    book.active.append(["Team", "Cost"])
    book.active.append(["A", 5.0])
    book.create_sheet("Other").append(["x"])
    buf = io.BytesIO()
    book.save(buf)
    r = upload(buf.getvalue(), "b.xlsx")
    assert r.json()["error"]["sheets"] == ["Sheet", "Other"]
    assert upload(buf.getvalue(), "b.xlsx", sheet="Sheet").json()["versions"][0]["row_count"] == 1


def test_cleaning_needs_approval_and_keeps_the_original(api, sample):
    vid = sample["versions"][0]["id"]
    found = api.get(f"/api/versions/{vid}/suggestions").json()
    risky = [s for s in found if s["risk"] == "review"]
    assert risky and any(s["type"] == "remove_possible_duplicates" for s in risky)
    assert next(s for s in found if s["type"] == "remove_possible_duplicates")["affected"] == 9
    ops = [{k: s[k] for k in ("type", "column", "params")} for s in found if s["type"] != "drop_missing_rows"]
    plan = api.post("/api/cleaning/plans", json={"version_id": vid, "operations": ops}).json()
    assert plan["after"]["score"] > plan["before"]["score"] and plan["changes"]
    assert len(api.get(f"/api/datasets/{sample['id']}").json()["versions"]) == 1  # a preview saves no data

    url = f"/api/cleaning/plans/{plan['plan_id']}/approve"
    assert api.post(url, json={"approved": False}).status_code == 422
    r = api.post(url, json={"approved": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "approval_needed"
    review = [s["id"] for s in plan["steps"] if s["risk"] == "review"]
    done = api.post(url, json={"approved": True, "approved_review_steps": review}).json()
    assert done["version_no"] == 1 and done["row_count"] == plan["after"]["rows"] == 1200 and done["quality_score"] == plan["after"]["score"]
    assert api.post(url, json={"approved": True, "approved_review_steps": review}).status_code == 409  # once only

    v = datasets.version(vid)
    stored = datasets.storage_path(v["file_path"]).read_bytes()
    assert hashlib.sha256(stored).hexdigest() == hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
    assert rows(api, vid)["total"] == 1223
    log = api.get(f"/api/datasets/{sample['id']}/cleaning-log").json()
    assert len(log) == len(plan["steps"]) and all(s["result_version_no"] == 1 for s in log)

    datasets._cache.clear()  # reading the stored cleaned file gives the same data
    fresh = api.get(f"/api/versions/{done['version_id']}").json()
    assert fresh["estimates"]["Revenue"] > 0  # filled values are declared wherever totals are shown
    assert fresh["quality"]["totals"]["invalid_cells"] == 0 and rows(api, fresh["id"])["total"] == 1200


def test_rejected_plan_changes_nothing(api, sample):
    vid = sample["versions"][0]["id"]
    plan = api.post("/api/cleaning/plans", json={"version_id": vid, "operations": [{"type": "unify_spelling", "column": "Department"}]}).json()
    assert api.post(f"/api/cleaning/plans/{plan['plan_id']}/reject").json() == {"status": "rejected"}
    assert api.post(f"/api/cleaning/plans/{plan['plan_id']}/approve", json={"approved": True}).status_code == 409
    assert len(api.get(f"/api/datasets/{sample['id']}").json()["versions"]) == 1


def test_analytics_match_an_independent_total(api, sample):
    import csv

    total = 0.0
    for r in csv.DictReader(SAMPLE.open(encoding="utf-8")):
        text = r["Revenue"].replace("$", "").replace(",", "")
        total += float(text) if text not in ("", "N/A") else 0
    o = api.post("/api/analytics/overview", json={"version_id": sample["versions"][0]["id"], "split_by": "Region", "save": True}).json()
    assert o["choices"]["metric"] == "Revenue" and o["choices"]["group_by"] == "Department"
    assert abs(o["breakdown"]["overall"] - total) < 0.01
    assert abs(sum(p["value"] or 0 for p in o["trend"]["points"]) - total) < 0.01
    assert any(a["id"] == o["analysis_id"] for a in api.get("/api/history", params={"dataset_id": sample["id"]}).json()["analyses"])


def test_reports(api, sample):
    vid = sample["versions"][0]["id"]
    filters = {"match": "all", "conditions": [{"column": "Region", "op": "equals", "value": "North"}]}
    pdf = api.post("/api/reports", json={"version_id": vid, "title": "Q <review> & more", "format": "pdf", "filters": filters})
    assert pdf.status_code == 201 and api.get(f"/api/reports/{pdf.json()['id']}/download").content.startswith(b"%PDF")
    x = api.post("/api/reports", json={"version_id": vid, "title": "Numbers", "format": "xlsx", "filters": filters}).json()
    book = load_workbook(io.BytesIO(api.get(f"/api/reports/{x['id']}/download").content))
    assert {"Summary", "Trend", "Breakdown", "Data quality", "Data"} <= set(book.sheetnames)
    assert book["Data"].max_row - 1 == rows(api, vid, filters=filters)["total"]


def test_formulas_in_data_stay_text(api, upload):
    vid = upload('name,qty\n=HYPERLINK("http://x"),1\n+cmd,2\n').json()["versions"][0]["id"]
    x = api.post("/api/reports", json={"version_id": vid, "title": "t", "format": "xlsx"}).json()
    cell = load_workbook(io.BytesIO(api.get(f"/api/reports/{x['id']}/download").content))["Data"]["A2"]
    assert cell.data_type == "s"
    assert "'=HYPERLINK" in api.get(f"/api/versions/{vid}/download").content.decode("utf-8-sig")


def test_odd_but_valid_data(api, upload):
    for text in ("only\n1\n", "a,b\n,\n1,\n", "name,when\nx,2025-01-01\n", "a;b\n1;2\n", "t,t\n1,2\n", "c\nfoo bar\n\"line\nbreak\"\n"):
        d = upload(text).json()
        vid = d["versions"][0]["id"]
        for fmt in ("pdf", "xlsx"):
            assert api.post("/api/reports", json={"version_id": vid, "title": "t", "format": fmt}).status_code == 201, text
        assert api.post("/api/analytics/overview", json={"version_id": vid}).status_code == 200
        assert api.get(f"/api/versions/{vid}/suggestions").status_code == 200


def test_other_websites_are_blocked(api):
    assert api.get("/api/datasets", headers={"origin": "https://evil.example"}).status_code == 403
    assert api.get("/api/datasets", headers={"host": "evil.example"}).status_code == 403


def test_dashboard_and_health(api, sample):
    assert api.get("/api/dashboard").json()["totals"]["datasets"] >= 1
    h = api.get("/api/health").json()
    assert h["database"] is True and h["ai_configured"] is False
    r = api.post("/api/assistant/ask", json={"version_id": sample["versions"][0]["id"], "question": "Total revenue?"})
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["error"]["message"]
    assert settings.anthropic_api_key == ""
