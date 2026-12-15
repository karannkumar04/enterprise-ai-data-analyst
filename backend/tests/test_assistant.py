"""The assistant loop, run against a scripted stand-in for Claude, so no API key or network is needed."""
from types import SimpleNamespace as NS

import pytest

from app.services import assistant, datasets, tools
from app.services.grounding import known_numbers, unsupported


class FakeClaude:
    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []
        self.messages = NS(create=self.create)

    def create(self, **kw):
        self.sent.append(kw | {"messages": list(kw["messages"])})
        step = self.replies.pop(0)
        step = step(kw["messages"]) if callable(step) else step
        if isinstance(step, str):
            return NS(stop_reason="end_turn", content=[NS(type="text", text=step)])
        return NS(stop_reason="tool_use", content=[NS(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(step)])


@pytest.fixture
def vid(sample):
    return sample["versions"][0]["id"]


def true_total(vid):
    box = tools.Toolbox(datasets.version(vid), *datasets.frames(datasets.version(vid)))
    return box.run("calculate", {"agg": "sum", "metric": "Revenue"})[0]["value"]


def test_answer_uses_tool_figures_and_is_saved(api, vid):
    total = true_total(vid)
    claude = FakeClaude([("calculate", {"agg": "sum", "metric": "Revenue"})], f"Total revenue is ${total:,.2f}, about {total / 1e6:.2f}M.")
    r = assistant.ask(vid, "What is total revenue?", None, claude)
    assert r["evidence"]["check"] == "passed" and r["evidence"]["calls"][0]["result"]["value"] == total
    saved = api.get(f"/api/conversations/{r['conversation_id']}").json()["messages"]
    assert [m["sender"] for m in saved] == ["user", "assistant"]
    follow = FakeClaude([("describe_dataset", {})], "It has nine columns.")
    assistant.ask(vid, "How many columns?", r["conversation_id"], follow)
    assert len(follow.sent[0]["messages"]) == 3


def test_invented_figure_is_corrected_or_withheld(vid):
    total = true_total(vid)
    call = [("calculate", {"agg": "sum", "metric": "Revenue"})]
    fixed = assistant.ask(vid, "Total revenue?", None, FakeClaude(call, "Revenue is $123,456.", f"Revenue is ${total:,.0f}."))
    assert fixed["evidence"]["check"] == "passed"
    blocked = assistant.ask(vid, "Total revenue?", None, FakeClaude(call, "Revenue is $123,456.", "Revenue is $123,456."))
    assert blocked["evidence"]["check"] == "withheld" and "123,456" not in blocked["answer"]


def test_bad_tool_calls_return_errors_not_results(vid):
    v = datasets.version(vid)
    box = tools.Toolbox(v, *datasets.frames(v))
    for name, args in [("run_python", {"code": "1"}), ("calculate", {"agg": "sum", "metric": "nope"}), ("calculate", {"agg": "eval"}), ("calculate", {"agg": "sum", "metric": "Revenue", "code": "x"}),
                       ("arithmetic", {"operation": "add", "x": 99999.5, "y": 1})]:
        result, failed = box.run(name, args)
        assert failed and "error" in result


def test_every_tool_runs(vid):
    v = datasets.version(vid)
    box = tools.Toolbox(v, *datasets.frames(v))
    north = {"conditions": [{"column": "Region", "op": "equals", "value": "North"}]}
    for name, args in {"describe_dataset": {}, "quality_report": {}, "preview_rows": {"filters": north, "limit": 3}, "breakdown": {"agg": "mean", "metric": "Revenue", "group_by": "Department"},
                       "trend": {"agg": "count", "date_column": "Order Date", "filters": north}, "compare": {"agg": "sum", "metric": "Revenue", "column": "Department", "a": "Sales", "b": "Finance"},
                       "distribution": {"metric": "Revenue"}, "correlation": {"column_a": "Quantity", "column_b": "Revenue"}}.items():
        result, failed = box.run(name, args)
        assert not failed, (name, result)
    x, y = (s["value"] for s in next(c for c in box.calls if c["tool"] == "compare")["result"]["sides"])
    assert box.run("arithmetic", {"operation": "percent_of", "x": x, "y": y})[0]["value"] == pytest.approx(100 * x / y)
    assert len(tools.definitions()) == len(tools.TOOLS)


def test_figure_matching():
    known = known_numbers({"a": 1234567.891, "b": 0.256, "p": "2025-03"})
    for ok in ("1,234,568", "$1.23M", "12.3 lakh", "1.2 million", "25.6%", "March 2025", "top 3 teams", "1. First\n2. Second"):
        assert unsupported(ok, known) == [], ok
    for bad in ("1,234,999", "$1.3M", "31%", "$7", "42 orders"):
        assert unsupported(bad, known), bad
