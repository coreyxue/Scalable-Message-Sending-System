# Scalable Message Sending System

An open-source messaging system demonstrating real-world system design: 1-to-1 and group chat with message status (sent/delivered/read). Readability is the top priority — every service is small, focused, and heavily commented.

**Stack:** Python 3.13 · FastAPI · aiokafka · aiomysql · redis-py · React/TypeScript

---

## Architecture

```
  Browser (React + Tailwind + shadcn/ui)
  ┌────────────────────────────────────────────────────────────────────┐
  │  /login        Mock SSO — click a seed user → JWT in localStorage  │
  │  /groups       Browse + join public groups; New DM button          │
  │  /groups/:id   Group chat                                          │
  │  /dm/:userId   1-on-1 direct message                               │
  └──────────────────┬────────────────────┬───────────────────────────┘
                     │ REST (HTTP)         │ WebSocket
                     ▼                     ▼
          ┌──────────────────┐   ┌──────────────────────────────────────┐
          │       api        │   │              gateway                 │
          │  :8000  FastAPI  │   │  :8001  FastAPI WebSocket            │
          │                  │   │                                      │
          │  POST /sso/login │   │  ws://.../ws?token=<jwt>             │
          │  GET  /groups    │   │                                      │
          │  POST /groups    │   │  on connect:                         │
          │  POST /groups/   │   │    verify JWT → user_id              │
          │       :id/join   │   │    SET presence:{id} 1 EX 60         │
          │  POST /sessions/ │   │    spawn heartbeat (30s refresh)     │
          │       direct     │   │    spawn subscribe_loop              │
          │  GET  /sessions/ │   │      SUBSCRIBE user:{id}:inbox       │
          │       :id/msgs   │   │                                      │
          └──────────────────┘   │  read loop (client → gateway):       │
                 │               │    type=message                      │
                 │ aiomysql      │      Lua rate check (token bucket)   │
                 ▼               │      produce → messages.inbound      │
               MySQL             │      send ack                        │
                                 │    type=delivered / read             │
                                 │      produce → messages.status       │
                                 │                                      │
                                 │  write loop (Redis → client):        │
                                 │    pubsub listens on user:{id}:inbox │
                                 │    → ws.send_text(payload)           │
                                 └─────────────┬────────────────────────┘
                                               │
                                Kafka (key=session_id)
                                messages.inbound / messages.status
                                               │
                                               ▼
                                 ┌─────────────────────────────────────┐
                                 │         message-processor           │
                                 │                                      │
                                 │  messages.inbound:                   │
                                 │    INSERT IGNORE messages            │
                                 │    get_session_members()             │
                                 │    for each member (concurrent):     │
                                 │      EXISTS presence:{member_id}?    │
                                 │      ├─ yes → PUBLISH inbox   ───────┼──► gateway → browser
                                 │      └─ no  → produce push   ───┐   │
                                 │                                  │   │
                                 │  messages.status:                │   │
                                 │    UPSERT message_statuses       │   │
                                 │    EXISTS presence:{sender_id}?  │   │
                                 │    └─ yes → PUBLISH sender inbox─┼───┼──► gateway → browser
                                 └──────────────────────────────────┼───┘
                                               │                    │
                                             MySQL              Kafka (key=user_id)
                                                             notifications.push
                                                                    │
                                                                    ▼
                                                 ┌──────────────────────────────┐
                                                 │     notification-service     │
                                                 │  stub: logs push payload     │
                                                 │  → replace with APNs / FCM   │
                                                 └──────────────────────────────┘

  MySQL ◄──────────────── archiver (daily cron 03:00 UTC)
    │   SELECT aged > 100d         │
    │                              ▼
    │                    gs://msg-archive/YYYY/MM/DD/
    │                    NDJSON.gz + manifest
    ▼
  DELETE archived rows
```

---

## Services

