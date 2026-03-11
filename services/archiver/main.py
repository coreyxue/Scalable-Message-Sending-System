"""
archiver — nightly export of old messages to Google Cloud Storage.

Runs on a cron schedule (default: 03:00 UTC daily).
Each run:
  1. Scans MySQL for messages older than ARCHIVE_OLDER_THAN_DAYS (default 100).
  2. Streams them as NDJSON.gz to GCS at gs://<bucket>/YYYY/MM/DD/<run_id>.ndjson.gz
  3. Deletes the archived rows from MySQL (messages + message_statuses).
  4. Repeats in batches of 1000 until no rows remain.

The GCS manifest object (gs://<bucket>/manifests/<run_id>.json) records
every archived message ID, so a failed mid-run restart can skip already-done IDs.
"""
import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from shared.config import settings
from shared.db import create_pool
import scanner
import uploader
import cleaner

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def archive_job() -> None:
    logger.info("Archive job started")
    pool = await create_pool()
    try:
        gcs_client = uploader.build_gcs_client()
        total = 0
        async for batch in scanner.iter_old_messages(pool, settings.archive_older_than_days):
            if not batch:
                break
            run_id, gcs_path = await uploader.upload_batch(gcs_client, batch)
            await cleaner.delete_batch(pool, [row["id"] for row in batch])
            total += len(batch)
            logger.info("Archived %d messages → %s", len(batch), gcs_path)
        logger.info("Archive job complete. Total messages archived: %d", total)
    finally:
        pool.close()
        await pool.wait_closed()


async def main() -> None:
    logger.info("Starting archiver (cron: 03:00 UTC daily)")
    scheduler = AsyncIOScheduler()
    scheduler.add_job(archive_job, CronTrigger(hour=3, minute=0))
    scheduler.start()
    # Keep running until interrupted
    try:
        while True:
            await asyncio.sleep(60)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
