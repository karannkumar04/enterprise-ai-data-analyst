"""Request bodies. Unknown fields are rejected."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


Agg = Literal["sum", "mean", "median", "min", "max", "count", "count_distinct"]
Grain = Literal["day", "week", "month", "quarter", "year"]
FilterOp = Literal["equals", "not_equals", "contains", "not_contains", "starts_with", "in", "not_in", "greater_than", "at_least",
                   "less_than", "at_most", "between", "is_empty", "is_not_empty"]
Scalar = str | int | float


class Condition(Strict):
    column: str = Field(max_length=255)
    op: FilterOp
    value: Scalar | list[Scalar] | None = Field(default=None, description="A list of two for between, a list for in/not_in, otherwise one value. Dates as YYYY-MM-DD.")


class FilterSpec(Strict):
    match: Literal["all", "any"] = "all"
    conditions: list[Condition] = Field(default_factory=list, max_length=20)


class RowsRequest(Strict):
    version_id: str
    filters: FilterSpec | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=200)
    sort_by: str | None = None
    sort_desc: bool = False


class OverviewRequest(Strict):
    version_id: str
    filters: FilterSpec | None = None
    metric: str | None = None
    agg: Agg | None = None
    date_column: str | None = None
    group_by: str | None = None
    split_by: str | None = None
    grain: Grain | None = None
    save: bool = False


class CompareRequest(Strict):
    version_id: str
    filters: FilterSpec | None = None
    metric: str | None = None
    agg: Agg = "sum"
    column: str
    a: str
    b: str


class Operation(Strict):
    type: str = Field(max_length=40)
    column: str | None = None
    params: dict = Field(default_factory=dict)


class PlanRequest(Strict):
    version_id: str
    operations: list[Operation] = Field(min_length=1, max_length=300)


class ApproveRequest(Strict):
    approved: Literal[True]
    approved_review_steps: list[str] = Field(default_factory=list, description="IDs of every review step the person ticked.")


class AskRequest(Strict):
    version_id: str
    question: str = Field(min_length=2, max_length=2000)
    conversation_id: str | None = None


class ReportRequest(Strict):
    version_id: str
    title: str = Field(min_length=1, max_length=150)
    format: Literal["pdf", "xlsx"]
    filters: FilterSpec | None = None
    metric: str | None = None
    agg: Agg | None = None
    date_column: str | None = None
    group_by: str | None = None
    include_data: bool = True
