"""Dependency checks used by the /health endpoint.

Each check returns True if the service answers, False otherwise.
They never raise, so /health can always report a result.
"""

import psycopg
import redis

from app.config import get_settings


def check_database() -> bool:
    try:
        with psycopg.connect(get_settings().database_url, connect_timeout=2) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


def check_redis() -> bool:
    try:
        client = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
        return bool(client.ping())
    except Exception:
        return False
