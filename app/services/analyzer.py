from app.core.config import Settings
from app.models.schemas import AnalyzeRequest, AnalyzeResponse, Severity
from app.services.clustering import cluster_events
from app.services.llm import maybe_enhance
from app.services.parser import parse_logs
from app.services.rules import infer_root_causes


async def analyze(req: AnalyzeRequest, settings: Settings) -> AnalyzeResponse:
    events = parse_logs(req.logs, settings.max_lines)
    clusters = cluster_events(events)
    errors = sum(1 for e in events if e.level in {"ERROR", "FATAL", "CRITICAL"})
    error_rate = round(errors / len(events), 4) if events else 0.0
    causes = infer_root_causes(clusters, len(events))
    if error_rate >= 0.25 or any(c.severity == Severity.critical for c in clusters):
        severity = Severity.critical
    elif errors:
        severity = Severity.high
    elif any(e.level == "WARN" for e in events):
        severity = Severity.medium
    else:
        severity = Severity.low
    top = causes[0].title if causes else "No dominant failure pattern"
    summary = (
        f"{req.service}: {len(events)} events, {errors} errors "
        f"({error_rate:.1%}), {len(clusters)} distinct patterns. "
        f"Leading hypothesis: {top}."
    )
    if req.context:
        summary += f" Context noted: {req.context}"
    summary, enhanced = await maybe_enhance(summary, settings)
    timeline = [e for e in events if e.level in {"WARN", "ERROR", "FATAL", "CRITICAL"}][:50]
    return AnalyzeResponse(
        service=req.service,
        total_lines=len(req.logs.splitlines()),
        parsed_events=len(events),
        error_rate=error_rate,
        severity=severity,
        summary=summary,
        clusters=clusters[:20],
        root_causes=causes,
        timeline=timeline,
        llm_enhanced=enhanced,
    )
