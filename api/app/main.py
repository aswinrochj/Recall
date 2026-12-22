"""FastAPI application entry point."""

from typing import Annotated

from fastapi import Depends, FastAPI, Response, status
from starlette.middleware.sessions import SessionMiddleware

from app import auth
from app.config import get_settings
from app.health import check_database, check_redis
from app.observability import RequestTimingMiddleware, setup_logging
from app.routers import (
    admin_users,
    metrics,
    papers,
    predictions,
    reports,
    search,
    subjects,
    topics,
    training,
)

settings = get_settings()
setup_logging()
app = FastAPI(title=settings.app_name)

# Signed (not encrypted) cookie that holds only the user id. 7 days.
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="recall_session",
    max_age=7 * 24 * 3600,
    same_site="lax",
    https_only=settings.cookie_secure,
)
app.add_middleware(RequestTimingMiddleware)

app.include_router(auth.router)
app.include_router(subjects.router)
app.include_router(admin_users.router)
app.include_router(papers.router)
app.include_router(topics.router)
app.include_router(predictions.router)
app.include_router(search.router)
app.include_router(reports.router)
app.include_router(metrics.router)
app.include_router(training.router)


def get_health_checks() -> dict[str, bool]:
    """Wrapped in a dependency so tests can replace the real checks."""
    return {"database": check_database(), "redis": check_redis()}


@app.get("/health")
def health(
    response: Response, checks: Annotated[dict[str, bool], Depends(get_health_checks)]
) -> dict:
    healthy = all(checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ok" if healthy else "degraded",
        "checks": {name: "ok" if ok else "unreachable" for name, ok in checks.items()},
    }
