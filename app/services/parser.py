import re

from app.models.schemas import LogEvent

TS = re.compile(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)")
LEVEL = re.compile(r"\b(TRACE|DEBUG|INFO|WARN|WARNING|ERROR|FATAL|CRITICAL)\b", re.IGNORECASE)
# Normalise volatile tokens so near-identical lines cluster together.
_SUBS = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f-]{27,}\b", re.IGNORECASE), "<uuid>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<ip>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.IGNORECASE), "<hex>"),
    (re.compile(r"\b\d+(?:\.\d+)?\s*(ms|s|sec|seconds|%)\b"), "<dur>"),
    (re.compile(r"\b\d{4,}\b"), "<id>"),
    (re.compile(r"'[^']*'|\"[^\"]*\""), "<str>"),
]


def template_of(message: str) -> str:
    out = message
    for pat, repl in _SUBS:
        out = pat.sub(repl, out)
    return re.sub(r"\s+", " ", out).strip()[:240]


def parse_logs(raw: str, max_lines: int = 5000) -> list[LogEvent]:
    events = []
    for i, line in enumerate(raw.splitlines()[:max_lines], 1):
        line = line.strip()
        if not line:
            continue
        ts = TS.search(line)
        lvl = LEVEL.search(line)
        level = lvl.group(1).upper() if lvl else "INFO"
        if level == "WARNING":
            level = "WARN"
        msg = line
        if ts:
            msg = msg.replace(ts.group(1), "", 1)
        if lvl:
            msg = LEVEL.sub("", msg, count=1)
        msg = msg.strip(" -[]|:")
        events.append(
            LogEvent(
                line_no=i,
                timestamp=ts.group(1) if ts else None,
                level=level,
                message=msg,
                template=template_of(msg),
            )
        )
    return events