| Service | Port | Responsibility | README |
|---|---|---|---|
| `api` | 8000 | Mock SSO, session CRUD, message history | [services/api/README.md](services/api/README.md) |
| `gateway` | 8001 | WebSocket connections, presence, rate limiting, Kafka producer | [services/gateway/README.md](services/gateway/README.md) |
| `message-processor` | — | Kafka consumer, MySQL writes, online/offline fanout | [services/message-processor/README.md](services/message-processor/README.md) |
| `notification-service` | — | Kafka consumer, push notification stub | [services/notification-service/README.md](services/notification-service/README.md) |
| `archiver` | — | Nightly cron: export old messages to GCS, delete from MySQL | [services/archiver/README.md](services/archiver/README.md) |
| `web` | 3000 | React UI: login, group chat, 1-on-1 DM | — |

---

## Quick Start

**Prerequisites:** Docker (running). Rancher Desktop users: set `DOCKER_HOST=unix://$HOME/.rd/docker.sock`.

```bash
bash dev.sh          # build images, start all containers, run migrations
bash dev.sh --seed   # also insert seed users (alice, bob, carol, dave, eve)
```

Open **http://localhost:3000** — the login picker lists seed users. Open two tabs, log in as different users, and send messages.

### dev.sh flags

| Flag | Effect |
|---|---|
| `--seed` | Insert seed users after migrations |
| `--foreground` | Stream all container logs instead of detaching |
| `--rebuild` | (default) Force rebuild of all Docker images |

The script: checks prerequisites → copies `.env.example` to `.env` if missing → builds and starts all containers → waits for MySQL / Redis / Kafka health checks → runs migrations → prints service URLs.

```
Web UI      http://localhost:3000
REST API    http://localhost:8000
WS Gateway  ws://localhost:8001
MySQL       localhost:3307  (msg / msg)
Redis       localhost:6379
Kafka       localhost:9093
Fake GCS    http://localhost:4443
```

To stop everything:

```bash
docker compose down
```

---

## Message Flows

### Sending a message (1-to-1 and group)

```
1. Browser sends WS frame:
     {type:"message", session_id:"s1", body:"hello"}

2. gateway:
     token bucket check (Redis Lua, atomic)
     ├─ rejected → {type:"error", code:"rate_limited"}; drop
     └─ allowed  →
          produce → Kafka messages.inbound (key=s1)
          send back → {type:"ack", msg_id:"m1", ...}

3. message-processor:
     INSERT IGNORE messages (idempotent)
     SELECT user_id FROM session_members WHERE session_id='s1'
     for each member (asyncio.gather, concurrent):
       EXISTS presence:{member_id}?
       ├─ online  → PUBLISH user:{member_id}:inbox  <payload>
       └─ offline → produce notifications.push

4. gateway (for each online member):
     subscribe_loop receives PUBLISH
     → ws.send_text(payload)  ← message appears in their browser
```

### Delivery receipt flow

```
5. Recipient's browser auto-sends:
     {type:"delivered", session_id:"s1", msg_id:"m1"}

6. gateway:
     produce → Kafka messages.status (key=s1)

7. message-processor:
     UPSERT message_statuses (session_id, msg_id, user_id, "delivered")
     SELECT sender_id FROM messages WHERE id='m1'
     EXISTS presence:{sender_id}?
     └─ online → PUBLISH user:{sender_id}:inbox
          {type:"status", msg_id:"m1", status:"delivered"}

8. gateway (sender's connection):
     subscribe_loop forwards → ws.send_text
     → sender's UI updates to ✓✓
```

### Offline recovery

On reconnect the browser loads message history from the REST API:

```
GET /sessions/:id/messages?limit=50&before=<oldest_msg_id>
```

Cursor-based pagination using compound cursor `(created_at, id)` to handle messages with identical microsecond timestamps.

---

## Shared Package (`shared/`)

All Python services import from `shared/`. Never duplicated across services.

| File | What it provides |
|---|---|
| `config.py` | `Settings` (pydantic-settings) — all env vars in one place with defaults |
| `redis_keys.py` | Single source of truth for all Redis key/channel name builders |
| `jwt.py` | `sign_token(user_id)` / `verify_token(token)` |
| `events.py` | Kafka event dataclasses: `InboundMessage`, `StatusEvent`, `PushNotification` |
| `db.py` | `create_pool()` — aiomysql connection pool factory |

The `shared/` directory is added to each venv's `sys.path` via a `.pth` file written by `make venv-<service>`. No install step needed.

---

## Infrastructure

