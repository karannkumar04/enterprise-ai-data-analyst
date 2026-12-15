"""Row filters. Conditions are data, checked against the dataset's columns; no expressions are evaluated."""
import pandas as pd

from ..errors import AppError
from .parsing import number_parts, parse_dates

TEXT_OPS = {"equals", "not_equals", "contains", "not_contains", "starts_with", "in", "not_in"}
RANGE_OPS = {"equals", "not_equals", "greater_than", "at_least", "less_than", "at_most", "between"}
EMPTY_OPS = {"is_empty", "is_not_empty"}


def _number(value, column):
    parts = number_parts(str(value).strip())
    if not parts:
        raise AppError(f"{column} needs a number to filter by. “{value}” isn't one.", 422, "bad_filter")
    return float(parts[0])


def _date(value, column):
    parsed, _, meta = parse_dates(pd.Series([str(value)], dtype=object))
    if parsed.isna().any() or meta["ambiguous"]:
        raise AppError(f"Write the {column} date as YYYY-MM-DD.", 422, "bad_filter")
    return parsed.iloc[0]


def condition_mask(frame: pd.DataFrame, types: dict, cond: dict) -> pd.Series:
    column, op, value = cond.get("column"), cond.get("op"), cond.get("value")
    if column not in frame.columns:
        raise AppError(f"There is no column called {column}.", 422, "bad_filter")
    s, kind = frame[column], types[column]
    if op in EMPTY_OPS:
        return s.isna() if op == "is_empty" else s.notna()
    if op not in (RANGE_OPS if kind in ("number", "date") else TEXT_OPS):
        raise AppError(f"{column} can't be filtered with “{op}”.", 422, "bad_filter")
    if kind in ("number", "date"):
        convert = _number if kind == "number" else _date
        # A date filter covers the whole day, even when the column also stores a time.
        left = s.dt.normalize() if kind == "date" else s
        if op == "between":
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                raise AppError(f"Give a start and an end for {column}.", 422, "bad_filter")
            low, high = (convert(v, column) for v in value)
            if low > high:
                raise AppError(f"The start for {column} is after the end.", 422, "bad_filter")
            return left.between(low, high)
        if isinstance(value, (list, tuple)) or value in (None, ""):
            raise AppError(f"Enter a value to filter {column} by.", 422, "bad_filter")
        v = convert(value, column)
        result = {"equals": left == v, "not_equals": left != v, "greater_than": left > v, "at_least": left >= v, "less_than": left < v, "at_most": left <= v}[op]
        return result & s.notna()
    if op in ("in", "not_in"):
        if not isinstance(value, (list, tuple)) or not value or len(value) > 200:
            raise AppError(f"Choose at least one value for {column}.", 422, "bad_filter")
        hit = s.isin([str(v) for v in value])
        return hit if op == "in" else ~hit
    if isinstance(value, (list, tuple)) or value in (None, ""):
        raise AppError(f"Enter a value to filter {column} by.", 422, "bad_filter")
    text = str(value)
    low = s.map(lambda v: v.lower() if isinstance(v, str) else "").astype(object)
    if op == "equals":
        return (s == text).astype(bool)
    if op == "not_equals":
        return (s != text).astype(bool)
    if op == "starts_with":
        return low.map(lambda v: v.startswith(text.lower())).astype(bool)
    hit = low.map(lambda v: text.lower() in v).astype(bool)
    return hit if op == "contains" else ~hit


def filter_mask(frame: pd.DataFrame, types: dict, spec: dict | None) -> pd.Series:
    conditions = (spec or {}).get("conditions") or []
    if not conditions:
        return pd.Series(True, index=frame.index)
    masks = [condition_mask(frame, types, c).fillna(False).astype(bool) for c in conditions]
    result = masks[0]
    for m in masks[1:]:
        result = result | m if (spec or {}).get("match") == "any" else result & m
    return result


def describe(spec: dict | None) -> str:
    conditions = (spec or {}).get("conditions") or []
    if not conditions:
        return "All rows"
    words = {"in": "is one of", "not_in": "is not one of", "at_least": "at least", "at_most": "at most"}

    def one(c):
        v = c.get("value")
        shown = "" if c["op"] in EMPTY_OPS else f" {' to '.join(map(str, v))}" if c["op"] == "between" else f" {', '.join(map(str, v))}" if isinstance(v, (list, tuple)) else f" {v}"
        return f"{c['column']} {words.get(c['op'], c['op'].replace('_', ' '))}{shown}"

    return (" or " if spec.get("match") == "any" else " and ").join(one(c) for c in conditions)
