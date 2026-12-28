"""Log parsing: structured (JSON/logfmt) by field, plain text by anchored
timestamp/level, multiline stack traces grouped into one event."""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.models.schemas import LogEvent

_LEVELS = {"TRACE", "DEBUG", "INFO", "WARN", "WARNING", "ERROR", "FATAL", "CRITICAL"}
_LEVEL_NUM = {10: "DEBUG", 20: "INFO", 30: "WARN", 40: "ERROR", 50: "CRITICAL"}

# Anchored at line start (after optional bracket) so numbers inside the
# message are never mistaken for a timestamp.
_TS_RE = re.compile(
    r"^\[?(?P<ts>"
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"
    r"|\d{2}:\d{2}:\d{2}(?:[.,]\d+)?"
    r"|\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4}"
    r")\]?\s*"
)
_LEVEL_RE = re.compile(
    r"^\[?(TRACE|DEBUG|INFO|WARN|WARNING|ERROR|FATAL|CRITICAL)\]?\b[\s:\-|]*",
    re.IGNORECASE,
)
_KV_RE = re.compile(r'(\w[\w.-]*)=("[^"]*"|\S+)')
_CONT_RE = re.compile(
    r"^(\s+at [\w.$]+\(|Caused by:|\s*\.\.\. \d+ more|Suppressed:|"
    r'\s+File "[^"]+", line \d+|\s{2,}\S|Traceback \(most recent call last\):)'
)
_EXC_RE = re.compile(r"^[\w.]+(Exception|Error)(:.*)?$")


def _parse_ts(raw: str) -> datetime | None:
    s = raw.strip().strip("[]")
    try:
        if re.fullmatch(r"\d{2}:\d{2}:\d{2}([.,]\d+)?", s):
            s = "2000-01-01T" + s.replace(",", ".")
        elif "/" in s:
            return datetime.strptime(s, "%d/%b/%Y:%H:%M:%S %z")
        else:
            s = s.replace(",", ".").replace(" ", "T", 1)
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            elif re.search(r"[+-]\d{4}$", s):
                s = s[:-2] + ":" + s[-2:]
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    # Naive timestamps are assumed UTC (documented in README/decisions).
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _norm_level(value: Any) -> str | None:
    if isinstance(value, (int, float)):
        return _LEVEL_NUM.get(int(value))
    if isinstance(value, str) and value.upper() in _LEVELS:
        lvl = value.upper()
        return "WARN" if lvl == "WARNING" else lvl
    return None


# --- templating -----------------------------------------------------------
# Context-aware: short IDs normalise only in ID context; status codes and
# ports are semantics, not volatility, and are preserved. See
# docs/decisions/0003-templating-vs-drain3.md
_SUBS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f-]{27,}\b", re.IGNORECASE), "<uuid>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<ip>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.IGNORECASE), "<hex>"),
    (
        re.compile(
            r"\b(\w*(?:id|order|user|account|request|trace|session|payment|"
            r"customer|job|task|seq|no|num)\w*\s*[=:#]?\s*)\d+\b",
            re.IGNORECASE,
        ),
        r"\1<id>",
    ),
    (re.compile(r"#\d+\b"), "#<id>"),
    (re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|sec|seconds|s|%)\b"), "<dur>"),
    (re.compile(r"(?<![:=])\b\d{4,}\b"), "<id>"),
    (re.compile(r"'[^']*'|\"[^\"]*\""), "<str>"),
]


def template_of(message: str) -> str:
    out = message.splitlines()[0] if message else ""
    for pat, repl in _SUBS:
        out = pat.sub(repl, out)
    return re.sub(r"\s+", " ", out).strip()[:240]


# --- structured lines -----------------------------------------------------

def _structured(line: str) -> tuple[datetime | None, str | None, str, dict[str, Any]] | None:
    fields: dict[str, Any] | None = None
    if line.startswith("{"):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict):
            fields = obj
    if fields is None:
        pairs = _KV_RE.findall(line)
        keys = {k.lower() for k, _ in pairs}
        if len(pairs) >= 2 and keys & {"level", "msg", "message", "time", "ts"}:
            fields = {k: v.strip('"') for k, v in pairs}
    if fields is None:
        return None
    lower = {str(k).lower(): v for k, v in fields.items()}
    level = _norm_level(lower.get("level", lower.get("severity", lower.get("lvl"))))
    ts_raw = next(
        (lower[k] for k in ("ts", "time", "timestamp", "@timestamp", "datetime")
         if k in lower),
        None,
    )
    ts = _parse_ts(str(ts_raw)) if ts_raw is not None else None
    msg = next(
        (str(lower[k]) for k in ("msg", "message", "event", "error") if lower.get(k)),
        line,
    )
    return ts, level, msg, fields


def _plain(line: str) -> tuple[datetime | None, str | None, str, dict[str, Any]]:
    ts, rest = None, line
    m = _TS_RE.match(line)
    if m:
        ts, rest = _parse_ts(m.group("ts")), line[m.end():]
    level, m2 = None, _LEVEL_RE.match(rest)
    if m2:
        level, rest = _norm_level(m2.group(1)), rest[m2.end():]
    fields: dict[str, Any] = {}
    for k, v in _KV_RE.findall(rest):
        fields[k] = int(v) if v.isdigit() else v.strip('"')
    return ts, level, rest.strip(" -[]|:"), fields


@dataclass
class ParseResult:
    events: list[LogEvent]
    total_lines: int
    analyzed_lines: int
    dropped_lines: int

    @property
    def truncated(self) -> bool:
        return self.dropped_lines > 0


def _is_continuation(line: str, prev: list[str]) -> bool:
    if not prev:
        return False
    if _CONT_RE.match(line):
        return True
    # Exception header following an error line, or final line of a
    # Python traceback.
    return bool(_EXC_RE.match(line.strip()))


def parse_result(raw: str, max_lines: int = 5000) -> ParseResult:
    lines = raw.splitlines()
    kept = lines[:max_lines]
    groups: list[tuple[int, list[str]]] = []
    for i, line in enumerate(kept, 1):
        if not line.strip():
            continue
        if groups and _is_continuation(line, groups[-1][1]):
            groups[-1][1].append(line)
        else:
            groups.append((i, [line]))
    events: list[LogEvent] = []
    for start, block in groups:
        first = block[0].strip()
        parsed = _structured(first) or _plain(first)
        ts, level, msg, fields = parsed
        if len(block) > 1:
            msg = "\n".join([msg, *block[1:]])
            if level is None:
                level = "ERROR"  # a stack trace with no level is a failure
        events.append(
            LogEvent(
                line_no=start,
                end_line_no=start + len(block) - 1,
                timestamp=ts,
                level=level or "INFO",
                message=msg,
                template=template_of(msg),
                fields=fields,
            )
        )
    return ParseResult(events, len(lines), len(kept), max(0, len(lines) - len(kept)))


def parse_logs(raw: str, max_lines: int = 5000) -> list[LogEvent]:
    return parse_result(raw, max_lines).events
