"""Structured logs, request timing and rate limiting.

Logs: one JSON object per line (easy to search on Render/Railway): time, level, logger, message
and any `extra={...}` fields. Every request logs method, path, status and duration.

Rate limiting: fixed window counters in Redis. Key = route name + user id (or IP when signed
out) + current window number. INCR returns the count; the first hit sets an expiry. Simple,
shared by all API processes, and good enough for an app of this size. If Redis is down we
let requests through (and log it) rather than take the whole app down.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from collections import deque
from datetime import UTC, datetime
from typing import Annotated, Protocol

from fastapi import Depends, HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings

log = logging.getLogger("app")
_STANDARD = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        data.update({k: v for k, v in record.__dict__.items() if k not in _STANDARD})
        if record.exc_info:
            data["error"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str)


def setup_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)


# ---- request timing -------------------------------------------------------------------------

LATENCIES: deque[float] = deque(maxlen=2000)  # last 2000 request durations (ms), this process
COUNTS = {"requests": 0, "errors_5xx": 0}


class RequestTimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            ms = (time.perf_counter() - start) * 1000
            LATENCIES.append(ms)
            COUNTS["requests"] += 1
            COUNTS["errors_5xx"] += status_code >= 500
            if request.url.path != "/health":
                log.info(
                    "request",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status": status_code,
                        "duration_ms": round(ms, 1),
                    },
                )


def latency_summary() -> dict:
    if not LATENCIES:
        return {"count": 0, "p50_ms": None, "p95_ms": None}
    ordered = sorted(LATENCIES)

    def pct(p: float) -> float:
        return round(ordered[min(len(ordered) - 1, int(p * len(ordered)))], 1)

    return {"count": len(ordered), "p50_ms": pct(0.5), "p95_ms": pct(0.95)}


# ---- rate limiting --------------------------------------------------------------------------


class CounterStore(Protocol):
    def hit(self, key: str, window_seconds: int) -> int: ...


class RedisCounterStore:
    def __init__(self, url: str):
        self.redis = Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)

    def hit(self, key: str, window_seconds: int) -> int:
        pipe = self.redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)
        count, _ = pipe.execute()
        return int(count)


class MemoryCounterStore:
    """For tests (and a single process without Redis)."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def hit(self, key: str, window_seconds: int) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]


_store: CounterStore | None = None


def get_counter_store() -> CounterStore:
    global _store
    if _store is None:
        _store = RedisCounterStore(get_settings().redis_url)
    return _store


class RateLimit:
    """Dependency: allow `limit` requests per `window` seconds per user (or per IP)."""

    def __init__(self, name: str, limit: int, window: int, by_ip: bool = False):
        self.name, self.limit, self.window, self.by_ip = name, limit, window, by_ip

    def __call__(
        self, request: Request, store: Annotated[CounterStore, Depends(get_counter_store)]
    ):
        signed_in = "session" in request.scope and not self.by_ip
        uid = request.session.get("uid") if signed_in else None
        who = f"u{uid}" if uid else f"ip{request.client.host if request.client else 'unknown'}"
        window_no = int(time.time() // self.window)
        key = f"rl:{self.name}:{who}:{window_no}"
        try:
            count = store.hit(key, self.window)
        except RedisError:
            log.warning("rate_limit_unavailable", extra={"limit_name": self.name})
            return
        if count > self.limit:
            retry_after = self.window - int(time.time()) % self.window
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many requests. Please wait a moment and try again.",
                headers={"Retry-After": str(retry_after)},
            )


# Limits per user (or per IP when signed out).
LOGIN_LIMIT = RateLimit("login", limit=20, window=60, by_ip=True)  # stop password-style guessing
UPLOAD_LIMIT = RateLimit("upload", limit=20, window=3600)
REPORT_LIMIT = RateLimit("report", limit=30, window=3600)
SEARCH_LIMIT = RateLimit("search", limit=60, window=60)
