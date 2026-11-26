"""Daily UTC budget shared across workers; the lab's token prices are simulated."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r

PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _budget_key() -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return f"day14:{settings.environment}:cost:{now:%Y-%m-%d}", int(tomorrow.timestamp())


def check_budget() -> None:
    key, _ = _budget_key()
    try:
        spent = float(r.get(key) or 0)
    except RedisError:
        raise HTTPException(status_code=503, detail="Budget service unavailable") from None
    if spent >= settings.daily_budget_usd:
        raise HTTPException(status_code=402, detail="Daily budget exhausted")


def record_cost(input_tokens: int, output_tokens: int) -> float:
    cost = (input_tokens * PRICE_INPUT_PER_1K + output_tokens * PRICE_OUTPUT_PER_1K) / 1000
    key, expires_at = _budget_key()
    try:
        with r.pipeline(transaction=True) as pipeline:
            pipeline.incrbyfloat(key, cost)
            pipeline.expireat(key, expires_at)
            pipeline.execute()
    except RedisError:
        raise HTTPException(status_code=503, detail="Budget service unavailable") from None
    return cost
