# 0004: Parsing, truncation and severity

- JSON and logfmt lines are parsed by field (level, timestamp,
  message, status, plus all fields retained); plain text uses
  anchored timestamp/level so message content is never misread.
- Timestamps parse to timezone-aware datetimes, including comma
  millis (`10:00:00,123`) and offsets. Naive timestamps are assumed
  UTC; time-only stamps get a fixed epoch date so relative ordering
  and clustering still work.
- Java traces (including `Caused by:` / `... N more`) and Python
  tracebacks group into one event with line span.
- Truncation is reported (`truncated`, `analyzed_lines`,
  `dropped_lines`) and totals are consistent: `total_lines` is the
  input, `parsed_events` is after grouping, error rate is over
  parsed events.
- Severity `critical` requires volume (>=5 errors at >=25% rate, or
  >=3 fatals). A one-line 100%-error input is `high`, not critical.
