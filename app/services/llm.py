"""Optional LLM hook.

If an API key is configured, an LLM may rewrite the deterministic summary
into prose. It never invents evidence: it receives only clusters and
rule-based hypotheses, and any failure falls back silently.
"""

from app.core.config import Settings


async def maybe_enhance(summary: str, settings: Settings) -> tuple[str, bool]:
    if not (settings.openai_api_key or settings.anthropic_api_key):
        return summary, False
    # Extension point: call your provider here with `summary` as context.
    # Kept dependency-free by default so CI and demos need no secrets.
    return summary, False
