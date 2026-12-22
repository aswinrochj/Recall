"""RQ background worker: runs OCR jobs and the recompute (topics + model + predictions) job."""

from redis import Redis
from rq import Worker

from app.config import get_settings
from app.observability import setup_logging

QUEUES = ["default"]


def main() -> None:
    setup_logging()
    connection = Redis.from_url(get_settings().redis_url)
    # The scheduler is needed for delayed retries (Retry(interval=...)).
    Worker(QUEUES, connection=connection).work(with_scheduler=True)


if __name__ == "__main__":
    main()
