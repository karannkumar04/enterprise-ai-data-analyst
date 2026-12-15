"""Cleaning operations. Each one returns a new frame; nothing here writes to disk.

Risk is always decided here, never by the browser:
  safe   - changes how a value is written, not what it means
  review - removes rows, removes or invents values, or rests on a guess. Needs explicit approval.
"""
import pandas as pd

from ..errors import AppError
from .parsing import empty_mask, missing_mask, number_parts, parse_dates, parse_numbers, placeholder_mask
from .profiling import currency_symbols
from .quality import case_variants, comparable, invalid_mask, normalised, possible_duplicates

# Operations always run in this order, whatever order they were sent in.
ORDER = ["blank_placeholders", "trim_spaces", "unify_spelling", "standardize_numbers", "standardize_dates", "blank_invalid",
         "remove_exact_duplicates", "remove_possible_duplicates", "drop_missing_rows", "fill_missing"]
TABLE_WIDE = {"remove_exact_duplicates", "remove_possible_duplicates"}
FILL = {"median", "mean", "most_common", "fixed"}


def op_id(op: dict) -> str:
    extra = ":" + "|".join(op["params"].get("columns", [])) if op["type"] == "remove_possible_duplicates" else ""
    return f"{op['type']}:{op.get('column') or '*'}{extra}"


def _trim(s):
    return s.map(lambda v: v.strip() if isinstance(v, str) else v).astype(object)


def _mixed_meaning(s: pd.Series) -> str | None:
    _, styles = parse_numbers(s)
    styles = styles.dropna()
    if len(currency_symbols(s)) > 1:
        return "it mixes currencies, and removing the symbols loses which is which"
    has_pct = styles.map(lambda x: "%" in x)
    if has_pct.any() and not has_pct.all():
        return "only some values have a % sign, so their scale may differ"
    return None


def risk_of(op: dict, df: pd.DataFrame, types: dict) -> tuple[str, str]:
    """(risk, reason)"""
    kind, col = op["type"], op.get("column")
    if kind in ("blank_placeholders", "trim_spaces", "unify_spelling"):
        return "safe", ""
    if kind == "standardize_numbers":
        why = _mixed_meaning(df[col])
        return ("review", f"Check this column: {why}.") if why else ("safe", "")
    if kind == "standardize_dates":
        meta = parse_dates(df[col])[2]
        if meta["ambiguous"]:
            order = "day/month" if meta["order"] == "DMY" else "month/day"
            return "review", f"{meta['ambiguous']:,} dates could be read two ways. They will be read as {order}."
        return "safe", ""
    if kind == "remove_exact_duplicates":
        if "identifier" in types.values():
            return "safe", ""
        return "review", "The data has no ID column, so identical rows could be genuine repeat records."
    return "review", {
        "blank_invalid": "The original values are removed from the cleaned copy.",
        "remove_possible_duplicates": "These rows are similar, not identical. Some may be genuine records.",
        "drop_missing_rows": "Whole rows are removed, including their other values.",
        "fill_missing": "The filled values are estimates, not real data.",
    }[kind]


def validate(op: dict, df: pd.DataFrame, types: dict) -> dict:
    kind, col, params = op.get("type"), op.get("column"), dict(op.get("params") or {})
    if kind not in ORDER:
        raise AppError(f"Unknown cleaning step: {kind}.", 422, "bad_operation")
    if kind in TABLE_WIDE:
        col = None
    elif col not in df.columns:
        raise AppError(f"There is no column called {col}.", 422, "bad_operation")
    if kind in ("standardize_numbers", "standardize_dates"):
        need = "number" if kind == "standardize_numbers" else "date"
        if types[col] != need:
            raise AppError(f"{col} isn't a {need} column.", 422, "bad_operation")
    if kind == "remove_possible_duplicates":
        columns = params.get("columns") or []
        if not columns or any(c not in df.columns for c in columns) or params.get("keep", "first") not in ("first", "last"):
            raise AppError("The duplicate check isn't valid for this dataset.", 422, "bad_operation")
        params = {"columns": list(columns), "keep": params.get("keep", "first"), "keep_rows": sorted({int(r) for r in params.get("keep_rows") or []})}
    elif kind == "fill_missing":
        method = params.get("method")
        if method not in FILL or (method in ("median", "mean") and types[col] != "number"):
            raise AppError(f"That fill method can't be used for {col}.", 422, "bad_operation")
        value = str(params.get("value") or "").strip()
        if method == "fixed":
            if not value or len(value) > 200:
                raise AppError(f"Enter a value to fill {col} with.", 422, "bad_operation")
            if types[col] == "number":
                if not number_parts(value):
                    raise AppError(f"{col} needs a number as its fill value.", 422, "bad_operation")
                value = number_parts(value)[0]
            if types[col] == "date":
                parsed, _, meta = parse_dates(pd.Series([value], dtype=object))
                if parsed.isna().any() or meta["ambiguous"]:
                    raise AppError(f"Write the fill date for {col} as YYYY-MM-DD.", 422, "bad_operation")
        params = {"method": method} | ({"value": value} if method == "fixed" else {})
    else:
        params = {}
    return {"type": kind, "column": col, "params": params}


