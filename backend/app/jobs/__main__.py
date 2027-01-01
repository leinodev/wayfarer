import logging
import signal
import sys
from collections.abc import Sequence

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.modules import load_modules
from app.core.monitoring import init_monitoring
from app.jobs.queue import enqueue
from app.jobs.registry import handlers_for, schedules_for
from app.jobs.worker import Worker

logger = logging.getLogger("wayfarer.jobs")
USAGE = "usage: python -m app.jobs {worker | enqueue <kind>}"


def main(argv: Sequence[str]) -> int:
    from app.db.session import SessionLocal

    settings = get_settings()
    configure_logging(settings.log_format)
    specs = load_modules(settings.module_list)
    handlers = handlers_for(specs)
    if list(argv) == ["worker"]:
        init_monitoring(settings)
        worker = Worker(
            SessionLocal,
            handlers,
            schedules_for(specs),
            poll_seconds=settings.job_poll_seconds,
            max_attempts=settings.job_max_attempts,
        )
        signal.signal(signal.SIGTERM, lambda *_: worker.stop())
        signal.signal(signal.SIGINT, lambda *_: worker.stop())
        logger.info("worker_started", extra={"handlers": len(handlers)})
        worker.run_forever()
        logger.info("worker_stopped")
        return 0
    if len(argv) == 2 and argv[0] == "enqueue":
        if argv[1] not in handlers:
            print(f"unknown job kind; known: {', '.join(sorted(handlers))}")  # noqa: T201
            return 2
        with SessionLocal() as db:
            job_id = enqueue(db, argv[1], {})
            db.commit()
        print(job_id)  # noqa: T201
        return 0
    print(USAGE)  # noqa: T201
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