| Component | Image | Host port | Purpose |
|---|---|---|---|
| MySQL 8.0 | `mysql:8.0` | 3307 | Primary data store |
| Redis 7 | `redis:7-alpine` | 6379 | Presence, pub/sub inbox, rate limit state |
| Kafka | `confluentinc/cp-kafka:7.6.0` | 9092 (internal), 9093 (host) | Async message passing between services |
| Zookeeper | `confluentinc/cp-zookeeper:7.6.0` | — | Kafka coordination |
| fake-gcs | `fsouza/fake-gcs-server:1.47` | 4443 | GCS emulator for archiver dev |

MySQL is mapped to **3307** on the host to avoid clashing with any local MySQL install. Kafka exposes two listeners: `kafka:9092` for container-to-container traffic and `localhost:9093` for host access — set `KAFKA_BOOTSTRAP=127.0.0.1:9093` in `.env` when running a service locally.

---

## MySQL Schema

```sql
-- All tables use CHAR(36) UUIDs as primary keys.
-- session_id leads every child table PK so messages/statuses co-locate
-- with their session on the same shard (Cloud Spanner INTERLEAVE path).

CREATE TABLE users (
    id         CHAR(36)     PRIMARY KEY,
    username   VARCHAR(64)  NOT NULL UNIQUE,
    email      VARCHAR(255) NOT NULL UNIQUE,
    created_at DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
);

CREATE TABLE sessions (
    id         CHAR(36) PRIMARY KEY,
    type       ENUM('direct','group') NOT NULL,
    name       VARCHAR(128),                         -- NULL for direct sessions
    created_by CHAR(36) NOT NULL REFERENCES users(id),
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
);

CREATE TABLE session_members (
    session_id CHAR(36) NOT NULL REFERENCES sessions(id),
    user_id    CHAR(36) NOT NULL REFERENCES users(id),
    joined_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (session_id, user_id)
);
CREATE INDEX idx_session_members_user ON session_members(user_id);

CREATE TABLE messages (
    session_id CHAR(36) NOT NULL REFERENCES sessions(id),
    id         CHAR(36) NOT NULL,
    sender_id  CHAR(36) NOT NULL REFERENCES users(id),
    body       TEXT     NOT NULL,
    type       ENUM('text','image','file') NOT NULL DEFAULT 'text',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (session_id, id)           -- session_id first: shard co-location
);
CREATE INDEX idx_messages_session_time ON messages(session_id, created_at DESC);

CREATE TABLE message_statuses (
    session_id CHAR(36) NOT NULL,
    msg_id     CHAR(36) NOT NULL,
    user_id    CHAR(36) NOT NULL REFERENCES users(id),
    status     ENUM('sent','delivered','read') NOT NULL DEFAULT 'sent',
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (session_id, msg_id, user_id)
);
```

---

## Kafka Topics

| Topic | Key | Partitions | Producer | Consumer |
|---|---|---|---|---|
| `messages.inbound` | `session_id` | 16 | gateway | message-processor |
| `messages.status` | `session_id` | 16 | gateway | message-processor |
| `notifications.push` | `user_id` | 8 | message-processor | notification-service |

Keying by `session_id` guarantees all events for a session land on the same partition — message-processor sees them in order. `notifications.push` keys by `user_id` so a single recipient's pushes are ordered.

---

## Redis Keys

All key names are defined in `shared/redis_keys.py` — the single source of truth.

| Key | Type | TTL | Written by | Read by |
|---|---|---|---|---|
| `presence:{user_id}` | STRING (`1`) | 60s | gateway (register + heartbeat every 30s) | message-processor (fanout decision) |
| `user:{user_id}:inbox` | PUB/SUB channel | — | message-processor (`PUBLISH`) | gateway (`SUBSCRIBE`) |
| `ratelimit:{user_id}` | HASH (`tokens`, `last_refill`) | auto | gateway (Lua `EVAL`) | gateway (Lua `EVAL`) |

The presence TTL + 30-second heartbeat means a crashed gateway clears its presence entry within 60 seconds, so offline fanout resumes correctly without a clean disconnect.

---

## Rate Limiting

Token bucket per user, implemented as an atomic Redis Lua script (single `EVAL` call — no race condition between read and write).

- **Capacity**: 20 tokens (max burst)
- **Refill**: 5 tokens/second
- **On rejection**: `{type:"error", code:"rate_limited"}` sent to client; connection stays open

