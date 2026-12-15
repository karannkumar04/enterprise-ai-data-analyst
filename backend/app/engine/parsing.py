"""Turn text cells into numbers, dates and booleans, and say exactly which cells could not be read.

Every dataset is held as a frame of text cells (None = empty). Nothing is guessed silently: each
parser returns the parsed values plus the original format of each cell.
"""
import re

import numpy as np
import pandas as pd

from ..config import settings

PLACEHOLDERS = {"n/a", "#n/a", "na", "nan", "null", "none", "nil", "-", "--", "?", "missing", "undefined"}
PLACE_NAME = re.compile(r"region|country|continent|state|territory", re.I)  # "NA" is often North America here
TRUE, FALSE = {"true", "yes", "y"}, {"false", "no", "n"}
CURRENCY = "$€£₹¥"
_NUM = re.compile(
    rf"^(?P<neg>[-+(]?)\s*(?P<cur>[{CURRENCY}]|Rs\.?|INR|USD|EUR|GBP)?\s*(?P<neg2>-?)"
    r"(?P<body>\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?P<exp>[eE][-+]?\d{1,3})?\s*(?P<pct>%?)(?P<close>\)?)$"
)
_TIME = r"(?:[ T](?P<H>\d{1,2}):(?P<M>\d{2})(?::(?P<S>\d{2})(?:\.\d+)?)?(?:Z|\+00:00)?)?"
_ISO = re.compile(r"^(?P<y>\d{4})(?P<sep>[-/.])(?P<m>\d{1,2})(?P=sep)(?P<d>\d{1,2})" + _TIME + "$")
_NUMERIC_DATE = re.compile(r"^(?P<a>\d{1,2})(?P<sep>[-/.])(?P<b>\d{1,2})(?P=sep)(?P<y>\d{4}|\d{2})" + _TIME + "$")
_NAMED = [("%d-%b-%Y", "DD-Mon-YYYY"), ("%d %b %Y", "DD Mon YYYY"), ("%d %B %Y", "DD Month YYYY"), ("%b %d, %Y", "Mon DD, YYYY"),
          ("%B %d, %Y", "Month DD, YYYY"), ("%d-%b-%y", "DD-Mon-YY"), ("%b %Y", "Mon YYYY"), ("%B %Y", "Month YYYY"), ("%b-%Y", "Mon-YYYY")]


def missing_mask(s: pd.Series) -> pd.Series:
    """True where a cell is empty or only holds a placeholder such as N/A."""
    return empty_mask(s) | placeholder_mask(s)


def empty_mask(s: pd.Series) -> pd.Series:
    return s.isna() | s.map(lambda v: isinstance(v, str) and not v.strip()).astype(bool)


def placeholder_mask(s: pd.Series) -> pd.Series:
    words = PLACEHOLDERS - {"na"} if PLACE_NAME.search(str(s.name)) else PLACEHOLDERS
    return s.map(lambda v: isinstance(v, str) and v.strip().lower() in words).astype(bool)


def _present(s: pd.Series) -> pd.Series:
    return s[~missing_mask(s)].map(lambda v: str(v).strip())


def number_parts(text: str) -> tuple[str, str] | None:
    """('1200.50', '₹ , ') for '₹1,200.50': a plain decimal string and the decoration that was removed."""
    m = _NUM.match(text)
    if not m or (m["neg"] == "(") != (m["close"] == ")"):
        return None
    negative = m["neg"] in ("-", "(") or m["neg2"] == "-"
    body = m["body"].replace(",", "") + (m["exp"] or "")
    style = " ".join(x for x in (m["cur"] or "", "," if "," in m["body"] else "", "%" if m["pct"] else "", "()" if m["neg"] == "(" else "") if x)
    return ("-" if negative else "") + body, style or "plain"