def _fill_value(s: pd.Series, params: dict):
    if params["method"] == "fixed":
        return params["value"]
    if params["method"] == "most_common":
        present = s[~missing_mask(s)]
        return present.value_counts().index[0] if len(present) else None
    values = parse_numbers(s)[0].dropna()
    if values.empty:
        return None
    return format(round(float(getattr(values, params["method"])()), 4), ".15g")


def apply_one(df: pd.DataFrame, op: dict, types: dict) -> tuple[pd.DataFrame, str]:
    """Run one validated operation. Returns the new frame and a plain description."""
    kind, col, params = op["type"], op["column"], op["params"]
    out = df.copy()
    if kind == "blank_placeholders":
        out[col] = df[col].mask(placeholder_mask(df[col]) | empty_mask(df[col]), None)
        return out, f"Replaced placeholders such as N/A in {col} with empty cells"
    if kind == "trim_spaces":
        out[col] = _trim(df[col])
        return out, f"Removed extra spaces around values in {col}"
    if kind == "unify_spelling":
        variants = case_variants(df[col])
        out[col] = df[col].map(lambda v: variants.get(v, v)).astype(object)
        return out, f"Gave matching values in {col} one spelling"
    if kind == "standardize_numbers":
        def plain(v):
            parts = number_parts(v.strip()) if isinstance(v, str) else None
            return parts[0] if parts else v
        missing = missing_mask(df[col])
        out[col] = df[col].where(missing, df[col].map(plain)).astype(object)
        return out, f"Wrote numbers in {col} in one plain format"
    if kind == "standardize_dates":
        values = parse_dates(df[col])[0]
        ok = values.notna()
        timed = bool(((values[ok].dt.hour + values[ok].dt.minute + values[ok].dt.second) > 0).any())
        text = values[ok].dt.strftime("%Y-%m-%d %H:%M:%S" if timed else "%Y-%m-%d").astype(object)
        column = df[col].astype(object).copy()
        column.loc[text.index] = text
        out[col] = column
        return out, f"Wrote dates in {col} as YYYY-MM-DD"
    if kind == "blank_invalid":
        out[col] = df[col].mask(invalid_mask(df[col], types[col]), None)
        return out, f"Removed invalid values from {col}"
    if kind == "remove_exact_duplicates":
        return out[~comparable(df).duplicated()], "Removed rows identical to an earlier row"
    if kind == "remove_possible_duplicates":
        base = comparable(df)
        base = base[~base.duplicated()].apply(normalised)  # identical rows belong to their own step
        columns = params["columns"]
        relevant = (base[columns] != "").any(axis=1)
        drop = base.index[base.duplicated(subset=columns, keep=params["keep"]) & relevant & ~base.index.isin(params["keep_rows"])]
        return out[~out.index.isin(drop)], f"Removed possible duplicates, matched on {', '.join(columns[:4])}{' and more' if len(columns) > 4 else ''}, keeping the {params['keep']} row"
    if kind == "drop_missing_rows":
        return out[~missing_mask(df[col])], f"Removed rows with no {col}"
    value = _fill_value(df[col], params)
    if value is not None:
        out[col] = df[col].mask(missing_mask(df[col]), value)
    how = {"median": "the median", "mean": "the average", "most_common": "the most common value", "fixed": "a fixed value"}[params["method"]]
    return out, f"Filled empty cells in {col} with {how} ({value})" if value is not None else f"Nothing to fill {col} with"


