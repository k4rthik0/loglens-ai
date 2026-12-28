from collections import defaultdict

from app.models.schemas import Cluster, LogEvent, Severity

_RANK = {"FATAL": 4, "CRITICAL": 4, "ERROR": 3, "WARN": 2, "INFO": 1, "DEBUG": 0, "TRACE": 0}
_SEV = {
    4: Severity.critical,
    3: Severity.high,
    2: Severity.medium,
    1: Severity.low,
    0: Severity.info,
}


def cluster_events(events: list[LogEvent]) -> list[Cluster]:
    groups: dict[str, list[LogEvent]] = defaultdict(list)
    for e in events:
        groups[e.template].append(e)
    clusters = []
    for template, evs in groups.items():
        worst = max(evs, key=lambda e: _RANK.get(e.level, 1))
        rank = _RANK.get(worst.level, 1)
        # A frequent warning can matter as much as a rare error.
        if rank == 2 and len(evs) >= 20:
            rank = 3
        clusters.append(
            Cluster(
                template=template,
                count=len(evs),
                level=worst.level,
                first_seen=evs[0].timestamp,
                last_seen=evs[-1].timestamp,
                sample=evs[0].message,
                severity=_SEV[rank],
            )
        )
    return sorted(clusters, key=lambda c: (-_RANK.get(c.level, 1), -c.count))
