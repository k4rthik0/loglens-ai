import asyncio
from datetime import UTC

from app.core.config import Settings
from app.models.schemas import AnalyzeRequest, Severity
from app.services.analyzer import analyze
from app.services.parser import parse_logs, template_of


def run(logs, **kw):
    return asyncio.run(
        analyze(AnalyzeRequest(service="api", logs=logs), Settings(**kw))
    )


def titles(logs):
    return [c.title for c in run(logs).root_causes]


# 1. Boundaries / field context
def test_oom_does_not_match_room_or_zoom():
    assert titles("2026-12-28T10:00:00Z ERROR room zoom meeting failed") == []


def test_real_oom_matches():
    assert "Memory exhaustion" in titles(
        "2026-12-28T10:00:00Z ERROR java.lang.OutOfMemoryError: Java heap space"
    )
    assert "Memory exhaustion" in titles(
        "2026-12-28T10:00:00Z ERROR process killed: OOM killer invoked"
    )


def test_status_codes_need_field_context():
    assert titles("2026-12-28T10:00:00Z ERROR wrote 401 bytes, 403 records, 429 items") == []
    assert "Authentication / authorisation failure" in titles(
        "2026-12-28T10:00:00Z ERROR request failed status=401"
    )
    assert "Authentication / authorisation failure" in titles(
        "2026-12-28T10:00:00Z ERROR upstream returned HTTP 403"
    )
    assert "Rate limiting / quota exhaustion" in titles(
        '{"level":"ERROR","msg":"request failed","status_code":429}'
    )


# 2. Level weighting
def test_info_lines_produce_no_root_causes():
    logs = (
        "2026-12-28T10:00:00Z INFO connection timeout configured to 30\n"
        "2026-12-28T10:00:01Z INFO deadlock detection enabled\n"
        "2026-12-28T10:00:02Z DEBUG unauthorized user cache warmed"
    )
    assert run(logs).root_causes == []


def test_warn_can_produce_cause_but_scores_below_error():
    warn = run("2026-12-28T10:00:00Z WARN connection refused to db")
    err = run("2026-12-28T10:00:00Z ERROR connection refused to db")
    assert warn.root_causes and err.root_causes
    assert warn.root_causes[0].score < err.root_causes[0].score


# 3. Score, not confidence
def test_single_line_score_is_not_maxed_and_breakdown_present():
    r = run("2026-12-28T10:00:00Z ERROR connection refused to db")
    cause = r.root_causes[0]
    assert 0 < cause.score < 0.8
    assert not hasattr(cause, "confidence") or "confidence" not in cause.model_dump()
    assert set(cause.score_breakdown) >= {
        "specificity",
        "level",
        "count",
        "time_clustering",
    }


def test_repeated_clustered_errors_score_higher_than_single():
    single = run("2026-12-28T10:00:00Z ERROR connection refused to db")
    many = run(
        "\n".join(
            f"2026-12-28T10:00:{i:02d}Z ERROR connection refused to db" for i in range(10)
        )
    )
    assert many.root_causes[0].score > single.root_causes[0].score


# 4. Multiline traces
def test_java_stack_trace_is_one_event():
    logs = """2026-12-28T10:00:00Z ERROR request failed
java.lang.NullPointerException: user is null
\tat com.example.Api.handle(Api.java:42)
\tat com.example.Main.main(Main.java:10)
Caused by: java.lang.IllegalStateException: cache empty
\tat com.example.Cache.get(Cache.java:7)
\t... 3 more
2026-12-28T10:00:01Z INFO recovered"""
    events = parse_logs(logs)
    assert len(events) == 2
    assert "Caused by" in events[0].message
    assert events[0].end_line_no == 7


def test_python_traceback_is_one_event():
    logs = """2026-12-28T10:00:00Z ERROR job failed
Traceback (most recent call last):
  File "app.py", line 10, in main
    run()
  File "app.py", line 5, in run
    raise ValueError("bad")
ValueError: bad
2026-12-28T10:00:01Z INFO done"""
    events = parse_logs(logs)
    assert len(events) == 2
    assert "ValueError: bad" in events[0].message


# 5. Timestamps
def test_comma_millis_timestamp_parsed_aware():
    (e,) = parse_logs("2026-12-28 10:00:00,123 ERROR boom")
    assert e.timestamp is not None and e.timestamp.tzinfo is not None
    assert e.timestamp.microsecond == 123000
    assert ",123" not in e.message


def test_time_only_and_offset_timestamps():
    (e,) = parse_logs("10:00:00,123 ERROR boom")
    assert e.timestamp is not None and e.timestamp.tzinfo == UTC
    assert e.message == "boom"
    (e2,) = parse_logs("2026-12-28T10:00:00+05:30 ERROR boom")
    assert e2.timestamp is not None
    assert e2.timestamp.utcoffset().total_seconds() == 5.5 * 3600


# 6. JSON / logfmt
def test_json_log_parsed_by_field():
    (e,) = parse_logs(
        '{"ts":"2026-12-28T10:00:00Z","level":"error","msg":"db down",'
        '"status_code":503,"bytes":401}'
    )
    assert e.level == "ERROR" and e.message == "db down"
    assert e.fields["status_code"] == 503
    assert e.timestamp is not None and e.timestamp.tzinfo is not None


def test_logfmt_parsed_by_field():
    (e,) = parse_logs(
        'time=2026-12-28T10:00:00Z level=warn msg="pool exhausted" waiting=37'
    )
    assert e.level == "WARN" and e.message == "pool exhausted"
    assert e.fields["waiting"] == "37"


# 7. Short IDs, preserve status/ports
def test_short_ids_normalised_status_and_port_preserved():
    a = template_of("order 123 failed status=500 db:5432")
    b = template_of("order 987 failed status=500 db:5432")
    assert a == b
    assert "500" in a and "5432" in a
    assert template_of("user_id=42 login") == template_of("user_id=99 login")


# 8. Truncation
def test_truncation_reported_and_totals_consistent():
    logs = "\n".join(f"2026-12-28T10:00:00Z INFO line {i}" for i in range(10))
    r = run(logs, max_lines=4)
    assert r.total_lines == 10
    assert r.truncated is True
    assert r.dropped_lines == 6
    assert r.parsed_events == 4
    assert "truncated" in r.summary.lower()


def test_no_truncation_flag_when_within_limit():
    r = run("2026-12-28T10:00:00Z INFO ok")
    assert r.truncated is False and r.dropped_lines == 0


# 9. Severity
def test_one_line_error_is_not_critical():
    r = run("2026-12-28T10:00:00Z ERROR connection refused")
    assert r.error_rate == 1.0
    assert r.severity != Severity.critical


def test_many_errors_can_be_critical():
    logs = "\n".join(
        f"2026-12-28T10:00:{i:02d}Z ERROR connection refused" for i in range(10)
    )
    assert run(logs).severity == Severity.critical
