"""PDF (ReportLab) and Excel (OpenPyXL) reports, built from the same calculations as the Analytics page."""
import math
import os
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..db import log_activity, new_id, now, tx
from ..engine import analytics
from . import cleaning, datasets

NAVY, BLUE, INK, MUTED, RULE = (colors.HexColor(c) for c in ("#0f1b3d", "#2563eb", "#1e293b", "#64748b", "#e2e8f0"))
MAX_DATA_ROWS = 100_000
_FONTS = [(r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
          ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
          ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
_font = None


def fonts() -> tuple[str, str]:
    """Prefer a system font that covers ₹ and accented text; Helvetica is the fallback."""
    global _font
    if _font is None:
        _font = ("Helvetica", "Helvetica-Bold")
        for regular, bold in _FONTS:
            if os.path.exists(regular) and os.path.exists(bold):
                pdfmetrics.registerFont(TTFont("Report", regular))
                pdfmetrics.registerFont(TTFont("Report-Bold", bold))
                _font = ("Report", "Report-Bold")
                break
    return _font


def fmt(value, unit=None) -> str:
    if value is None:
        return "–"
    text = f"{value:,.0f}" if float(value).is_integer() or abs(value) >= 10000 else f"{value:,.2f}"
    return f"{unit or ''}{text}"


def short(value: float) -> str:
    for size, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= size:
            return f"{value / size:.1f}".rstrip("0").rstrip(".") + suffix
    return f"{value:.4g}"


def clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def _ticks(low: float, high: float) -> list[float]:
    span = (high - low) or abs(high) or 1
    step = 10 ** math.floor(math.log10(span / 4))
    step *= next(m for m in (1, 2, 5, 10) if span / (step * m) <= 5)
    start, end = math.floor(low / step), math.ceil(high / step)
    return [i * step for i in range(start, end + 1)]


def line_chart(points: list[dict], width=480, height=165) -> Drawing:
    regular, bold = fonts()
    d = Drawing(width, height)
    values = [p["value"] for p in points if p["value"] is not None]
    ticks = _ticks(min(0, *values), max(0, *values))
    left, bottom, right, top = 46, 22, width - 30, height - 14
    y = lambda v: bottom + (v - ticks[0]) / (ticks[-1] - ticks[0]) * (top - bottom)
    x = lambda i: left + (right - left) * (i / (len(points) - 1) if len(points) > 1 else 0.5)
    for t in ticks:
        d.add(Line(left, y(t), right, y(t), strokeColor=RULE, strokeWidth=0.6))
        d.add(String(left - 6, y(t) - 3, short(t), fontName=regular, fontSize=7.5, fillColor=MUTED, textAnchor="end"))
    every = max(1, math.ceil(len(points) / 7))
    for i in range(0, len(points), every):
        d.add(String(x(i), 7, points[i]["period"], fontName=regular, fontSize=7.5, fillColor=MUTED, textAnchor="middle"))
    run = []
    for i, p in enumerate([*points, {"value": None}]):
        if p["value"] is not None:
            run += [x(i), y(p["value"])]
            continue
        if len(run) > 2:
            d.add(PolyLine(run, strokeColor=BLUE, strokeWidth=1.8, strokeLineJoin=1))
        elif run:
            d.add(Circle(run[0], run[1], 2.4, fillColor=BLUE, strokeColor=None))
        run = []
    i = max(i for i, p in enumerate(points) if p["value"] is not None)
    d.add(Circle(x(i), y(points[i]["value"]), 3, fillColor=BLUE, strokeColor=colors.white, strokeWidth=1))
    before = next((p["value"] for p in reversed(points[:i]) if p["value"] is not None), points[i]["value"])
    d.add(String(min(x(i), width - 34), y(points[i]["value"]) + (7 if before <= points[i]["value"] else -13), short(points[i]["value"]), fontName=bold, fontSize=8, fillColor=INK, textAnchor="middle"))
    return d


def bar_chart(rows: list[dict], width=480) -> Drawing:
    regular, bold = fonts()
    rows = [r for r in rows if r["value"] is not None][:10]
    step = 20
    d = Drawing(width, step * len(rows) + 4)
    low, high = min(0, *(r["value"] for r in rows), 0), max(0, *(r["value"] for r in rows), 0)
    left, right = 130, width - 60
    if low < 0:
        left += 40
    scale = (right - left) / ((high - low) or 1)
    zero = left - low * scale
    for i, r in enumerate(rows):
        yy = step * (len(rows) - 1 - i) + 4
        size = r["value"] * scale
        d.add(String(120, yy + 4, clip(r["group"], 24), fontName=regular, fontSize=8, fillColor=INK, textAnchor="end"))
        d.add(Rect(zero + min(size, 0), yy, max(abs(size), 0.5), 12, fillColor=BLUE, strokeColor=None, rx=1.5, ry=1.5))
        d.add(String(zero + size + (5 if size >= 0 else -5), yy + 3, fmt(r["value"]), fontName=bold, fontSize=8, fillColor=INK, textAnchor="start" if size >= 0 else "end"))
    return d


def _gather(v: dict, params: dict) -> dict:
    data = analytics.Data(datasets.frames(v)[1], v["profile"], params.get("filters"))
    result = analytics.overview(data, params.get("metric"), params.get("date_column"), params.get("group_by"), agg=params.get("agg"))
    return {"overview": result, "steps": cleaning.lineage(v), "estimates": cleaning.estimates(v), "index": data.frame.index}


def _estimate_note(g: dict) -> str:
    filled = {c: n for c, n in g["estimates"].items() if n}
    return "" if not filled else "Some empty cells were filled during cleaning and are included in these figures: " + ", ".join(f"{c} ({n:,})" for c, n in filled.items()) + "."


def build_pdf(path: Path, v: dict, title: str, g: dict) -> None:
    regular, bold = fonts()
    o, q = g["overview"], v["quality"]
    style = lambda name, **k: ParagraphStyle(name, **({"fontName": regular, "fontSize": 9.5, "leading": 13.5, "textColor": INK} | k))
    body, small = style("b"), style("s", fontSize=8, leading=11, textColor=MUTED)
    head = style("h", fontName=bold, fontSize=13, leading=17, spaceBefore=14, spaceAfter=6, textColor=NAVY, keepWithNext=1)
    cell, cell_bold = style("c", fontSize=8.5, leading=11), style("cb", fontName=bold, fontSize=8.5, leading=11)
    p = lambda text, st=body: Paragraph(escape(str(text)), st)
    version = "Raw data" if v["kind"] == "raw" else f"Cleaned version {v['version_no']}"
    units = {k["column"]: k.get("unit") for k in o["kpis"]}

    def table(rows, widths):
        t = Table([[p(c, cell_bold if i == 0 else cell) for c in r] for i, r in enumerate(rows)], colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    story = [p(title, style("t", fontName=bold, fontSize=21, leading=26, textColor=NAVY)), Spacer(1, 4),
             p(f"{v['dataset_name']} · {version} · Created {datetime.now():%d %b %Y}", small), p(f"Rows included: {o['filter']} ({o['rows_matching']:,} of {o['rows_in_dataset']:,})", small), Spacer(1, 12)]
    tiles = o["kpis"][:4]
    t = Table([[p(k["label"], small) for k in tiles], [p(fmt(k["value"], k.get("unit")), style("k", fontName=bold, fontSize=15, leading=19, textColor=NAVY)) for k in tiles]], colWidths=[170 * mm / len(tiles)] * len(tiles))
    t.setStyle(TableStyle([("BOX", (i, 0), (i, 1), 0.7, RULE) for i in range(len(tiles))] + [("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, 1), (-1, 1), 9)]))
    story.append(t)
    tr, br = o["trend"], o["breakdown"]
    unit = units.get(o["choices"]["metric"])
    if tr and any(x["value"] is not None for x in tr["points"]):
        block = [p(f"{tr['measure']} by {tr['grain']}", head)]
        if tr["change"]:
            c = tr["change"]
            pct = f" ({c['percent']:+.1f}%)" if c["percent"] is not None else ""
            block.append(p(f"{c['to_period']}: {fmt(c['to_value'], unit)}, compared with {fmt(c['from_value'], unit)} in {c['from_period']}{pct}."))
        block += [Spacer(1, 6), line_chart(tr["points"])] + [p(n, small) for n in tr["notes"]]
        story.append(KeepTogether(block))
    if br and any(r["value"] is not None for r in br["rows"]):
        block = [p(f"{br['measure']} by {br['group_by']}", head), bar_chart(br["rows"])]
        hidden = br["groups_total"] - min(len([r for r in br["rows"] if r["value"] is not None]), 10)
        if hidden:
            block.append(p(f"{hidden} more groups aren't shown.", small))
        story.append(KeepTogether(block))
    story += [p("Data quality", head), p(f"Quality score: {q['score']} out of 100, for the whole version before any filter."), Spacer(1, 6)]
    if q["issues"]:
        story.append(table([["Column", "Finding", "Count", "Detail"]] + [[i["column"] or "Whole rows", i["title"], f"{i['count']:,}", clip(i["detail"], 220)] for i in q["issues"][:15]], [32 * mm, 38 * mm, 18 * mm, 82 * mm]))
        if len(q["issues"]) > 15:
            story.append(p(f"{len(q['issues']) - 15} more findings are in the app.", small))
    else:
        story.append(p("No problems found."))
    if g["steps"]:
        story += [p("Cleaning applied", head), table([["Step", "Change", "Affected", "Approval"]] + [[str(i), s["description"], f"{s['affected_count']:,}", "Reviewed" if s["risk"] == "review" else "Standard"] for i, s in enumerate(g["steps"], 1)], [14 * mm, 112 * mm, 22 * mm, 22 * mm])]
    skipped = (br or tr or {}).get("rows_without_value", 0)
    story += [p("How these figures were calculated", head), p("All figures were calculated directly from the dataset by fixed code. Values that were missing or could not be read are left out of totals and averages."
                                                             + (f" For {o['choices']['metric']}, that is {skipped:,} rows." if skipped else "")
                                                             + (" " + _estimate_note(g) if _estimate_note(g) else ""))]

    def footer(canvas, doc):
        canvas.setFont(regular, 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(20 * mm, 11 * mm, clip(title, 80))
        canvas.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Page {doc.page}")

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm, title=title, author="AI Data Analyst").build(story, onFirstPage=footer, onLaterPages=footer)


def build_xlsx(path: Path, v: dict, title: str, g: dict, include_data: bool) -> None:
    o, q, book = g["overview"], v["quality"], Workbook()
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    def put(ws, row, col, value):
        if isinstance(value, str):
            value = ILLEGAL_CHARACTERS_RE.sub("", value)[:32000]
        cell = ws.cell(row, col, value)
        if isinstance(value, str) and cell.data_type == "f":
            cell.data_type = "s"  # text from the dataset must never become a live formula
        return cell

    def sheet(name, header, rows, widths):
        ws = book.create_sheet(name)
        for j, h in enumerate(header, 1):
            c = put(ws, 1, j, h)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0F1B3D"), Alignment(vertical="center")
            ws.column_dimensions[get_column_letter(j)].width = widths[j - 1]
        for i, r in enumerate(rows, 2):
            for j, value in enumerate(r, 1):
                c = put(ws, i, j, value)
                if isinstance(value, float):
                    c.number_format = "#,##0.00"
                elif isinstance(value, int):
                    c.number_format = "#,##0"
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{len(rows) + 1}"
        return ws

    ws = book.active
    ws.title = "Summary"
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 34, 60
    put(ws, 1, 1, title).font = Font(bold=True, size=16, color="0F1B3D")
    info = [("Dataset", v["dataset_name"]), ("Version", "Raw data" if v["kind"] == "raw" else f"Cleaned version {v['version_no']}"), ("Created", datetime.now().strftime("%Y-%m-%d %H:%M")),
            ("Rows included", o["filter"]), ("Rows matching", o["rows_matching"]), ("Rows in dataset", o["rows_in_dataset"]), ("Quality score", q["score"])] + ([("Filled values", _estimate_note(g))] if _estimate_note(g) else [])
    for i, (a, b) in enumerate(info + [(f"{k['label']}{' (' + k['unit'] + ')' if k.get('unit') else ''}", k["value"]) for k in o["kpis"][1:]], 3):
        put(ws, i, 1, a).font = Font(bold=True)
        c = put(ws, i, 2, b)
        c.alignment = Alignment(horizontal="left", wrap_text=True)
        if isinstance(b, (int, float)):
            c.number_format = "#,##0.##" if isinstance(b, float) and not b.is_integer() else "#,##0"
    tr, br = o["trend"], o["breakdown"]
    if tr and tr["points"]:
        ws = sheet("Trend", [tr["grain"].title(), tr["measure"]], [[p["period"], p["value"]] for p in tr["points"]], [16, 24])
        chart = LineChart()
        chart.title, chart.legend, chart.height, chart.width = f"{tr['measure']} by {tr['grain']}", None, 8, 18
        chart.add_data(Reference(ws, min_col=2, min_row=1, max_row=len(tr["points"]) + 1), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=len(tr["points"]) + 1))
        chart.x_axis.delete = chart.y_axis.delete = False
        ws.add_chart(chart, "D2")
    if br and br["rows"]:
        shares = any("share_percent" in r for r in br["rows"])
        ws = sheet("Breakdown", [br["group_by"], br["measure"], "Rows"] + (["Share %"] if shares else []),
                   [[r["group"], r["value"], r["rows"]] + ([r.get("share_percent")] if shares else []) for r in br["rows"]], [28, 24, 12, 12])
        chart = BarChart()
        chart.type, chart.title, chart.legend, chart.height, chart.width = "bar", f"{br['measure']} by {br['group_by']}", None, 9, 18
        chart.add_data(Reference(ws, min_col=2, min_row=1, max_row=len(br["rows"]) + 1), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=len(br["rows"]) + 1))
        chart.x_axis.delete = chart.y_axis.delete = False
        chart.x_axis.scaling.orientation = "maxMin"
        ws.add_chart(chart, "F2")
    sheet("Data quality", ["Severity", "Column", "Finding", "Count", "Detail"], [[i["severity"], i["column"] or "Whole rows", i["title"], i["count"], i["detail"]] for i in q["issues"]], [12, 24, 34, 10, 90])
    if g["steps"]:
        sheet("Cleaning log", ["Version", "Step", "Change", "Affected", "Approval", "Time (UTC)"],
              [[s["result_version_no"], s["step_no"], s["description"], s["affected_count"], "Reviewed" if s["risk"] == "review" else "Standard", s["created_at"]] for s in g["steps"]], [10, 8, 80, 12, 12, 24])
    if include_data:
        frame, typed = (f.loc[g["index"][:MAX_DATA_ROWS]] for f in datasets.frames(v))
        kinds = {c["name"]: c["type"] for c in v["profile"]["columns"]}
        columns = []
        for c in frame.columns:
            # Readable numbers and dates become real Excel values. Anything unreadable stays as its original text.
            good = typed[c].notna()
            if kinds[c] == "number":
                columns.append([float(t) if ok else raw for t, ok, raw in zip(typed[c], good, frame[c])])
            elif kinds[c] == "date":
                columns.append([t.to_pydatetime() if ok and t.year >= 1900 else raw for t, ok, raw in zip(typed[c], good, frame[c])])
            else:
                columns.append(list(frame[c]))
        ws = sheet("Data", list(frame.columns), [], [18] * len(frame.columns))
        for j, (name, column) in enumerate(zip(frame.columns, columns), 1):
            timed = kinds[name] == "date" and bool((typed[name].dt.normalize() != typed[name])[typed[name].notna()].any())
            for i, value in enumerate(column, 2):
                if value is None:
                    continue
                c = put(ws, i, j, value)
                if isinstance(value, datetime):
                    c.number_format = "yyyy-mm-dd hh:mm" if timed else "yyyy-mm-dd"
        if len(g["index"]) > MAX_DATA_ROWS:
            put(book["Summary"], 2, 1, f"The Data sheet holds the first {MAX_DATA_ROWS:,} of {len(g['index']):,} rows.")
    book.save(path)


def create(params: dict) -> dict:
    v = datasets.version(params["version_id"])
    g = _gather(v, params)
    report_id, ext = new_id(), params["format"]
    relative = f"reports/{report_id}.{ext}"
    path = datasets.storage_path(relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        build_pdf(path, v, params["title"], g) if ext == "pdf" else build_xlsx(path, v, params["title"], g, params["include_data"])
        row = dict(id=report_id, dataset_id=v["dataset_id"], version_id=v["id"], title=params["title"], format=ext, file_path=relative, size_bytes=path.stat().st_size, params_json=params, created_at=now())
        with tx() as t:
            t.insert("reports", **row)
            log_activity(t, "report", f"Created {ext.upper()} report “{params['title']}”", v["dataset_id"], {"report_id": report_id})
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return {"id": report_id, "title": params["title"], "format": ext, "size_bytes": row["size_bytes"]}
