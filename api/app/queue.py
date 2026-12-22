"""Background job queue (Redis + RQ).

The API only *enqueues*; the worker container runs the job. Routes get the enqueue function
through a dependency so tests can swap in a fake that just records calls.
"""

from collections.abc import Callable

from redis import Redis
from rq import Queue, Retry
from rq.exceptions import NoSuchJobError
from rq.job import Job

from app.config import get_settings

MAX_ATTEMPTS = 3  # first try + 2 retries
RETRY_DELAYS = [15, 60]  # seconds between attempts

Enqueue = Callable[[int], None]


def get_queue(name: str = "default") -> Queue:
    return Queue(name, connection=Redis.from_url(get_settings().redis_url))


def enqueue_process_paper(paper_id: int) -> None:
    get_queue().enqueue(
        "app.jobs.process_paper",
        paper_id,
        retry=Retry(max=MAX_ATTEMPTS - 1, interval=RETRY_DELAYS),
        job_timeout=600,
    )


def get_enqueue_paper() -> Enqueue:
    return enqueue_process_paper


def enqueue_recompute(subject_id: int) -> None:
    """Re-cluster topics + retrain + rewrite predictions (runs in the worker)."""
    get_queue().enqueue("app.jobs.recompute_subject", subject_id, job_timeout=1800)


def get_enqueue_recompute() -> Enqueue:
    return enqueue_recompute


def enqueue_retrain() -> str:
    """Retrain + rewrite all predictions in the worker. Returns the job id to poll."""
    return get_queue().enqueue("app.jobs.retrain_all", job_timeout=1800).id


def get_enqueue_retrain() -> Callable[[], str]:
    return enqueue_retrain


def job_status(job_id: str) -> dict:
    """queued / started / finished / failed (or unknown once Redis has expired the job)."""
    try:
        job = Job.fetch(job_id, connection=get_queue().connection)
    except NoSuchJobError:
        return {"status": "unknown"}
    status = job.get_status(refresh=False)
    out: dict = {"status": status.value if status else "unknown"}
    if out["status"] == "finished":
        out["result"] = job.return_value()
    return out


def get_job_status() -> Callable[[str], dict]:
    return job_status
