"""Run Phase 1 with Prefect for task logs and failure visibility."""

import os

from prefect import flow, task
from prefect.cache_policies import NO_CACHE
from prefect.logging import get_run_logger

from . import database, pipeline


def load_release(processed):
    dsn = os.environ["CORENEX_DATABASE_URL"]
    database.migrate(dsn)
    return database.load(dsn, processed)


# HTTP retry/backoff lives inside acquisition. Quality errors require correction.
acquire_task = task(pipeline.acquire, cache_policy=NO_CACHE, persist_result=False)
build_task = task(pipeline.build, cache_policy=NO_CACHE, persist_result=False)
load_task = task(load_release, cache_policy=NO_CACHE, persist_result=False)


@flow(name="CoreNex Phase 1", persist_result=False, log_prints=True)
def phase1(config_path, root, *, with_db=False):
    acquire_task(config_path, root)
    processed = build_task(config_path, root)
    release = load_task(processed) if with_db else None
    get_run_logger().info("Processed datasets ready at %s", processed)
    return release or str(processed)
