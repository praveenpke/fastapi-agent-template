"""Application settings loaded from environment / .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful assistant with access to tools. "
    "Use tools when they help you answer accurately. "
    "Answer concisely."
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "fastapi-agent-template"
    dev_mode: bool = True
    log_level: str = "INFO"

    # Client auth: requests must send X-API-Key matching this value.
    # Auth is skipped when dev_mode=True or api_key is unset.
    api_key: str | None = None

    # LLM provider. When anthropic_api_key is unset the app falls back to a
    # deterministic fake model so it runs (and tests pass) with no key.
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-4-8"
    system_prompt: str = DEFAULT_SYSTEM_PROMPT

    # Persistence (LangGraph checkpoints + session index share this SQLite file).
    checkpoint_db: str = "data/agent.sqlite"

    # Rate limiting (in-memory sliding window, per API key / client IP).
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 60

    # Tools: comma-separated allowlist of tool names; empty means all registered
    # tools are available to the agent.
    tool_allowlist: str = ""
    tool_timeout_seconds: float = 10.0

    # Observability
    otel_enabled: bool = False
    otel_console_export: bool = False

    # Serve the built frontend (web/dist) from FastAPI when the directory
    # exists — used by the Docker image to ship a single container.
    static_dir: str = "web/dist"

    @property
    def allowed_tools(self) -> set[str] | None:
        names = {t.strip() for t in self.tool_allowlist.split(",") if t.strip()}
        return names or None

    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_key) and not self.dev_mode


@lru_cache
def get_settings() -> Settings:
    return Settings()
