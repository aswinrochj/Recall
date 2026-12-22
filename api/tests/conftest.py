"""Shared test setup.

Database tests run against a real Postgres (pgvector image) in a separate `recall_test`
database, so constraints, full-text search and vectors are tested for real. The schema is
built with the Alembic migrations, and every test runs inside a transaction that is rolled
back, so tests never see each other's data.

If Postgres isn't reachable, DB tests are skipped locally but FAIL in CI (REQUIRE_DB=1).
"""

import os

# Test settings must be in place before the app is imported (they override any .env values).
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "ALLOWED_EMAIL_DOMAIN": "college.edu",
        "ADMIN_EMAILS": "admin@college.edu",
        "DEV_LOGIN_ENABLED": "true",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
        "UPLOAD_DIR": "/tmp/recall-test-uploads",
    }
)

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Engine, make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.observability import MemoryCounterStore, get_counter_store  # noqa: E402
from app.queue import get_enqueue_recompute  # noqa: E402
from app.routers.metrics import get_queue_size  # noqa: E402

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://recall:recall@localhost:5432/recall_test"
)
API_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ensure_database(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": target.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    admin.dispose()


def run_migrations(engine: Engine, revision: str = "head") -> None:
    cfg = Config(os.path.join(API_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(API_DIR, "migrations"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, revision)


def reset_schema(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    try:
        _ensure_database(TEST_DATABASE_URL)
        eng = create_engine(TEST_DATABASE_URL)
        with eng.connect():
            pass
    except Exception as exc:  # pragma: no cover - depends on the machine
        if os.environ.get("REQUIRE_DB") == "1":
            raise
        pytest.skip(f"Postgres not reachable at TEST_DATABASE_URL ({exc.__class__.__name__})")
    reset_schema(eng)
    run_migrations(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose commits only release a SAVEPOINT; everything is rolled back after."""
    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


@pytest.fixture
def recompute_calls() -> Iterator[list[int]]:
    """Subject ids the API asked to recompute (no Redis needed in tests)."""
    calls: list[int] = []
    app.dependency_overrides[get_enqueue_recompute] = lambda: calls.append
    yield calls
    app.dependency_overrides.pop(get_enqueue_recompute, None)


@pytest.fixture
def counters() -> Iterator[MemoryCounterStore]:
    """Rate-limit counters in memory (fresh for every test)."""
    store = MemoryCounterStore()
    app.dependency_overrides[get_counter_store] = lambda: store
    yield store
    app.dependency_overrides.pop(get_counter_store, None)


@pytest.fixture
def client(
    db: Session, recompute_calls: list[int], counters: MemoryCounterStore
) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_queue_size] = lambda: 0
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_queue_size, None)


def login(client: TestClient, email: str, name: str = "") -> dict:
    res = client.post("/auth/dev-login", json={"email": email, "name": name})
    assert res.status_code == 200, res.text
    return res.json()
