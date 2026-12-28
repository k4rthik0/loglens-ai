# 🔍 LogLens AI

**Paste logs. Get the root cause — with evidence.**

LogLens AI is a self-contained FastAPI service that turns raw application logs
into clustered failure patterns, ranked root-cause hypotheses, and concrete
next actions. It works **with no API key and no external services**:
deterministic log templating + clustering + an evidence-based rules engine,
with an optional LLM hook for prose summaries when a key is configured.

Built by [Karthik B](https://github.com/k4rthik0) — backend engineer
(Java/Spring Boot/Kafka microservices, Python/FastAPI, LangGraph/RAG).
Inspired by production GenAI root-cause tooling that cut troubleshooting
effort by 30–40%.

![CI](https://github.com/k4rthik0/loglens-ai/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)
![License](https://img.shields.io/badge/license-MIT-green)

## Why

During an incident, engineers drown in near-duplicate log lines. LogLens
collapses them into patterns, ranks what actually broke, and shows the
evidence behind every hypothesis — so the first 15 minutes of debugging
become 2.

## Features

- **Parsing** — JSON and logfmt by field; plain text with anchored
  timestamps (timezone-aware, comma-millis included) and levels;
  Java/Python stack traces grouped into one event.
- **Log templating & clustering** — UUIDs, IPs, IDs (including short
  IDs in ID context) and durations are normalised; status codes and
  ports are preserved as semantics.
- **Ranked root-cause hypotheses** — connection failures, pool exhaustion,
  deadlocks, Kafka rebalances, OOM, auth failures, rate limits, timeout
  cascades and code defects. Only WARN+ lines are evidence, status
  codes need status-field context, and each hypothesis carries a
  documented ranking score with breakdown (not a calibrated
  probability), evidence lines, likely cause and recommended actions.
- **Severity & error rate** — `critical` requires error volume, not
  just a high rate on a tiny sample. Input truncation past
  `max_lines` is reported in the response.
- **No API key needed** — analysis is fully deterministic. An LLM
  hook exists as an extension point; it does not call a provider yet.
- Typed Pydantic schemas, OpenAPI docs, healthcheck, non-root Docker
  image, docker-compose, GitHub Actions CI (ruff + mypy + tests +
  Docker build).

## Architecture

```mermaid
flowchart LR
    A[Raw logs] --> B[Parser<br/>timestamp · level · message]
    B --> C[Templating<br/>normalise volatile tokens]
    C --> D[Clustering<br/>patterns + severity]
    D --> E[Rules engine<br/>hypotheses + evidence]
    E --> F{LLM key set?}
    F -- yes --> G[LLM prose summary]
    F -- no --> H[Deterministic summary]
    G --> I[JSON response]
    H --> I
```

```
app/
├── main.py            # FastAPI app + landing page
├── api/routes.py      # /health, /api/v1/analyze
├── core/config.py     # settings (env-driven)
├── models/schemas.py  # typed request/response models
└── services/
    ├── parser.py      # log parsing + templating
    ├── clustering.py  # pattern clustering + severity
    ├── rules.py       # root-cause rules engine
    ├── llm.py         # optional LLM hook
    └── analyzer.py    # orchestration
tests/                 # parser, analyzer, API tests
```

## Quickstart

```bash
git clone https://github.com/k4rthik0/loglens-ai.git
cd loglens-ai
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# open http://localhost:8000  (docs at /docs)
```

Or with Docker:

```bash
docker compose up --build
```

## API

`POST /api/v1/analyze`

```bash
curl -s localhost:8000/api/v1/analyze -H 'Content-Type: application/json' -d '{
  "service": "payments-api",
  "context": "Deployed v1.4.2 at 09:55",
  "logs": "2026-12-28T10:01:11Z ERROR connection refused to postgres:5432 id=884120\n2026-12-28T10:01:13Z WARN connection pool exhausted waiting=37"
}'
```

Response (abridged):

```json
{
  "service": "payments-api",
  "parsed_events": 2,
  "error_rate": 0.5,
  "severity": "high",
  "summary": "payments-api: 2 events, 1 errors (50.0%), 2 distinct patterns. Leading hypothesis: Downstream connection failure. Context noted: Deployed v1.4.2 at 09:55",
  "clusters": [{"template": "connection refused to postgres:5432 id=<id>", "count": 1, "level": "ERROR"}],
  "root_causes": [{
    "title": "Downstream connection failure",
    "score": 0.812,
    "score_breakdown": {"specificity": 0.95, "level": 0.85, "count": 0.361, "time_clustering": 1.0},
    "evidence": ["1x [ERROR] connection refused to postgres:5432 id=884120"],
    "likely_cause": "A dependency is unreachable or its connection pool is saturated.",
    "recommended_actions": ["Check downstream health and connection-pool metrics"]
  }]
}
```

`GET /health` → `{"status": "ok", "service": "loglens-ai"}`

A sample log file and request body live in [`examples/`](examples/).

## Design decisions

- **Deterministic first, LLM second.** Clustering and rules are pure,
  testable functions; the same input always yields the same diagnosis.
  The LLM is an optional narrator, never the source of truth — critical
  when the tool is used during real incidents.
- **Evidence or it didn't happen.** Every hypothesis carries the exact
  log lines that support it and an auditable score breakdown
  (specificity, level, count, time clustering). Design decisions are
  recorded in [`docs/decisions/`](docs/decisions/).
- **No secrets required.** Demos, CI and forks run with zero configuration;
  keys are read from the environment only.
- **Bounded input.** `max_lines` caps parsing work; timeline and cluster
  output are truncated to keep responses small and fast.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q        # parser, clustering, rules, API, Phase 1 correctness
ruff check app tests
mypy app
```

## Roadmap

- [ ] Streaming ingestion (Kafka consumer) with sliding-window analysis
- [ ] RAG over runbooks: match hypotheses to internal remediation docs
- [ ] LangGraph agent that verifies hypotheses against metrics/traces
- [ ] Multi-service correlation by trace ID

## License

MIT © Karthik B