Configurable via `RATE_LIMIT_CAPACITY` and `RATE_LIMIT_REFILL_RATE` env vars.

---

## Archive Pipeline

The `archiver` runs a cron job at **03:00 UTC daily**:

```
1. SELECT messages WHERE created_at < NOW() - INTERVAL 100 DAY  (batches of 1000)
2. Write NDJSON.gz → gs://msg-archive/YYYY/MM/DD/<run_id>.ndjson.gz
3. Write manifest  → gs://msg-archive/manifests/<run_id>.json  (lists archived IDs)
4. DELETE FROM message_statuses WHERE msg_id IN (...)
   DELETE FROM messages WHERE id IN (...)
5. Repeat until no rows remain
```

The manifest makes runs idempotent: a restart can skip IDs already archived.

---

## Development Workflow

### All services in Docker

```bash
bash dev.sh --seed                  # one-shot: build, start, migrate, seed
docker compose logs -f <service>    # tail logs for one service
docker compose ps                   # check status
docker compose down                 # stop everything
```

Alternatively, using Make directly:

```bash
make up
make migrate
make seed
make logs svc=<service>
```

### Single service locally (faster iteration)

```bash
make dev-infra            # MySQL + Redis + Kafka in Docker
make migrate && make seed
cp .env.example .env      # pre-filled for host-accessible ports
make venv-<service>       # creates .venv, installs deps, writes .pth

source services/<service>/.venv/bin/activate
# api:
uvicorn services.api.main:app --reload --port 8000
# gateway:
uvicorn services.gateway.main:app --reload --port 8001
# message-processor:
python services/message-processor/main.py
```

---

## Testing

Each service has its own venv and test suite. Start infra first:

```bash
make dev-infra && make migrate && make seed
```

| Service | Command | External deps |
|---|---|---|
| `api` | `make venv-api && source services/api/.venv/bin/activate && pytest services/api/tests/ -v` | Testcontainers (spins up own MySQL) |
| `gateway` | `make venv-gateway && source services/gateway/.venv/bin/activate && cd services/gateway && pytest -v` | Running Docker Redis |
| `message-processor` | `make venv-message-processor && source services/message-processor/.venv/bin/activate && cd services/message-processor && pytest -v` | Running Docker MySQL + Redis |

See each service's README for fixture design, what's mocked vs real, and how to run individual test modules.

---

## Monitoring

### Kafka

```bash
# Watch events arrive in real time (inside container → port 9092)
docker compose exec kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic messages.inbound --from-beginning

# Other topics: messages.status   notifications.push

# List all topics
docker compose exec kafka kafka-topics \
  --bootstrap-server localhost:9092 --list

# Check consumer group lag
docker compose exec kafka kafka-consumer-groups \
  --bootstrap-server localhost:9092 \
  --describe --group message-processor
```

> From your host shell (e.g. `kcat`), use `localhost:9093`.

### Redis

```bash
# Watch all commands in real time
docker compose exec redis redis-cli monitor

# Inspect specific keys
docker compose exec redis redis-cli get   presence:<user_id>
docker compose exec redis redis-cli hgetall ratelimit:<user_id>
```

### MySQL

```bash
docker compose exec mysql mysql -umsg -pmsg messaging \
  -e "SELECT COUNT(*) FROM messages;"
```

---

## Production Notes

- **Sharding**: schema is designed for Cloud Spanner (`INTERLEAVE IN PARENT` on `session_id`). No application code changes — DDL only.
- **Push notifications**: swap `notification-service/sender.py` for real APNs/FCM/Web Push calls. No other changes needed.
- **Auth**: replace mock SSO in `api/auth.py` with your identity provider (OAuth2/OIDC).
- **GCS credentials**: mount a service account key or use Workload Identity; the `google-cloud-storage` SDK picks up `GOOGLE_APPLICATION_CREDENTIALS` automatically.
- **Rate limits**: tune `RATE_LIMIT_CAPACITY` and `RATE_LIMIT_REFILL_RATE` per deployment.
- **Multiple gateway instances**: presence keys and pub/sub channels are per-user in Redis, so multiple gateway replicas work without coordination — each holds its own set of connections.
