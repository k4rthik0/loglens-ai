"""Deterministic root-cause rules.

Each rule maps evidence patterns in log templates to a hypothesis with
confidence and next actions. This keeps the service useful (and testable)
with zero external dependencies; an LLM can later re-rank/explain these.
"""

import re

from app.models.schemas import Cluster, RootCause

_RULES = [
    (
        r"connection.*(refused|reset|timeout)|pool.*exhaust|too many connections",
        "Downstream connection failure",
        "A dependency is unreachable or its connection pool is saturated.",
        [
            "Check downstream health and connection-pool metrics",
            "Verify DNS / security-group / network policy changes",
            "Add bounded retries with backoff + circuit breaker",
        ],
    ),
    (
        r"outofmemory|oom|heap space|gc overhead",
        "Memory exhaustion",
        "Heap pressure is causing GC thrash or OOM kills.",
        [
            "Capture a heap dump and check for leaks / unbounded caches",
            "Review recent payload-size or traffic changes",
            "Tune heap limits only after fixing retention",
        ],
    ),
    (
        r"deadlock|lock wait timeout|could not serialize",
        "Database lock contention",
        "Concurrent transactions are contending for the same rows/tables.",
        [
            "Inspect pg_stat_activity / lock waits for the blocking session",
            "Shorten transactions and order row updates consistently",
            "Add idempotent retry for serialization failures",
        ],
    ),
    (
        r"kafka.*(rebalance|lag|not leader|unknown topic)|consumer.*lag",
        "Kafka consumer instability",
        "Rebalances or partition leadership changes are stalling consumption.",
        [
            "Check consumer lag and rebalance frequency",
            "Tune session.timeout / max.poll.interval for processing time",
            "Verify broker health and topic partition count",
        ],
    ),
    (
        r"401|403|unauthorized|forbidden|token.*expired|invalid.*credential",
        "Authentication / authorisation failure",
        "Credentials or tokens are expired, rotated, or mis-scoped.",
        [
            "Check secret rotation and token expiry",
            "Verify IAM / service-account permissions for the failing call",
        ],
    ),
    (
        r"429|rate limit|throttl|quota",
        "Rate limiting / quota exhaustion",
        "A downstream quota is being exceeded.",
        [
            "Add client-side rate limiting and jittered backoff",
            "Request a quota increase or cache hot responses",
        ],
    ),
    (
        r"timeout|timed out|deadline exceeded",
        "Latency / timeout cascade",
        "Slow dependencies are exhausting request budgets.",
        [
            "Trace the slowest downstream span",
            "Set per-dependency timeouts shorter than the request budget",
            "Add bulkheads so one slow dependency cannot starve the pool",
        ],
    ),
    (
        r"nullpointer|attributeerror|typeerror|keyerror|indexerror",
        "Code defect on an unhandled path",
        "An unexpected null/missing value is reaching production code.",
        [
            "Reproduce with the failing payload shape",
            "Add validation at the boundary and a regression test",
        ],
    ),
]


def infer_root_causes(clusters: list[Cluster], total: int) -> list[RootCause]:
    causes = []
    for pattern, title, likely, actions in _RULES:
        rx = re.compile(pattern, re.IGNORECASE)
        hits = [c for c in clusters if rx.search(c.template)]
        if not hits:
            continue
        evidence_count = sum(c.count for c in hits)
        share = evidence_count / max(total, 1)
        confidence = round(min(0.95, 0.55 + share), 2)
        causes.append(
            RootCause(
                title=title,
                confidence=confidence,
                evidence=[f"{c.count}x [{c.level}] {c.sample}" for c in hits[:3]],
                likely_cause=likely,
                recommended_actions=actions,
            )
        )
    return sorted(causes, key=lambda c: -c.confidence)
