"""Rate limiter abstraction: process-local sliding window or Redis-backed distributed limiter."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from datetime import UTC, date, datetime
from typing import Protocol

logger = logging.getLogger(__name__)


class RateLimiter(Protocol):
    def allow(self, client_key: str) -> tuple[bool, int]: ...


class InMemoryRateLimiter:
    """Sliding-window per-client IP rate limiter (process-local for POC deployments)."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> tuple[bool, int]:
        now = time.monotonic()
        bucket = self._hits[client_key]
        cutoff = now - self._window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self._max_requests:
            retry_after = max(1, int(self._window_seconds - (now - bucket[0])) + 1)
            return False, retry_after
        bucket.append(now)
        if len(self._hits) > 2000:
            stale_keys = [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]
            for key in stale_keys:
                self._hits.pop(key, None)
        return True, 0


class RedisRateLimiter:
    """Fixed-window distributed limiter backed by Redis (activated when REDIS_URL is set)."""

    def __init__(self, redis_url: str, max_requests: int, window_seconds: int = 60) -> None:
        try:
            import redis  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "REDIS_URL is configured but the 'redis' package is not installed. "
                "Install it with: pip install redis"
            ) from exc
        self._client = redis.from_url(redis_url, decode_responses=True, socket_timeout=2.0)
        self._max_requests = max_requests
        self._window_seconds = window_seconds

    def allow(self, client_key: str) -> tuple[bool, int]:
        window_bucket = int(time.time() // self._window_seconds)
        key = f"dermacortex:rl:{window_bucket}:{client_key}"
        try:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, self._window_seconds + 5)
            count, _ = pipe.execute()
            if int(count) > self._max_requests:
                retry_after = self._window_seconds - (int(time.time()) % self._window_seconds)
                return False, max(1, retry_after)
            return True, 0
        except Exception as exc:
            logger.error("Redis rate limiter unavailable (%s); failing open for request.", exc)
            return True, 0


def build_rate_limiter(*, redis_url: str, max_requests: int) -> RateLimiter:
    cleaned = redis_url.strip()
    if cleaned:
        logger.info("Using RedisRateLimiter (distributed fixed window, %d req/min).", max_requests)
        return RedisRateLimiter(cleaned, max_requests=max_requests, window_seconds=60)
    return InMemoryRateLimiter(max_requests=max_requests, window_seconds=60.0)


class DailyQuotaGuard:
    """Process-local UTC-day global scan ceiling (protects API spend across all IPs)."""

    def __init__(self, max_daily_scans: int) -> None:
        self._max_daily_scans = max(1, max_daily_scans)
        self._day: date = datetime.now(UTC).date()
        self._count = 0

    def _roll_if_new_day(self) -> None:
        today = datetime.now(UTC).date()
        if today != self._day:
            self._day = today
            self._count = 0

    def remaining(self) -> int:
        self._roll_if_new_day()
        return max(0, self._max_daily_scans - self._count)

    def try_consume(self) -> bool:
        self._roll_if_new_day()
        if self._count >= self._max_daily_scans:
            return False
        self._count += 1
        return True
