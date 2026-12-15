"""Automated data quality inspection. Every count is calculated from the data."""
import re

import pandas as pd

from .parsing import empty_mask, missing_mask, parse_dates, parse_numbers, placeholder_mask
from .profiling import currency_symbols, types_of

NON_NEGATIVE = re.compile(r"quantity|qty|units|price|\bage\b|^age|salary|stock|headcount|count|hours|weight|height|distance", re.I)
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
EMAIL_NAME = re.compile(r"e-?mail", re.I)


def invalid_mask(s: pd.Series, kind: str) -> pd.Series:
    """Cells that are filled in but cannot be right for their column."""
    filled = ~missing_mask(s)
    if kind == "number":
        values, _ = parse_numbers(s)
        bad = filled & values.isna()
        if NON_NEGATIVE.search(str(s.name)):
            bad |= values < 0
        if re.search(r"\bage\b|^age", str(s.name), re.I):
            bad |= values > 120
        return bad
    if kind == "date":
        values = parse_dates(s)[0]
        return filled & (values.isna() | (values.dt.year < 1900) | (values.dt.year > 2100))
    if EMAIL_NAME.search(str(s.name)):
        return filled & ~s.map(lambda v: bool(EMAIL.match(str(v).strip()))).astype(bool)
    return pd.Series(False, index=s.index)


def normalised(s: pd.Series) -> pd.Series:
    return s.map(lambda v: re.sub(r"\s+", " ", v).strip().lower() if isinstance(v, str) else v).astype(object)


def case_variants(s: pd.Series) -> dict[str, str]:
    """{variant: most common spelling} where values differ only by capitals or spacing."""
    present = s[~missing_mask(s)]
    counts = present.value_counts()
    groups: dict[str, list[str]] = {}
    for value in counts.index:  # most frequent first
        groups.setdefault(re.sub(r"\s+", " ", value).strip().lower(), []).append(value)
    mapping = {}
    for values in groups.values():
        target = re.sub(r"\s+", " ", values[0]).strip()
        mapping |= {v: target for v in values if v != target}
    return mapping


def comparable(df: pd.DataFrame) -> pd.DataFrame:
    """Copy used to compare rows: placeholders count as empty."""
    return pd.DataFrame({c: df[c].mask(missing_mask(df[c]), None).map(lambda v: "" if v is None or v is pd.NA or v != v else v) for c in df.columns}, index=df.index)


def possible_duplicates(df: pd.DataFrame, types: dict[str, str]) -> list[dict]:
    """Rows that look repeated without being identical. These always need a person's decision."""
    if df.empty:
        return []
    base = comparable(df)
    base = base[~base.duplicated()].apply(normalised)
    ids = [c for c in df.columns if types.get(c) == "identifier"]
    tests = []
    if ids:
        tests.append(("same_id", [ids[0]], f"Same {ids[0]}, different details"))
        others = [c for c in df.columns if c not in ids]
        if len(others) >= 2:
            tests.append(("same_except_id", others, f"Same details, different {ids[0]}"))
    else:
        tests.append(("same_ignoring_case", list(df.columns), "Same row apart from capitals or spacing"))
    found = []
    for kind, columns, label in tests:
        pool = base[(base[columns] != "").all(axis=1)] if kind == "same_id" else base[(base[columns] != "").any(axis=1)]
        extra = pool.duplicated(subset=columns, keep="first")
        if extra.any():
            members = pool[pool.duplicated(subset=columns, keep=False)]
            sample = [list(map(int, g.index)) for _, g in list(members.groupby(columns, sort=False))[:10]]
            found.append({"kind": kind, "columns": columns, "label": label, "count": int(extra.sum()), "groups": sample})
    return found


def style_name(style: str) -> str:
    """'$ ,' becomes 'with $ and commas'. Date formats are already readable."""
    if style == "plain":
        return "plain numbers"
    parts = style.split()
    if style[:1] in "DMY" or not all(x in (",", "%", "()") or len(x) <= 3 for x in parts):
        return style
    return "with " + " and ".join({",": "commas", "()": "brackets"}.get(x, x) for x in parts)


def outlier_count(values: pd.Series) -> int:
    v = values.dropna()
    if len(v) < 20:
        return 0
    q1, q3 = v.quantile(0.25), v.quantile(0.75)
    spread = q3 - q1
    return int(((v < q1 - 3 * spread) | (v > q3 + 3 * spread)).sum()) if spread > 0 else 0


