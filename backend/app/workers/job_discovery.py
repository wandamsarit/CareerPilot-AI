# Job discovery worker (Phase 5 skeleton).
# Runs every JOB_DISCOVERY_INTERVAL_MINUTES; full ATS adapters come in Phase 5.

from __future__ import annotations

import asyncio
import time

import structlog
from apscheduler.schedulers.blocking import BlockingScheduler

from app.config import get_settings

logger = structlog.get_logger(__name__)


def run_discovery_cycle() -> None:
    logger.info("job_discovery_cycle_start")
    # Phase 5: fetch Greenhouse/Lever/Ashby + career pages,
    # normalize, dedupe, analyze, score, notify.
    logger.info("job_discovery_cycle_skip", reason="Phase 5 not yet implemented")


def main() -> None:
    settings = get_settings()
    interval = settings.job_discovery_interval_minutes
    logger.info("worker_start", interval_minutes=interval)
    scheduler = BlockingScheduler()
    scheduler.add_job(run_discovery_cycle, "interval", minutes=interval, id="discovery")
    run_discovery_cycle()
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("worker_stop")


if __name__ == "__main__":
    main()
