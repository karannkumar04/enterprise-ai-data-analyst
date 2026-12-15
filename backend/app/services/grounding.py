"""Check that every figure in an answer comes from a tool result.

This matches values, allowing for rounding and units such as K, million or lakh. It catches invented
figures; it can't prove that a real figure was described correctly, which is why the calculations
are always shown beside the answer.
"""
import json
import re

SCALES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9,
          "lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7, "cr": 1e7, "trillion": 1e12}
_TOKEN = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d])\s*(%|percent\b|[A-Za-z]+\b)?")
_ANY = re.compile(r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def known_numbers(values) -> set[float]:
    """Every number in a tool result, including numbers inside text such as 2025-03."""
    found: set[float] = set()

    def walk(v):
        if isinstance(v, bool) or v is None:
            return
        if isinstance(v, (int, float)):
            found.add(abs(float(v)))
        elif isinstance(v, str):
            found.update(float(x) for x in _ANY.findall(v.replace(",", "")))
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(k), walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)

    walk(json.loads(values) if isinstance(values, str) and values[:1] in "{[" else values)
    return found


def unsupported(answer: str, known: set[float]) -> list[str]:
    text = re.sub(r"(?m)^\s*\d{1,2}[.)]\s", " ", answer)  # list numbering
    missing = []
    for m in _TOKEN.finditer(text):
        raw, unit = m.group(1), (m.group(2) or "").lower()
        value = float(raw.replace(",", ""))
        scale = SCALES.get(unit, 1)
        percent = unit in ("%", "percent")
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        if scale == 1 and not percent and decimals == 0 and value <= 10 and not re.search(r"[$€£₹¥]\s*$", text[: m.start()]):
            continue  # "the top 3 departments"
        target, tolerance = value * scale, 0.5 * 10**-decimals * scale * 1.0001
        if any(abs(k - target) <= tolerance or (percent and abs(k * 100 - target) <= tolerance) for k in known):
            continue
        missing.append(m.group(0).strip())
    return list(dict.fromkeys(missing))
