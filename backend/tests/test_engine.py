import pandas as pd
import pytest

from app.engine import analytics, cleaning, filtering, parsing, profiling, quality
from app.errors import AppError


def frame(**cols):
    return pd.DataFrame(cols, dtype=object)


def data(df, filters=None):
    p = profiling.profile(df)
    return analytics.Data(parsing.typed(df, profiling.types_of(p)), p, filters)


@pytest.mark.parametrize("text,plain", [("1,200.50", "1200.50"), ("$1,200", "1200"), ("₹1,00,000", "100000"), ("(45.5)", "-45.5"), ("-3", "-3"), ("-$5", "-5"), ("12%", "12"), ("1e3", "1e3"), (".5", ".5")])
def test_numbers_read(text, plain):
    assert parsing.number_parts(text)[0] == plain


@pytest.mark.parametrize("text", ["five", "1,20", "12/05/2025", "1.2.3", "(5", "", "$", "5 kg"])
def test_numbers_refused(text):
    assert parsing.number_parts(text) is None


def test_dates_use_evidence_from_the_column():
    values, _, meta = parsing.parse_dates(pd.Series(["03/04/2025", "25/04/2025"], dtype=object))
    assert meta["order"] == "DMY" and meta["ambiguous"] == 0 and values[0] == pd.Timestamp(2025, 4, 3)
    values, _, meta = parsing.parse_dates(pd.Series(["03/04/2025", "04/25/2025"], dtype=object))
    assert meta["order"] == "MDY" and values[0] == pd.Timestamp(2025, 3, 4)
    _, _, meta = parsing.parse_dates(pd.Series(["03/04/2025", "05/06/2025"], dtype=object))
    assert meta["ambiguous"] == 2


def test_impossible_date_is_not_read():
    assert parsing.parse_dates(pd.Series(["2025-02-30"], dtype=object))[0].isna().all()


def test_types():
    df = frame(order_id=[f"A{i}" for i in range(20)], when=["2025-01-01"] * 20, dept=["Sales", "HR"] * 10, amount=["5"] * 19 + ["x"], phone=["0123456789"] * 20, ok=["yes", "no"] * 10)
    assert profiling.types_of(profiling.profile(df)) == {"order_id": "identifier", "when": "date", "dept": "category", "amount": "number", "phone": "category", "ok": "boolean"}


def test_north_america_is_not_missing():
    assert not parsing.missing_mask(pd.Series(["NA", "EU"], name="Region", dtype=object)).any()
    assert parsing.missing_mask(pd.Series(["NA", "EU"], name="Grade", dtype=object)).sum() == 1


def test_quality_finds_each_problem():
    df = frame(dept=["Sales", "sales", "Sales ", None, "HR", "HR"], qty=["1", "2", "-3", "4", "x", "x"], d=["2025-01-01", "02/13/2025", "2025-01-03", "2025-01-04", "2025-01-05", "2025-01-05"])
    p = profiling.profile(df, {"dept": "category", "qty": "number", "d": "date"})
    q = quality.inspect(df, p)
    assert {"missing", "invalid", "inconsistent", "duplicate"} <= {i["category"] for i in q["issues"]}
    assert q["totals"] | {} == {"rows": 6, "missing_cells": 1, "invalid_cells": 3, "inconsistent_cells": 3, "exact_duplicates": 1, "possible_duplicates": 0}


def test_aggregates_match_hand_calculation():
    df = frame(dept=["A", "A", "B", "B", None] * 4, revenue=["10", "20", "5", "n/a", "1"] * 4)
    b = analytics.breakdown(data(df), "sum", "revenue", "dept")
    assert [(r["group"], r["value"]) for r in b["rows"]] == [("A", 120.0), ("B", 20.0), ("(empty)", 4.0)]
    assert b["overall"] == 144 and b["rows_without_value"] == 4
    assert analytics.single(data(df), "mean", "revenue")["value"] == 9.0


def test_empty_selection_is_null_not_zero():
    df = frame(dept=["A", "B"] * 10, revenue=["1", "2"] * 10)
    d = data(df, {"conditions": [{"column": "dept", "op": "equals", "value": "Z"}]})
    assert analytics.single(d, "sum", "revenue")["value"] is None


