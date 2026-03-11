"""
Streams a batch of message rows to GCS as a gzip-compressed NDJSON file.

Output path: gs://<bucket>/YYYY/MM/DD/<run_id>.ndjson.gz
Manifest:    gs://<bucket>/manifests/<run_id>.json

The manifest lists all archived message IDs so a failed run can resume
without re-uploading or re-deleting already-processed rows.
"""
import gzip
import io
import json
import logging
import os
import uuid
from datetime import datetime, timezone

from google.cloud import storage

from shared.config import settings

logger = logging.getLogger(__name__)


def build_gcs_client() -> storage.Client:
    endpoint = os.environ.get("GCS_ENDPOINT")
    if endpoint:
        # Development: point at fake-gcs-server
        return storage.Client(
            project="dev",
            client_options={"api_endpoint": endpoint},
        )
    return storage.Client()


async def upload_batch(client: storage.Client, batch: list[dict]) -> tuple[str, str]:
    """
    Upload one batch to GCS.
    Returns (run_id, gcs_path).
    """
    run_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    date_prefix = now.strftime("%Y/%m/%d")
    blob_name = f"{date_prefix}/{run_id}.ndjson.gz"

    # Build gzip NDJSON in memory
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        for row in batch:
            gz.write((json.dumps(row) + "\n").encode())
    buf.seek(0)

    bucket = client.bucket(settings.gcs_bucket)

    # Ensure bucket exists in dev (fake-gcs-server)
    try:
        if not bucket.exists():
            client.create_bucket(bucket)
    except Exception:
        pass

    blob = bucket.blob(blob_name)
    blob.upload_from_file(buf, content_type="application/gzip")

    # Write manifest
    manifest = {"run_id": run_id, "archived_ids": [r["id"] for r in batch]}
    manifest_blob = bucket.blob(f"manifests/{run_id}.json")
    manifest_blob.upload_from_string(json.dumps(manifest), content_type="application/json")

    gcs_path = f"gs://{settings.gcs_bucket}/{blob_name}"
    logger.info("Uploaded %s (%d rows)", gcs_path, len(batch))
    return run_id, gcs_path
