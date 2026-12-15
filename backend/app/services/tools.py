"""The only things Claude can do: fixed, read-only calculations on one dataset version.

Inputs are validated with Pydantic. There is no tool that runs code, SQL or shell commands, or that
changes data.
"""
from typing import Literal

from pydantic import Field, ValidationError

from ..db import jsonable
from ..engine import analytics
from ..errors import AppError
from ..schemas import Agg, FilterSpec, Grain, Strict
from . import cleaning
from .grounding import known_numbers


class DescribeDataset(Strict):
    pass


class QualityReport(Strict):
    pass


class PreviewRows(Strict):
    filters: FilterSpec | None = None
    columns: list[str] | None = Field(default=None, max_length=20)
    limit: int = Field(default=10, ge=1, le=20)


class Calculate(Strict):
    agg: Agg
    metric: str | None = Field(default=None, description="Column to calculate. Leave out when agg is count.")
    filters: FilterSpec | None = None


class Breakdown(Calculate):
    group_by: str
    sort: Literal["desc", "asc"] = "desc"
    limit: int = Field(default=15, ge=1, le=50)


class Trend(Calculate):
    date_column: str
    grain: Grain | None = None


class Compare(Calculate):
    column: str
    a: str
    b: str


class Distribution(Strict):
    metric: str
    filters: FilterSpec | None = None


class Correlation(Strict):
    column_a: str
    column_b: str
    filters: FilterSpec | None = None


class Arithmetic(Strict):
    operation: Literal["add", "subtract", "divide", "percent_of", "percent_change"]
    x: float = Field(description="For percent_change, the old value. For percent_of, the part.")
    y: float = Field(description="For percent_change, the new value. For percent_of, the whole.")


TOOLS = {
    "describe_dataset": (DescribeDataset, "Column names, types, ranges and common values. Call this first if you have not seen the columns."),
    "quality_report": (QualityReport, "Data quality score and the problems found."),
    "preview_rows": (PreviewRows, "Show up to 20 matching rows. For looking at examples only, never for counting or totals."),
    "calculate": (Calculate, "One figure: total, average, median, lowest, highest, row count or distinct count, with optional filters."),
    "breakdown": (Breakdown, "Calculate a figure for each value of a category column, with each group's share and the overall figure."),
    "trend": (Trend, "Calculate a figure over time, with the change between the last two periods."),
    "compare": (Compare, "Compare two values of a column, with the difference and percent difference."),
    "distribution": (Distribution, "Spread of a number column: histogram, quartiles, standard deviation."),
    "correlation": (Correlation, "Pearson correlation between two number columns."),
    "arithmetic": (Arithmetic, "Work out a new figure from two figures that earlier tools returned. Other inputs are refused."),
}


def definitions() -> list[dict]:
    return [{"name": name, "description": text, "input_schema": model.model_json_schema()} for name, (model, text) in TOOLS.items()]


class Toolbox:
    def __init__(self, version: dict, text_frame, typed_frame):
        self.version, self.text, self.typed = version, text_frame, typed_frame
        self.known: set[float] = set()
        self.calls: list[dict] = []
        self.estimates = cleaning.estimates(version)

    def _data(self, filters: FilterSpec | None) -> analytics.Data:
        return analytics.Data(self.typed, self.version["profile"], filters.model_dump() if filters else None)

    def run(self, name: str, raw: dict) -> tuple[dict, bool]:
        """(result, is_error)"""
        try:
            if name not in TOOLS:
                raise AppError(f"There is no tool called {name}.")
            args = TOOLS[name][0].model_validate(raw)
            result = jsonable(self._dispatch(name, args))
        except ValidationError as exc:
            result = {"error": "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5])}
        except AppError as exc:
            result = {"error": exc.message}
        failed = "error" in result
        if not failed:
            self.known |= known_numbers(result)
        self.calls.append({"tool": name, "input": jsonable(raw), "result": result, "ok": not failed})
        return result, failed

    def _dispatch(self, name: str, a) -> dict:
        if name == "describe_dataset":
            columns = [{k: (v[:15] if k == "top_values" else v) for k, v in c.items()} for c in self.version["profile"]["columns"]]
            return {"name": self.version["dataset_name"], "version": self.version["version_no"], "kind": self.version["kind"], "row_count": self.version["row_count"], "columns": columns,
                    "cells_filled_with_estimates": self.estimates}
        if name == "quality_report":
            q = self.version["quality"]
            return {"score": q["score"], "dimensions": q["dimensions"], "totals": q["totals"], "issues": [{k: i[k] for k in ("category", "severity", "column", "count", "title", "detail")} for i in q["issues"][:40]]}
        if name == "preview_rows":
            d = self._data(a.filters)
            for c in a.columns or []:
                d.need(c)
            part = self.text.loc[d.frame.index[: a.limit], a.columns or list(self.text.columns)[:20]]
            return {"rows": [{"row": int(i), **{k: (v[:200] if isinstance(v, str) else v) for k, v in r.items()}} for i, r in zip(part.index, part.to_dict("records"))], **d.scope()}
        if name == "calculate":
            return analytics.single(self._data(a.filters), a.agg, a.metric)
        if name == "breakdown":
            return analytics.breakdown(self._data(a.filters), a.agg, a.metric, a.group_by, sort=a.sort, limit=a.limit)
        if name == "trend":
            return analytics.trend(self._data(a.filters), a.agg, a.metric, a.date_column, a.grain)
        if name == "compare":
            return analytics.compare(self._data(a.filters), a.agg, a.metric, a.column, a.a, a.b)
        if name == "distribution":
            return analytics.distribution(self._data(a.filters), a.metric)
        if name == "correlation":
            return analytics.correlation(self._data(a.filters), a.column_a, a.column_b)
        for value in (a.x, a.y):
            if not any(abs(abs(value) - k) <= max(1e-9, abs(k) * 1e-6) for k in self.known):
                raise AppError(f"{value} did not come from an earlier tool result. Calculate it with a tool first and pass it unrounded.")
        if a.operation in ("divide", "percent_of") and a.y == 0 or a.operation == "percent_change" and a.x == 0:
            raise AppError("This would divide by zero.")
        value = {"add": lambda: a.x + a.y, "subtract": lambda: a.x - a.y, "divide": lambda: a.x / a.y, "percent_of": lambda: 100 * a.x / a.y,
                 "percent_change": lambda: 100 * (a.y - a.x) / abs(a.x)}[a.operation]()
        return {"operation": a.operation, "x": a.x, "y": a.y, "value": value}
