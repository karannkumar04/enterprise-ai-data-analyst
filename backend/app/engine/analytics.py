"""Calculations. All work on the typed frame, and all report how many rows they used."""
import numpy as np
import pandas as pd

from ..errors import AppError
from .filtering import describe, filter_mask
from .profiling import pick_columns, types_of

AGGS = {"sum", "mean", "median", "min", "max", "count", "count_distinct"}
GRAINS = {"day": "D", "week": "W", "month": "M", "quarter": "Q", "year": "Y"}
MISSING, OTHER = "(empty)", "All other values"


class Data:
    """A typed frame with its filter applied."""

    def __init__(self, frame: pd.DataFrame, profile: dict, filters: dict | None = None):
        self.profile, self.types, self.filters = profile, types_of(profile), filters
        self.total = len(frame)
        self.frame = frame[filter_mask(frame, self.types, filters)]
        self.columns = {c["name"]: c for c in profile["columns"]}

    def need(self, column: str | None, *kinds: str) -> str:
        if column not in self.types:
            raise AppError(f"There is no column called {column}.", 422, "bad_column")
        if kinds and self.types[column] not in kinds:
            raise AppError(f"{column} is a {self.types[column]} column. This needs a {' or '.join(kinds)} column.", 422, "bad_column")
        return column

    def scope(self) -> dict:
        return {"filter": describe(self.filters), "rows_matching": len(self.frame), "rows_in_dataset": self.total}

    def check(self, agg: str, metric: str | None) -> None:
        if agg not in AGGS:
            raise AppError(f"Unknown calculation: {agg}.", 422, "bad_calculation")
        if agg == "count":
            return
        self.need(metric, *(() if agg == "count_distinct" else ("number",)))


def _value(s: pd.Series | None, agg: str, size: int):
    if agg == "count":
        return size
    if agg == "count_distinct":
        return int(s.nunique())
    s = s.dropna()
    return float(getattr(s, agg)()) if len(s) else None


def label(agg: str, metric: str | None) -> str:
    words = {"sum": "Total", "mean": "Average", "median": "Median", "min": "Lowest", "max": "Highest", "count_distinct": "Distinct"}
    return "Number of rows" if agg == "count" else f"{words[agg]} {metric}"


def _skipped(d: Data, agg: str, metric: str | None) -> int:
    return 0 if agg == "count" else int(d.frame[metric].isna().sum())


def single(d: Data, agg: str, metric: str | None = None) -> dict:
    d.check(agg, metric)
    return {"measure": label(agg, metric), "value": _value(d.frame[metric] if agg != "count" else None, agg, len(d.frame)),
            "rows_without_value": _skipped(d, agg, metric), **d.scope()}


def breakdown(d: Data, agg: str, metric: str | None, group_by: str, split_by: str | None = None, sort: str = "desc", limit: int = 12) -> dict:
    d.check(agg, metric)
    d.need(group_by, "category", "boolean", "text", "identifier")
    if split_by:
        d.need(split_by, "category", "boolean")
        if split_by == group_by:
            raise AppError("Choose two different columns to compare.", 422, "bad_column")
    f = d.frame
    keys = f[group_by].fillna(MISSING)
    total = _value(f[metric] if agg != "count" else None, agg, len(f))
    rows = []
    for key, part in f.groupby(keys, sort=False):
        value = _value(part[metric] if agg != "count" else None, agg, len(part))
        row = {"group": str(key), "value": value, "rows": len(part)}
        if agg in ("sum", "count") and total and value is not None and total > 0:
            row["share_percent"] = round(100 * value / total, 2)
        rows.append(row)
    rows.sort(key=lambda r: r["group"])
    rows.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0) if sort == "desc" else (r["value"] or 0)))
    limit = max(1, min(limit, 100))
    result = {"measure": label(agg, metric), "group_by": group_by, "rows": rows[:limit], "groups_total": len(rows), "groups_not_shown": max(0, len(rows) - limit),
              "overall": total, "rows_without_value": _skipped(d, agg, metric), **d.scope()}
    if split_by:
        names = f[split_by].fillna(MISSING).astype(str)
        # Fixed by the whole column, so a filter never changes which colour a value gets.
        ranked = [t["value"] for t in d.columns[split_by].get("top_values", [])] + [MISSING]
        present = [n for n in ranked if (names == n).any()]
        top = present if len(present) <= 5 else present[:4]
        split = names.where(names.isin(top), OTHER)
        series = top + ([OTHER] if len(present) > 5 else [])
        shown = {r["group"] for r in result["rows"]}
        table = {g: {"group": g} for g in (r["group"] for r in result["rows"])}
        for (g, s), part in f.groupby([keys.astype(str), split], sort=False):
            if g in shown:
                table[g][s] = _value(part[metric] if agg != "count" else None, agg, len(part))
        result |= {"split_by": split_by, "series": series, "split_rows": list(table.values())}
    return result


def auto_grain(values: pd.Series) -> str:
    days = (values.max() - values.min()).days
    return "day" if days <= 45 else "week" if days <= 180 else "month" if days <= 365 * 4 else "quarter" if days <= 365 * 12 else "year"


