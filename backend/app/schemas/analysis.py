"""三个专用分析器的输出契约，以及可回看的分析记录。"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Notes = Annotated[list[Text], Field(max_length=12)]
Level = Literal["low", "medium", "high"]


class AnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    summary: Text
    action_items: Annotated[Notes, Field(min_length=1)]


class IssueAnalysisOutput(AnalysisOutput):
    category: Literal["bug", "feature", "question", "docs", "other"]
    priority: Literal["P0", "P1", "P2", "P3"]
    complexity: Level
    possible_causes: Notes
    suggested_area: Text


class PRReviewOutput(AnalysisOutput):
    risk: Level
    potential_bugs: Notes
    performance: Notes
    code_quality: Notes
    test_suggestions: Notes
    review_draft: Text


class CIDebugOutput(AnalysisOutput):
    failed_step: Text
    evidence: Notes
    possible_causes: Notes
    fix_suggestions: Notes


class AnalysisRecord(BaseModel):
    id: int
    result: IssueAnalysisOutput | PRReviewOutput | CIDebugOutput
    model: str
    total_tokens: int | None
    elapsed_ms: int
    created_at: datetime
    stale: bool
    warnings: list[str]


class History(BaseModel):
    items: list[AnalysisRecord]
    has_more: bool
