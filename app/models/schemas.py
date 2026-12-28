from enum import Enum

from pydantic import BaseModel, Field


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class AnalyzeRequest(BaseModel):
    service: str = Field(..., examples=["payments-api"])
    logs: str = Field(..., description="Raw log text, one event per line")
    context: str | None = Field(default=None, description="Optional deploy/change context")


class LogEvent(BaseModel):
    line_no: int
    timestamp: str | None
    level: str
    message: str
    template: str


class Cluster(BaseModel):
    template: str
    count: int
    level: str
    first_seen: str | None
    last_seen: str | None
    sample: str
    severity: Severity


class RootCause(BaseModel):
    title: str
    confidence: float = Field(ge=0, le=1)
    evidence: list[str]
    likely_cause: str
    recommended_actions: list[str]


class AnalyzeResponse(BaseModel):
    service: str
    total_lines: int
    parsed_events: int
    error_rate: float
    severity: Severity
    summary: str
    clusters: list[Cluster]
    root_causes: list[RootCause]
    timeline: list[LogEvent]
    llm_enhanced: bool = False
