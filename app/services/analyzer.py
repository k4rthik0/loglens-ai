from app.core.config import Settings
from app.models.schemas import AnalyzeRequest, AnalyzeResponse, Severity
from app.services.clustering import cluster_events
from app.services.llm import maybe_enhance
from app.services.parser import parse_result
from app.services.rules import infer_root_causes

_ERROR_LEVELS = {"ERROR", "FATAL", "CRITICAL"}


def _severity(errors: int, fatals: int, warns: int, total: int) -> Severity:
    """Critical needs volume, not just a high rate on a tiny sample:
    one error line is high, never critical."""
    rate = errors / total if total else 0.0
    if fatals >= 3 or (errors >= 5 and rate >= 0.25):
        return Severity.critical
    if errors:
        return Severity.high
    if warns:
        return Severity.medium
    return Severity.low


async def analyze(req: AnalyzeRequest, settings: Settings) -> AnalyzeResponse:
    parsed = parse_result(req.logs, settings.max_lines)
    events = parsed.events
    clusters = cluster_events(events)
    errors = sum(1 for e in events if e.level in _ERROR_LEVELS)
    fatals = sum(1 for e in events if e.level in {"FATAL", "CRITICAL"})
    warns = sum(1 for e in events if e.level == "WARN")
    error_rate = round(errors / len(events), 4) if events else 0.0
    causes = infer_root_causes(events)
    severity = _severity(errors, fatals, warns, len(events))
    top = causes[0].title if causes else "No dominant failure pattern"
    summary = (
        f"{req.service}: {len(events)} events, {errors} errors "
        f"({error_rate:.1%}), {len(clusters)} distinct patterns. "
        f"Leading hypothesis: {top}."
    )
    if parsed.truncated:
        summary += (
            f" Input truncated: analyzed {parsed.analyzed_lines} of "
            f"{parsed.total_lines} lines ({parsed.dropped_lines} dropped)."
        )
    if req.context:
        summary += f" Context noted: {req.context}"
    summary, enhanced = await maybe_enhance(summary, settings)
    timeline = [e for e in events if e.level in {"WARN", *_ERROR_LEVELS}][:50]
    return AnalyzeResponse(
        service=req.service,
        total_lines=parsed.total_lines,
        analyzed_lines=parsed.analyzed_lines,
        dropped_lines=parsed.dropped_lines,
        truncated=parsed.truncated,
        parsed_events=len(events),
        error_rate=error_rate,
        severity=severity,
        summary=summary,
        clusters=clusters[:20],
        root_causes=causes,
        timeline=timeline,
        llm_enhanced=enhanced,
    )
