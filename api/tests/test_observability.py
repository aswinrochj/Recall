"""Rate limiting, JSON logs and the admin metrics endpoint."""

import json
import logging

from app.observability import JsonFormatter, RateLimit
from tests.conftest import login


def test_login_is_rate_limited_per_client(client, counters) -> None:
    for _ in range(20):
        assert client.post("/auth/dev-login", json={"email": "a@college.edu"}).status_code == 200
    res = client.post("/auth/dev-login", json={"email": "a@college.edu"})
    assert res.status_code == 429 and int(res.headers["Retry-After"]) > 0


def test_limits_count_users_separately(counters) -> None:
    from starlette.requests import Request

    limit = RateLimit("t", limit=1, window=60)

    def req(uid):
        scope = {"type": "http", "session": {"uid": uid} if uid else {}, "client": ("1.2.3.4", 1)}
        return Request(scope)

    limit(req(1), counters)
    limit(req(2), counters)  # a different user has their own counter
    try:
        limit(req(1), counters)
        raise AssertionError("second hit should be refused")
    except Exception as exc:  # HTTPException 429
        assert getattr(exc, "status_code", None) == 429


def test_json_log_lines_include_extra_fields() -> None:
    record = logging.LogRecord("app", logging.INFO, __file__, 1, "ocr_done", (), None)
    record.paper_id = 7
    line = json.loads(JsonFormatter().format(record))
    assert line["message"] == "ocr_done" and line["paper_id"] == 7 and line["level"] == "INFO"


def test_metrics_admin_only(client) -> None:
    login(client, "priya@college.edu")
    assert client.get("/metrics").status_code == 403
    login(client, "admin@college.edu")
    body = client.get("/metrics").json()
    assert set(body["papers_by_status"]) == {
        "queued",
        "processing",
        "needs_review",
        "done",
        "failed",
    }
    assert body["api"]["count"] >= 1 and body["queue"]["jobs_waiting"] == 0
    assert body["model"] is None