def inspect(df: pd.DataFrame, profile_: dict) -> dict:
    types, issues = types_of(profile_), []
    rows, cells = len(df), df.shape[0] * df.shape[1]

    def add(category, severity, column, count, title, detail, examples=None):
        issues.append({"category": category, "severity": severity, "column": column, "count": int(count), "title": title, "detail": detail,
                       "percent": round(100 * count / rows, 2) if rows else 0, "examples": examples or []})

    def samples(s, mask):
        hit = s[mask].head(5)
        return [{"row": int(i), "value": v} for i, v in hit.items()]

    missing_cells = invalid_cells = inconsistent_cells = 0
    for col in df.columns:
        s, kind = df[col], types[col]
        empties, holders = empty_mask(s), placeholder_mask(s)
        missing = int((empties | holders).sum())
        missing_cells += missing
        if missing:
            share = missing / rows
            extra = f" {int(holders.sum())} of them hold a placeholder such as N/A." if holders.any() else ""
            add("missing", "high" if share > 0.2 else "medium" if share > 0.05 else "low", col, missing,
                "Missing values", f"{missing:,} of {rows:,} rows have no {col}.{extra}", samples(s, holders))
        bad = invalid_mask(s, kind)
        if bad.any():
            invalid_cells += int(bad.sum())
            reason = {"number": "can't be read as a number, or are outside the possible range", "date": "aren't real dates"}.get(kind, "aren't valid email addresses")
            effect = " Dates that can't be read are left out of trends." if kind == "date" else ""
            if kind == "number":
                readable = int((bad & parse_numbers(s)[0].notna()).sum())
                effect = f" {readable:,} of them are impossible numbers, such as negatives, and still count in totals until you clear them." if readable else " They are left out of calculations."
            add("invalid", "high", col, bad.sum(), "Invalid values", f"{int(bad.sum()):,} values {reason}.{effect}", samples(s, bad))
        uneven = pd.Series(False, index=df.index)
        spaces = s.map(lambda v: isinstance(v, str) and bool(v.strip()) and v != v.strip()).astype(bool)
        if spaces.any():
            uneven |= spaces
            add("inconsistent", "low", col, spaces.sum(), "Extra spaces", f"{int(spaces.sum()):,} values start or end with a space.", samples(s, spaces))
        if kind in ("category", "text", "boolean"):
            trimmed = s.map(lambda v: v.strip() if isinstance(v, str) else v).astype(object)
            variants = case_variants(trimmed) if kind != "text" or profile_["row_count"] <= 100_000 else {}
            if variants:
                mask = trimmed.isin(variants)
                uneven |= mask
                add("inconsistent", "medium", col, mask.sum(), "Mixed spelling of the same value",
                    f"{int(mask.sum()):,} values differ from a more common spelling only by capitals or spacing.",
                    [{"row": None, "value": f"{a} → {b}"} for a, b in list(variants.items())[:5]])
        if kind in ("number", "date"):
            if kind == "number":
                _, styles = parse_numbers(s)
            else:
                _, styles, meta = parse_dates(s)
                if meta["ambiguous"]:
                    add("inconsistent", "high", col, meta["ambiguous"], "Day and month order unclear",
                        f"{meta['ambiguous']:,} dates could be read two ways. They are read as {'day/month' if meta['order'] == 'DMY' else 'month/day'} until you confirm.",
                        samples(s, meta["ambiguous_mask"]))
            counts = styles.dropna().value_counts()
            if len(counts) > 1:
                mask = styles.notna() & (styles != counts.index[0])
                uneven |= mask
                names = ", ".join(f"{style_name(k)} ({v:,})" for k, v in counts.head(4).items())
                add("inconsistent", "medium", col, mask.sum(), "Mixed date formats" if kind == "date" else "Mixed number formats", f"Formats found: {names}.", samples(s, mask))
            if kind == "number":
                money = currency_symbols(s)
                if len(money) > 1:
                    add("invalid", "high", col, styles.notna().sum(), "More than one currency", f"This column mixes {', '.join(sorted(money))}. Totals add them without conversion.")
                unusual = outlier_count(parse_numbers(s)[0])
                if unusual:
                    add("unusual", "info", col, unusual, "Unusually high or low values", f"{unusual:,} values sit far outside the usual range. They may be correct, so they are never changed automatically.")
        inconsistent_cells += int(uneven.sum())

    exact = int(comparable(df).duplicated().sum())
    if exact:
        add("duplicate", "medium", None, exact, "Identical rows", f"{exact:,} rows repeat an earlier row in every column.")
    possible = possible_duplicates(df, types)
    for p in possible:
        add("duplicate", "medium", None, p["count"], "Possible duplicates", f"{p['label']}. These may be genuine, so each one needs your decision.",
            [{"row": None, "value": "Rows " + ", ".join(map(str, g))} for g in p["groups"][:5]])

    filled = max(cells - missing_cells, 1)
    parts = {"completeness": 1 - missing_cells / cells if cells else 1, "uniqueness": 1 - exact / rows if rows else 1,
             "validity": 1 - invalid_cells / filled, "consistency": 1 - inconsistent_cells / filled}
    score = 100 * sum(parts.values()) / 4
    if score >= 99.95 and any(i["severity"] != "info" for i in issues):
        score = 99.9  # never show a perfect score while problems remain
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    issues.sort(key=lambda i: (order[i["severity"]], -i["count"]))
    return {"score": round(score, 1), "dimensions": {k: round(100 * v, 2) for k, v in parts.items()},
            "totals": {"rows": rows, "missing_cells": missing_cells, "invalid_cells": invalid_cells, "inconsistent_cells": inconsistent_cells,
                       "exact_duplicates": exact, "possible_duplicates": sum(p["count"] for p in possible)},
            "issues": issues, "possible_duplicates": possible}
