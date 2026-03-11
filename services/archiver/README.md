# archiver

Nightly cron job that exports old messages from MySQL to Google Cloud Storage and then deletes them. Keeps the `messages` table lean while retaining a permanent, queryable archive.

## Responsibilities

- Runs daily at **03:00 UTC** via APScheduler
- Selects messages older than `ARCHIVE_OLDER_THAN_DAYS` (default: 100 days)
- Streams them as **NDJSON.gz** to GCS: `gs://<bucket>/YYYY/MM/DD/<run_id>.ndjson.gz`
- Writes a **manifest** to `gs://<bucket>/manifests/<run_id>.json` listing every archived message ID
- Deletes the archived rows from `messages` and `message_statuses`
- Processes in batches of 1000 rows; loops until no rows remain

## File Layout

```
archiver/
├── main.py        — entry point; sets up APScheduler cron and event loop
├── scanner.py     — yields batches of old message rows from MySQL
├── uploader.py    — gzip-compresses NDJSON and uploads to GCS; writes manifest
├── cleaner.py     — deletes archived rows from messages + message_statuses
└── requirements.txt
```

### Archive Pipeline

```
scanner.iter_old_messages()
    │  yields list[dict] (up to 1000 rows)
    ▼
uploader.upload_batch()
    │  writes NDJSON.gz + manifest to GCS
    ▼
cleaner.delete_batch()
    │  DELETE FROM message_statuses WHERE msg_id IN (...)
    │  DELETE FROM messages WHERE id IN (...)
    ▼
 loop until no rows remain
```

## GCS Object Layout

```
gs://msg-archive/
├── 2025/01/15/
│   ├── <run_id_1>.ndjson.gz    ← archived messages (NDJSON, gzip)
│   └── <run_id_2>.ndjson.gz
└── manifests/
    ├── <run_id_1>.json         ← {"run_id": "...", "archived_ids": [...]}
    └── <run_id_2>.json
```

Each NDJSON line is one message:

```json
{"session_id": "...", "id": "...", "sender_id": "...", "body": "...", "type": "text", "created_at": "2025-01-15T03:00:01.000000Z"}
```

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `MYSQL_HOST` | `mysql` | MySQL host |
| `MYSQL_PORT` | `3306` | MySQL port |
| `MYSQL_USER` | `msg` | MySQL user |
| `MYSQL_PASSWORD` | `msg` | MySQL password |
| `MYSQL_DB` | `messaging` | MySQL database |
| `GCS_BUCKET` | `msg-archive` | GCS bucket name |
| `GCS_ENDPOINT` | _(unset)_ | Override GCS endpoint (set to `http://fake-gcs:4443` in Docker Compose for local dev) |
| `ARCHIVE_OLDER_THAN_DAYS` | `100` | Archive messages older than this many days |

## Running

### Option A — Docker Compose (recommended)

```bash
make up
```

The archiver starts alongside all other containers. It will fire its first job at the next 03:00 UTC. Logs:

```bash
docker compose logs -f archiver
```

### Option B — Local process

Prerequisites: MySQL and fake-gcs (or real GCS) running.

```bash
cd /path/to/Scalable-Message-Sending-System
cp .env.example .env          # fill in MYSQL_* and GCS_ENDPOINT
make venv-archiver

source services/archiver/.venv/bin/activate
python services/archiver/main.py
```

### Triggering a Manual Run

For testing, call `archive_job()` directly from a Python shell:

```python
import asyncio
from services.archiver.main import archive_job
asyncio.run(archive_job())
```

Or temporarily change the cron trigger to `IntervalTrigger(seconds=10)` in `main.py`.

## Idempotency

The manifest written to GCS before deletion means a crashed run can be resumed:

1. On restart, check GCS manifests for the current run ID.
2. Skip message IDs already present in a manifest.
3. Continue deleting from MySQL.

The current implementation starts fresh each run (each run gets a new UUID). For production, add a startup check that reads any incomplete manifest and resumes from the last archived ID.

## Verifying in Development

The Docker Compose stack includes `fake-gcs-server` at `http://fake-gcs:4443`. After a run you can inspect archived objects:

```bash
# List GCS objects via the fake-gcs HTTP API
curl http://localhost:4443/storage/v1/b/msg-archive/o
```

Check MySQL row counts before and after:

```bash
docker compose exec mysql mysql -umsg -pmsg messaging \
  -e "SELECT COUNT(*) FROM messages WHERE created_at < NOW() - INTERVAL 100 DAY;"
```

## Production Notes

- **GCS credentials**: mount a service account key or use Workload Identity. The `google-cloud-storage` SDK picks up `GOOGLE_APPLICATION_CREDENTIALS` automatically.
- **Retention policy**: set a GCS lifecycle rule on the archive bucket for long-term cold storage (e.g. move to Nearline/Coldline after 30 days).
- **Spanner path**: if migrating to Cloud Spanner, the `DELETE` queries run unchanged — only the connection string changes.