def _changed(a: pd.Series, b: pd.Series) -> pd.Series:
    both_empty = a.isna() & b.isna()
    return ~(both_empty | (a.astype(object).fillna("\0") == b.astype(object).fillna("\0")))


def run(df: pd.DataFrame, operations: list[dict], types: dict) -> tuple[pd.DataFrame, list[dict], list[dict], list[dict]]:
    """Apply operations to a copy. Returns (frame, steps, sample changes, removed rows)."""
    ops = [validate(o, df, types) for o in operations]
    if len({op_id(o) for o in ops}) != len(ops):
        raise AppError("The same cleaning step was sent twice.", 422, "bad_operation")
    ops.sort(key=lambda o: ORDER.index(o["type"]))
    current, steps, changes, removed = df, [], [], []
    for op in ops:
        # Risk is judged on the source data, so an earlier step can't hide a problem.
        risk, reason = risk_of(op, df, types)
        after, description = apply_one(current, op, types)
        gone = current.index.difference(after.index)
        if op["type"] in TABLE_WIDE | {"drop_missing_rows"}:
            affected = len(gone)
            for i in gone[:50]:
                removed.append({"row": int(i), "step": op_id(op), "values": current.loc[i].to_dict()})
        else:
            mask = _changed(current[op["column"]], after[op["column"]])
            affected = int(mask.sum())
            for i in current.index[mask][:15]:
                changes.append({"row": int(i), "column": op["column"], "before": current.at[i, op["column"]], "after": after.at[i, op["column"]], "step": op_id(op)})
        steps.append({"id": op_id(op), **op, "risk": risk, "reason": reason, "description": description, "affected": affected})
        current = after
    if current.empty:
        raise AppError("These steps would remove every row. Turn one of the row-removal steps off.", 422, "all_rows_removed")
    return current, steps, changes, removed


def suggest(df: pd.DataFrame, types: dict) -> list[dict]:
    """Steps that would change something in this dataset, with how many cells or rows each affects."""
    candidates = []
    for col in df.columns:
        kind = types[col]
        simple = ["blank_placeholders", "trim_spaces"]
        if kind in ("category", "boolean") or (kind == "text" and len(df) <= 100_000):
            simple.append("unify_spelling")
        if kind == "number":
            simple.append("standardize_numbers")
        if kind == "date":
            simple.append("standardize_dates")
        simple.append("blank_invalid")
        candidates += [{"type": t, "column": col, "params": {}} for t in simple]
        share = missing_mask(df[col]).mean()
        if 0 < share < 1:
            if kind != "identifier":
                method = "median" if kind == "number" else "fixed" if kind in ("category", "text") else "most_common"
                candidates.append({"type": "fill_missing", "column": col, "params": {"method": method} | ({"value": "Unknown"} if method == "fixed" else {})})
            candidates.append({"type": "drop_missing_rows", "column": col, "params": {}})
    candidates.append({"type": "remove_exact_duplicates", "column": None, "params": {}})
    groups = {}
    for p in possible_duplicates(df, types):
        op = {"type": "remove_possible_duplicates", "column": None, "params": {"columns": p["columns"], "keep": "first", "keep_rows": []}}
        candidates.append(op)
        groups[op_id(op)] = p
    out = []
    for op in candidates:
        op = validate(op, df, types)
        after, description = apply_one(df, op, types)
        affected = int(_changed(df[op["column"]], after[op["column"]]).sum()) if op["column"] and len(after) == len(df) else len(df) - len(after)
        if not affected:
            continue
        risk, reason = risk_of(op, df, types)
        item = {"id": op_id(op), **op, "risk": risk, "reason": reason, "description": description, "affected": affected,
                "unit": "rows" if op["type"] in TABLE_WIDE | {"drop_missing_rows"} else "cells"}
        if item["id"] in groups:
            p = groups[item["id"]]
            item["label"] = p["label"]
            item["groups"] = [[{"row": r, "values": df.loc[r].to_dict()} for r in g] for g in p["groups"]]
        out.append(item)
    out.sort(key=lambda o: (o["risk"] != "safe", ORDER.index(o["type"])))
    return out
