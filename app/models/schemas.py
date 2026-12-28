from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class AnalyzeRequest(BaseModel):
    service: str = Field(..., examples=["payments-api"])
    logs: str = Field(..., description="Raw log text")
    context: str | None = Field(default=None, description="Optional deploy/change context")


class LogEvent(BaseModel):
    line_no: int
    end_line_no: int = 0
    timestamp: datetime | None = None
    level: str
    message: str
    template: str
    fields: dict[str, Any] = Field(default_factory=dict)


class Cluster(BaseModel):
    template: str
    count: int
    level: str
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    sample: str
    severity: Severity


class RootCause(BaseModel):
    title: str
    # Ranking score in [0, 1]; NOT a calibrated probability. See
    # docs/decisions/0002-score-not-confidence.md
    score: float = Field(ge=0, le=1)
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    evidence: list[str]
    likely_cause: str
    recommended_actions: list[str]


class AnalyzeResponse(BaseModel):
    service: str
    total_lines: int
    analyzed_lines: int = 0
    dropped_lines: int = 0
    truncated: bool = False
    parsed_events: int
    error_rate: float
    severity: Severity
    summary: str
    clusters: list[Cluster]
    root_causes: list[RootCause]
    timeline: list[LogEvent]
    llm_enhanced: bool = False
