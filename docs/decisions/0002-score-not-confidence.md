# 0002: Ranking score, not confidence

The old `min(0.95, 0.55 + share)` gave a single line 0.95. It is
replaced by `score`, explicitly not a calibrated probability:

score = 0.45*specificity + 0.25*level + 0.20*count + 0.10*time_clustering

- specificity: strongest matched pattern (0.65 generic timeout to
  0.98 OutOfMemoryError); status-field matches score 0.9.
- level: WARN 0.45, ERROR 0.85, FATAL/CRITICAL 1.0 (max over evidence).
- count: log1p(n)/log1p(20), capped at 1 — repetition helps with
  diminishing returns.
- time_clustering: fraction of evidence events within 60s of the
  previous one; 0 for a single event or missing timestamps.

Every response carries `score_breakdown` so the ranking is auditable.
Calibration against labelled incidents is Phase 2 work; until then no
probability claim is made anywhere.