def trend(d: Data, agg: str, metric: str | None, date_column: str, grain: str | None = None) -> dict:
    d.check(agg, metric)
    d.need(date_column, "date")
    f = d.frame[d.frame[date_column].notna()]
    base = {"measure": label(agg, metric), "date_column": date_column, "rows_without_date": int(d.frame[date_column].isna().sum()),
            "rows_without_value": _skipped(d, agg, metric), **d.scope()}
    if f.empty:
        return base | {"grain": grain or "month", "points": [], "change": None, "notes": ["No rows with a date match this filter."]}
    grain = grain or auto_grain(f[date_column])
    if grain not in GRAINS:
        raise AppError(f"Unknown time period: {grain}.", 422, "bad_calculation")
    periods = f[date_column].dt.to_period(GRAINS[grain])
    span = pd.period_range(periods.min(), periods.max(), freq=GRAINS[grain])
    if len(span) > 1500:
        raise AppError("That range has too many periods to plot. Choose a longer period or narrow the dates.", 422, "too_many_points")
    found = {p: _value(part[metric] if agg != "count" else None, agg, len(part)) for p, part in f.groupby(periods)}
    names = {"week": lambda p: p.start_time.strftime("%Y-%m-%d"), "quarter": lambda p: f"{p.year} Q{p.quarter}"}
    points = [{"period": names.get(grain, str)(p), "value": found.get(p, 0 if agg == "count" else None)} for p in span]
    notes = []
    if any(p["value"] is None for p in points):
        notes.append("Periods with no data are left as gaps.")
    last_day = f[date_column].max().normalize()
    if grain != "day" and last_day < span[-1].end_time.normalize():
        notes.append(f"The last period may be incomplete: the data ends on {last_day:%Y-%m-%d}.")
    change = None
    if len(points) >= 2 and points[-1]["value"] is not None and points[-2]["value"] is not None:
        a, b = points[-2]["value"], points[-1]["value"]
        change = {"from_period": points[-2]["period"], "to_period": points[-1]["period"], "from_value": a, "to_value": b,
                  "difference": b - a, "percent": round(100 * (b - a) / abs(a), 2) if a else None}
    return base | {"grain": grain, "points": points, "change": change, "notes": notes}


def compare(d: Data, agg: str, metric: str | None, column: str, a: str, b: str) -> dict:
    d.check(agg, metric)
    d.need(column, "category", "boolean", "text", "identifier")
    sides = []
    for name in (a, b):
        part = d.frame[d.frame[column] == name]
        if part.empty:
            raise AppError(f"No rows have {column} = {name}. Values must match exactly.", 422, "no_rows")
        sides.append({"group": name, "value": _value(part[metric] if agg != "count" else None, agg, len(part)), "rows": len(part)})
    x, y = sides[0]["value"], sides[1]["value"]
    both = x is not None and y is not None
    return {"measure": label(agg, metric), "column": column, "sides": sides, "difference": x - y if both else None,
            "percent_difference": round(100 * (x - y) / abs(y), 2) if both and y else None,
            "explanation": f"difference = {a} minus {b}; percent is relative to {b}", **d.scope()}


def distribution(d: Data, metric: str, bins: int = 10) -> dict:
    d.need(metric, "number")
    values = d.frame[metric].dropna()
    if values.empty:
        return {"measure": metric, "bins": [], "stats": None, "rows_without_value": len(d.frame), **d.scope()}
    counts, edges = np.histogram(values, bins=max(3, min(bins, 30)))
    return {"measure": metric, "bins": [{"from": float(edges[i]), "to": float(edges[i + 1]), "count": int(c)} for i, c in enumerate(counts)],
            "stats": {"count": len(values), "mean": values.mean(), "median": values.median(), "std": values.std() if len(values) > 1 else None, "min": values.min(),
                      "p25": values.quantile(0.25), "p75": values.quantile(0.75), "max": values.max()},
            "rows_without_value": int(d.frame[metric].isna().sum()), **d.scope()}


def correlation(d: Data, a: str, b: str) -> dict:
    d.need(a, "number"), d.need(b, "number")
    pair = d.frame[[a, b]].dropna() if a != b else pd.DataFrame()
    varied = len(pair) >= 3 and pair[a].nunique() > 1 and pair[b].nunique() > 1
    return {"columns": [a, b], "pearson_r": round(float(np.corrcoef(pair[a], pair[b])[0, 1]), 4) if varied else None, "rows_used": len(pair),
            "note": "Correlation does not show cause." if varied else "Not enough varied data to calculate a correlation.", **d.scope()}


def kpis(d: Data) -> list[dict]:
    items = [{"label": "Rows", "value": len(d.frame), "column": None, "agg": "count"}]
    for name in pick_columns(d.profile)["numbers"][:4]:
        agg = "sum" if d.columns[name]["additive"] else "mean"
        symbols = d.columns[name].get("currencies") or []
        items.append({"label": label(agg, name), "value": _value(d.frame[name], agg, len(d.frame)), "column": name, "agg": agg,
                      "unit": symbols[0] if len(symbols) == 1 else None, "rows_without_value": int(d.frame[name].isna().sum())})
    return items


def overview(d: Data, metric=None, date_column=None, group_by=None, split_by=None, agg=None, grain=None) -> dict:
    picks = pick_columns(d.profile)
    metric = metric or picks["metric"]
    agg = agg or (("sum" if d.columns[metric]["additive"] else "mean") if metric else "count")
    if agg == "count":
        metric = None
    date_column, group_by = date_column or picks["date"], group_by or picks["group"]
    return {"choices": {"metric": metric, "agg": agg, "date_column": date_column, "group_by": group_by, "split_by": split_by, "grain": grain},
            "kpis": kpis(d), "trend": trend(d, agg, metric, date_column, grain) if date_column else None,
            "breakdown": breakdown(d, agg, metric, group_by, split_by) if group_by else None,
            "distribution": distribution(d, metric) if metric and d.types[metric] == "number" else None, **d.scope()}
