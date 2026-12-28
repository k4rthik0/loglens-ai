from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.api.routes import router
from app.core.config import get_settings

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="AI-assisted root-cause analysis for application logs. "
    "Deterministic clustering + rules; optional LLM hook, no key required.",
)
app.include_router(router)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> str:
    return """<!doctype html><title>LogLens AI</title>
<style>body{font-family:system-ui;max-width:760px;margin:4rem auto;padding:0 1rem;line-height:1.6}
code{background:#f1f5f9;padding:.15rem .4rem;border-radius:6px}</style>
<h1>🔍 LogLens AI</h1>
<p>Paste logs, get clustered failure patterns, ranked root-cause hypotheses
with evidence, and concrete next actions — no API key needed.</p>
<p>Try <a href="/docs">interactive API docs</a> or
<code>POST /api/v1/analyze</code>. Health: <a href="/health">/health</a></p>"""