def test_trend_keeps_gaps_and_flags_partial_period():
    df = frame(d=["2025-01-31", "2025-03-10"], revenue=["100", "50"])
    d = data(df)
    t = analytics.trend(d, "sum", "revenue", "d", "month")
    assert [p["value"] for p in t["points"]] == [100.0, None, 50.0]
    assert t["change"] is None and any("incomplete" in n for n in t["notes"])


def test_split_adds_up_to_the_whole():
    df = frame(dept=["A", "B"] * 30, kind=[f"k{i % 7}" for i in range(60)], revenue=[str(i) for i in range(60)])
    b = analytics.breakdown(data(df), "sum", "revenue", "dept", "kind")
    assert len(b["series"]) == 5 and b["series"][-1] == analytics.OTHER
    assert sum(v or 0 for r in b["split_rows"] for k, v in r.items() if k != "group") == sum(range(60))


def test_filters():
    df = frame(dept=["Sales", "HR", None] * 10, n=["1", "5", "9"] * 10, d=["2025-01-01", "2025-06-01 13:00", "2025-12-31"] * 10)
    p = profiling.profile(df)
    types, typed = profiling.types_of(p), parsing.typed(df, profiling.types_of(p))
    count = lambda match="all", **c: int(filtering.filter_mask(typed, types, {"match": match, "conditions": [c]}).sum())
    assert count(column="d", op="between", value=["2025-06-01", "2025-06-01"]) == 10
    assert count(column="n", op="at_least", value=5) == 20
    assert count(column="dept", op="in", value=["Sales", "HR"]) == 20
    assert count(column="dept", op="is_empty") == 10
    assert count(column="dept", op="contains", value="sal") == 10
    for bad in ({"column": "nope", "op": "equals", "value": 1}, {"column": "n", "op": "contains", "value": "1"}, {"column": "n", "op": "equals", "value": "__import__('os')"}, {"column": "d", "op": "equals", "value": "03/04/2025"}):
        with pytest.raises(AppError):
            count(**bad)


def test_cleaning_leaves_source_alone_and_rates_risk():
    df = frame(dept=["Sales", "Sales", "sales"], amount=["$1,000", "5", None])
    before, types = df.copy(), {"dept": "category", "amount": "number"}
    out, steps, _, _ = cleaning.run(df, [{"type": "fill_missing", "column": "amount", "params": {"method": "median"}}, {"type": "standardize_numbers", "column": "amount"}, {"type": "unify_spelling", "column": "dept"}], types)
    pd.testing.assert_frame_equal(df, before)
    assert list(out["amount"]) == ["1000", "5", "502.5"] and set(out["dept"]) == {"Sales"}
    assert {s["type"]: s["risk"] for s in steps} == {"unify_spelling": "safe", "standardize_numbers": "safe", "fill_missing": "review"}


def test_identical_rows_need_review_without_an_id():
    df = frame(item=["a", "a", "b"], qty=["1", "1", "2"])
    step = next(s for s in cleaning.suggest(df, {"item": "category", "qty": "number"}) if s["type"] == "remove_exact_duplicates")
    assert step["risk"] == "review"


def test_mixed_currency_needs_review():
    df = frame(amount=["$5", "€6", "$7"])
    step = next(s for s in cleaning.suggest(df, {"amount": "number"}) if s["type"] == "standardize_numbers")
    assert step["risk"] == "review"


def test_possible_duplicates_can_be_kept():
    df = frame(order_id=["1", "2", "3"], who=["Ann", "ann ", "Bo"], amt=["5", "5", "6"])
    types = {"order_id": "identifier", "who": "text", "amt": "number"}
    op = {"type": "remove_possible_duplicates", "params": {"columns": ["who", "amt"], "keep": "first"}}
    assert len(cleaning.run(df, [op], types)[0]) == 2
    op["params"]["keep_rows"] = [1]
    assert len(cleaning.run(df, [op], types)[0]) == 3
