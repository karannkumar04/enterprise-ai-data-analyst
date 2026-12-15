"""Work out column types and describe each column."""
import re

import pandas as pd

from .parsing import FALSE, TRUE, _present, missing_mask, number_parts, parse_dates, parse_numbers

ID_NAME = re.compile(r"(^|[\s_\-])(id|uuid|guid|code|sku|no|number|ref|reference|invoice)$|^(id|uuid|sku)([\s_\-]|$)|[a-z]Id$", re.I)
TEXT_NAME = re.compile(r"phone|mobile|pin ?code|zip|postal|fax|account", re.I)
NOT_ADDITIVE = re.compile(r"price|rate|\bage\b|^age|_age|score|percent|pct|%|ratio|rating|year|avg|average|mean|temperature|margin_pct|month|\bday\b|latitude|longitude|^lat$|^lng$|^lon$", re.I)
TOTAL_NAME = re.compile(r"total|amount|revenue|sales|value", re.I)
DEPARTMENT = re.compile(r"department|dept|division|team|business ?unit", re.I)
THRESHOLD = 0.8  # share of filled cells that must fit before a column counts as number or date


def infer_type(s: pd.Series) -> str:
    present = _present(s)
    if present.empty:
        return "text"
    n, unique, name = len(present), present.nunique(), str(s.name)
    lowered = present.str.lower()
    if lowered.isin(TRUE | FALSE).all() and unique <= 6:
        return "boolean"
    if ID_NAME.search(name) and unique / n >= 0.9:
        return "identifier"
    if parse_dates(s)[0].notna().sum() / n >= THRESHOLD:
        return "date"
    leading_zeros = present.str.match(r"^0\d+$").any()
    if not TEXT_NAME.search(name) and not leading_zeros and parse_numbers(s)[0].notna().sum() / n >= THRESHOLD:
        return "number"
    if unique <= 60 and (unique / n <= 0.5 or unique <= 12):
        return "category"
    return "text"


def is_additive(name: str) -> bool:
    """Whether adding this number up makes sense. Prices and rates are averaged instead."""
    return bool(TOTAL_NAME.search(name) and not re.search(r"percent|pct|%|rate|avg|average", name, re.I)) or not NOT_ADDITIVE.search(name)


def currency_symbols(s: pd.Series) -> set[str]:
    _, styles = parse_numbers(s)
    words = {w for style in styles.dropna().unique() for w in style.split()}
    return {w for w in words if w not in {",", "%", "()", "plain"}}


def profile(df: pd.DataFrame, types: dict[str, str] | None = None) -> dict:
    columns = []
    for col in df.columns:
        s = df[col]
        kind = (types or {}).get(col) or infer_type(s)
        present = _present(s)
        info = {"name": col, "type": kind, "missing": int(missing_mask(s).sum()), "unique": int(present.nunique()), "filled": len(present)}
        if kind == "number":
            values = parse_numbers(s)[0].dropna()
            info |= {"additive": is_additive(col), "min": values.min(), "max": values.max(), "mean": values.mean(), "median": values.median(),
                     "sum": values.sum() if len(values) else None, "unreadable": len(present) - len(values), "currencies": sorted(currency_symbols(s))}
        elif kind == "date":
            values, _, meta = parse_dates(s)
            values = values.dropna()
            info |= {"min": values.min() if len(values) else None, "max": values.max() if len(values) else None,
                     "unreadable": len(present) - len(values), "day_month_order": meta["order"], "ambiguous": meta["ambiguous"]}
        else:
            counts = present.value_counts().head(60 if kind in ("category", "boolean") else 5)
            info["top_values"] = [{"value": k, "count": int(v)} for k, v in counts.items()]
            info["role"] = "department" if DEPARTMENT.search(col) else None
        columns.append(info)
    return {"row_count": len(df), "column_count": len(df.columns), "columns": columns}


def types_of(profile_: dict) -> dict[str, str]:
    return {c["name"]: c["type"] for c in profile_["columns"]}


def pick_columns(profile_: dict) -> dict:
    """Sensible defaults: the main measure, the date column and the column to group by."""
    cols = profile_["columns"]
    numbers = [c for c in cols if c["type"] == "number" and c["filled"]]

    def rank(c):
        order = ["revenue", "sales", "amount", "total", "profit", "cost", "spend", "salary", "quantity"]
        hit = next((i for i, w in enumerate(order) if w in c["name"].lower()), len(order))
        return (not c["additive"], hit)

    groups = [c for c in cols if c["type"] in ("category", "boolean") and c["unique"] >= 2]
    groups.sort(key=lambda c: (c.get("role") != "department", c["type"] == "boolean", abs(c["unique"] - 6)))
    dates = [c for c in cols if c["type"] == "date"]
    return {"metric": min(numbers, key=rank)["name"] if numbers else None, "date": dates[0]["name"] if dates else None,
            "group": groups[0]["name"] if groups else None, "numbers": [c["name"] for c in sorted(numbers, key=rank)]}
