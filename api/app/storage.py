"""Where uploaded papers and page images live.

STORAGE_BACKEND=local     files on disk under UPLOAD_DIR (a Docker volume locally)
STORAGE_BACKEND=database  bytes in the stored_files table, for hosts where the API and the
                          worker are separate machines without a shared disk (Render)

Callers only see relative paths like "papers/12/page-1.jpg", so the backend can change.
"""

import shutil
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings


def _open_session() -> AbstractContextManager[Session]:
    from app.db import SessionLocal

    return SessionLocal()


# Tests replace this so stored files go through their own transaction.
open_session: Callable[[], AbstractContextManager[Session]] = _open_session


def _in_db() -> bool:
    return get_settings().storage_backend == "database"


def _check(relative: str) -> str:
    if relative.startswith("/") or ".." in Path(relative).parts:
        raise ValueError("Path escapes the upload folder")
    return relative


def root() -> Path:
    path = Path(get_settings().upload_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def paper_dir(paper_id: int) -> str:
    return f"papers/{paper_id}"


def save(relative: str, data: bytes) -> str:
    _check(relative)
    if _in_db():
        from app.models import StoredFile

        with open_session() as db:
            db.merge(StoredFile(path=relative, data=data))
            db.commit()
        return relative
    target = absolute(relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return relative


def read(relative: str) -> bytes:
    _check(relative)
    if _in_db():
        from app.models import StoredFile

        with open_session() as db:
            data = db.scalar(select(StoredFile.data).where(StoredFile.path == relative))
        if data is None:
            raise FileNotFoundError(relative)
        return data
    return absolute(relative).read_bytes()


def delete_prefix(prefix: str) -> None:
    """Remove a folder of files, e.g. everything of one paper."""
    _check(prefix)
    if _in_db():
        from app.models import StoredFile

        with open_session() as db:
            db.execute(delete(StoredFile).where(StoredFile.path.startswith(prefix + "/")))
            db.commit()
        return
    shutil.rmtree(absolute(prefix), ignore_errors=True)


def absolute(relative: str) -> Path:
    base = root()
    target = (base / relative).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Path escapes the upload folder")
    return target
