"""Background jobs on Postgres: a queue (`queue`), handlers (`registry`) and a worker loop.

    python -m app.jobs worker          # run the worker (production: its own container)
    python -m app.jobs enqueue <kind>  # queue one job by hand, e.g. ops.prune_jobs

Payloads hold ids only, never user text. A failed job keeps the exception's class name,
never its message. Handlers must be idempotent: a job may run again after a crash.
"""