def parse_numbers(s: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(float values, format label). Unreadable cells are NaN with label None."""
    present = _present(s)
    lookup = {u: number_parts(u) for u in present.unique()}
    values, styles = pd.Series(np.nan, index=s.index, dtype="float64"), pd.Series(None, index=s.index, dtype=object)
    if len(present):
        values.loc[present.index] = present.map(lambda u: float(lookup[u][0]) if lookup[u] else np.nan).astype("float64")
        styles.loc[present.index] = [lookup[u][1] if lookup[u] else None for u in present]
    return values.replace([np.inf, -np.inf], np.nan), styles


def parse_dates(s: pd.Series) -> tuple[pd.Series, pd.Series, dict]:
    """(datetimes, format label, info).

    info["order"]: how numeric dates such as 03/04/2025 were read, and
    info["ambiguous"]: how many cells could be read either way without proof from the column.
    """
    present = _present(s)
    uniques = [u for u in present.unique()]
    numeric = {u: m for u in uniques if (m := _NUMERIC_DATE.match(u))}
    day_first = any(int(m["a"]) > 12 for m in numeric.values())
    month_first = any(int(m["b"]) > 12 for m in numeric.values())
    proven = day_first != month_first
    dmy = day_first if proven else settings.date_dayfirst

    def build(m, y, mo, d):
        try:
            year = int(y)
            if len(y) == 2:
                year += 2000 if year < 70 else 1900
            return pd.Timestamp(year, int(mo), int(d), int(m["H"] or 0), int(m["M"] or 0), int(m["S"] or 0))
        except ValueError:
            return pd.NaT

    parsed: dict[str, tuple] = {}
    rest = []
    for u in uniques:
        if m := _ISO.match(u):
            parsed[u] = (build(m, m["y"], m["m"], m["d"]), f"YYYY{m['sep']}MM{m['sep']}DD", False)
        elif m := numeric.get(u):
            a, b = int(m["a"]), int(m["b"])
            use_dmy = True if a > 12 else False if b > 12 else dmy
            day, month = (m["a"], m["b"]) if use_dmy else (m["b"], m["a"])
            sep, yy = m["sep"], "Y" * len(m["y"])
            label = f"DD{sep}MM{sep}{yy}" if use_dmy else f"MM{sep}DD{sep}{yy}"
            parsed[u] = (build(m, m["y"], month, day), label, not proven and a <= 12 and b <= 12 and a != b)
        else:
            rest.append(u)
    for fmt, label in _NAMED:
        if not rest:
            break
        result = pd.to_datetime(pd.Series(rest, dtype=object), format=fmt, errors="coerce")
        for u, value in zip(rest, result):
            if value is not pd.NaT and not pd.isna(value):
                parsed[u] = (value, label, False)
        rest = [u for u in rest if u not in parsed]

    blank = (pd.NaT, None, False)
    values = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    styles = pd.Series(None, index=s.index, dtype=object)
    ambiguous = pd.Series(False, index=s.index)
    if len(present):
        hits = [parsed.get(u, blank) for u in present]
        values.loc[present.index] = pd.to_datetime(pd.Series([h[0] for h in hits], index=present.index), errors="coerce").astype("datetime64[ns]")
        ok = values.loc[present.index].notna()
        styles.loc[present.index] = [h[1] if good else None for h, good in zip(hits, ok)]
        ambiguous.loc[present.index] = [h[2] for h in hits]
    return values, styles, {"order": "DMY" if dmy else "MDY", "ambiguous": int(ambiguous.sum()), "ambiguous_mask": ambiguous}


def parse_booleans(s: pd.Series) -> pd.Series:
    return s.map(lambda v: None if not isinstance(v, str) else "Yes" if v.strip().lower() in TRUE else "No" if v.strip().lower() in FALSE else None).astype(object)


def typed(df: pd.DataFrame, types: dict[str, str]) -> pd.DataFrame:
    """The frame used for calculation. Cells that do not fit their column's type become empty."""
    out = {}
    for col in df.columns:
        kind = types.get(col, "text")
        if kind == "number":
            out[col] = parse_numbers(df[col])[0]
        elif kind == "date":
            out[col] = parse_dates(df[col])[0]
        elif kind == "boolean":
            out[col] = parse_booleans(df[col])
        else:
            values = df[col].map(lambda v: v.strip() if isinstance(v, str) else v).astype(object)
            out[col] = values.mask(missing_mask(df[col]), None)
    return pd.DataFrame(out, index=df.index, columns=df.columns)
