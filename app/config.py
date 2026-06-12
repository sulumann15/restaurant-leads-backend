from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    redis_url: str = "redis://redis:6379/0"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    # --- Multi-agent pipeline guardrails ---
    # Max times the outreach writer may redraft for one lead before the QA agent
    # routes it to needs_human. Caps the agent feedback loop so it can't run unchecked.
    agent_max_attempts: int = 2
    # Hard ceiling on a generated outreach message; longer drafts are rejected by QA.
    outreach_max_chars: int = 1200
    # Token ceiling on every Groq completion (bounds cost + runaway output).
    groq_max_tokens: int = 700
    # Global cap on Groq calls per rolling hour across all agents (cost guardrail).
    groq_hourly_limit: int = 200
    # Minimum QA score (0-100) required to approve an outreach draft.
    qa_pass_threshold: int = 70

    # --- Automation ---
    # How often the scheduler sweeps the DB for leads needing the pipeline (seconds).
    pipeline_sweep_interval: int = 60

    # --- Frontend ---
    # Comma-separated list of allowed CORS origins for the Vite dev server.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    class Config:
        env_file = ".env"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
