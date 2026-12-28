import asyncio

from app.core.config import Settings
from app.models.schemas import AnalyzeRequest, Severity
from app.services.analyzer import analyze

SAMPLE = """2026-12-28T10:00:01Z INFO service started
2026-12-28T10:00:02Z ERROR connection refused to db:5432 id=111111
2026-12-28T10:00:03Z ERROR connection refused to db:5432 id=222222
2026-12-28T10:00:04Z WARN retrying request"""


def run(logs):
    return asyncio.run(analyze(AnalyzeRequest(service="payments-api", logs=logs), Settings()))


def test_clusters_repeated_errors():
    r = run(SAMPLE)
    assert r.parsed_events == 4 and r.error_rate == 0.5
    assert max(c.count for c in r.clusters) == 2


def test_root_cause_inferred_with_evidence():
    r = run(SAMPLE)
    assert r.root_causes and "connection" in r.root_causes[0].title.lower()
    assert r.root_causes[0].evidence and r.root_causes[0].recommended_actions


def test_healthy_logs_are_low_severity():
    r = run("2026-12-28T10:00:01Z INFO all good\n2026-12-28T10:00:02Z INFO done")
    assert r.severity == Severity.low and r.error_rate == 0
