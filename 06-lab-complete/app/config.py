"""Configuration from environment; dotenv never overrides supplied variables."""
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv(override=False)


@dataclass(frozen=True)
class Settings:
    port: int = int(os.getenv("PORT", "8000"))
    environment: str = os.getenv("ENVIRONMENT", "development")
    agent_api_key: str = field(default=os.getenv("AGENT_API_KEY", ""), repr=False)
    redis_url: str = field(default=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"), repr=False)
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "10"))
    daily_budget_usd: float = float(os.getenv("DAILY_BUDGET_USD", "1.0"))

    def __post_init__(self):
        if not 1 <= self.port <= 65535 or self.rate_limit_per_minute < 1:
            raise ValueError("PORT and RATE_LIMIT_PER_MINUTE must be positive and in range")
        if not 0 <= self.daily_budget_usd < float("inf"):
            raise ValueError("DAILY_BUDGET_USD must be finite and nonnegative")


settings = Settings()
