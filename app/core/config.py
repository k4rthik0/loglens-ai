from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "LogLens AI"
    environment: str = "development"
    max_lines: int = 5000
    # Optional: set OPENAI_API_KEY / ANTHROPIC_API_KEY to enable an LLM
    # summariser hook. The service is fully functional without any key.
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
