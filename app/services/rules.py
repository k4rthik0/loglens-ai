"""Deterministic root-cause rules.

Only WARN and above contribute evidence: INFO/DEBUG lines describing a
configuration ("connection timeout configured to 30") are not failures.
Status codes match only in status field context, never as byte counts.
Each hypothesis gets a ranking *score* (not a calibrated probability):
see docs/decisions/0002-score-not-confidence.md.
"""

import math
import re
from dataclasses import dataclass, field
from itertools import pairwise

from app.models.schemas import LogEvent, RootCause

_LEVEL_WEIGHT = {"WARN": 0.45, "ERROR": 0.85, "FATAL": 1.0, "CRITICAL": 1.0}


@dataclass(frozen=True)
class Rule:
    title: str
    likely: str
    actions: list[str]
    # (pattern, specificity 0..1); strongest matching pattern wins.
    patterns: list[tuple[str, float]] = field(default_factory=list)
    status_codes: frozenset[int] = frozenset()


_RULES = [
    Rule(
        "Downstream connection failure",
        "A dependency is unreachable or its connection pool is saturated.",
        ["Check downstream health and connection-pool metrics",
         "Verify DNS / security-group / network policy changes",
         "Add bounded retries with backoff + circuit breaker"],
        [(r"connection (refused|reset)", 0.95),
         (r"pool (exhausted|exhaustion)|too many connections", 0.9),
         (r"connection (timeout|timed out)", 0.75)],
    ),
    Rule(
        "Memory exhaustion",
        "Heap pressure is causing GC thrash or OOM kills.",
        ["Capture a heap dump and check for leaks / unbounded caches",
         "Review recent payload-size or traffic changes",
         "Tune heap limits only after fixing retention"],
        [(r"outofmemoryerror|java heap space|gc overhead limit", 0.98),
         (r"\boom\b|oom[- ]kill", 0.9)],
    ),
    Rule(
        "Database lock contention",
        "Concurrent transactions are contending for the same rows/tables.",
        ["Inspect pg_stat_activity / lock waits for the blocking session",
         "Shorten transactions and order row updates consistently",
         "Add idempotent retry for serialization failures"],
        [(r"deadlock detected|could not serialize", 0.95),
         (r"\bdeadlock\b|lock wait timeout", 0.85)],
    ),
    Rule(
        "Kafka consumer instability",
        "Rebalances or partition leadership changes are stalling consumption.",
        ["Check consumer lag and rebalance frequency",
         "Tune session.timeout / max.poll.interval for processing time",
         "Verify broker health and topic partition count"],
        [(r"kafka.*(rebalance|not leader|unknown topic)", 0.9),
         (r"consumer (group )?lag", 0.75)],
    ),
    Rule(
        "Authentication / authorisation failure",
        "Credentials or tokens are expired, rotated, or mis-scoped.",
        ["Check secret rotation and token expiry",
         "Verify IAM / service-account permissions for the failing call"],
        [(r"unauthorized|forbidden|token (has )?expired|invalid credentials?", 0.85)],
        status_codes=frozenset({401, 403}),
    ),
    Rule(
        "Rate limiting / quota exhaustion",
        "A downstream quota is being exceeded.",
        ["Add client-side rate limiting and jittered backoff",
         "Request a quota increase or cache hot responses"],
        [(r"rate limit|throttl\w*|quota (exceeded|exhausted)", 0.9)],
        status_codes=frozenset({429}),
    ),
    Rule(
        "Latency / timeout cascade",
        "Slow dependencies are exhausting request budgets.",
        ["Trace the slowest downstream span",
         "Set per-dependency timeouts shorter than the request budget",
         "Add bulkheads so one slow dependency cannot starve the pool"],
        [(r"deadline exceeded|timed out|timeout", 0.65)],
    ),
    Rule(
        "Code defect on an unhandled path",
        "An unexpected null/missing value is reaching production code.",
        ["Reproduce with the failing payload shape",
         "Add validation at the boundary and a regression test"],
        [(r"nullpointerexception|attributeerror|typeerror|keyerror|indexerror", 0.9)],
    ),
]

_STATUS_CTX = re.compile(
    r"\b(?:status(?:_code)?|http|response code|returned|responded with)"
    r"\s*[=:]?\s*(401|403|429)\b",
    re.IGNORECASE,
)


def _status_of(event: LogEvent) -> int | None:
    for key in ("status", "status_code", "statusCode", "http_status", "code"):
        value = event.fields.get(key)
        if isinstance(value, int) and value in (401, 403, 429):
            return value
        if isinstance(value, str) and value.isdigit() and int(value) in (401, 403, 429):
            return int(value)
    m = _STATUS_CTX.search(event.message)
    return int(m.group(1)) if m else None


def _specificity(rule: Rule, event: LogEvent) -> float:
    best = 0.0
    text = event.message.lower()
    for pattern, spec in rule.patterns:
        if spec > best and re.search(pattern, text):
            best = spec
    if rule.status_codes and _status_of(event) in rule.status_codes:
        best = max(best, 0.9)
    return best


def _time_clustering(events: list[LogEvent]) -> float:
    """Fraction of evidence events within 60s of another evidence event."""
    stamps = sorted(e.timestamp for e in events if e.timestamp is not None)
    if len(stamps) < 2:
        return 0.0
    close = sum(
        1 for a, b in pairwise(stamps)
        if (b - a).total_seconds() <= 60
    )
    return close / (len(stamps) - 1)


def infer_root_causes(events: list[LogEvent]) -> list[RootCause]:
    evidence_events = [e for e in events if e.level in _LEVEL_WEIGHT]
    causes: list[RootCause] = []
    for rule in _RULES:
        hits = [(e, s) for e in evidence_events if (s := _specificity(rule, e)) > 0]
        if not hits:
            continue
        specificity = max(s for _, s in hits)
        level = max(_LEVEL_WEIGHT[e.level] for e, _ in hits)
        count = min(1.0, math.log1p(len(hits)) / math.log1p(20))
        clustering = _time_clustering([e for e, _ in hits])
        breakdown = {
            "specificity": round(specificity, 3),
            "level": round(level, 3),
            "count": round(count, 3),
            "time_clustering": round(clustering, 3),
        }
        score = round(
            0.45 * specificity + 0.25 * level + 0.20 * count + 0.10 * clustering, 3
        )
        seen: list[str] = []
        for e, _ in hits:
            sample = f"[{e.level}] {e.message.splitlines()[0]}"
            if sample not in seen:
                seen.append(sample)
        causes.append(
            RootCause(
                title=rule.title,
                score=score,
                score_breakdown=breakdown,
                evidence=seen[:3],
                likely_cause=rule.likely,
                recommended_actions=rule.actions,
            )
        )
    return sorted(causes, key=lambda c: -c.score)
