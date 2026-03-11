# message-processor

The critical bridge between the gateway and the rest of the system. A pure Kafka consumer — no HTTP, no WebSocket. It picks up every inbound message and status event produced by the gateway, writes them to MySQL, then decides how to deliver the payload to each recipient: instantly via Redis pub/sub if they are online, or via a Kafka push notification event if they are not.

**Stack:** Python 3.13 · aiokafka · aiomysql · redis-py (asyncio)

---

## How the Pieces Fit Together

```
  Kafka
  ┌─────────────────────────────────────────────────────────────────┐
  │  messages.inbound  (key=session_id)                             │
  │  messages.status   (key=session_id)                             │
  └──────────────────────┬──────────────────────────────────────────┘
                         │ consumer.run_consumer()
                         │ routes by msg.topic
                         │
          ┌──────────────┴──────────────┐
          │                             │
          ▼                             ▼
 handler_message                handler_status
 handle_message()               handle_status()
          │                             │
          │                             ├─ store.upsert_status()
          ├─ store.insert_message()     │    INSERT ... ON DUPLICATE KEY UPDATE
          │    INSERT IGNORE            │
          │                             ├─ store.get_message_sender()
          ├─ store.get_username()       │    SELECT sender_id FROM messages
          │    SELECT username          │
          │                             └─ presence check + notify sender
          ├─ store.get_session_members()    redis.exists(presence:{sender_id})
          │    SELECT user_id               ├─ online  → PUBLISH user:{id}:inbox
          │                                 └─ offline → no-op (sender not reachable)
          └─ fanout.fanout_to_recipients()
               for each member (concurrent):
               redis.exists(presence:{member_id})
               ├─ online  → PUBLISH user:{member_id}:inbox  ──► gateway subscribe_loop
               └─ offline → produce(notifications.push)     ──► notification-service


  MySQL                              Redis
  ┌────────────────────┐             ┌────────────────────────────┐
  │ messages           │             │ presence:{user_id}          │
  │   INSERT IGNORE    │             │   STRING  TTL 60s           │
  │   (idempotent)     │             │   checked before every      │
  │                    │             │   PUBLISH decision          │
  │ message_statuses   │             │                             │
  │   ON DUPLICATE KEY │             │ user:{user_id}:inbox        │
  │   UPDATE           │             │   PUB/SUB channel           │
  │   (upsert)         │             │   PUBLISH delivers to       │
  └────────────────────┘             │   gateway's subscribe_loop  │
                                     └────────────────────────────┘
```

---

## Component Roles

### `main.py` — Lifecycle

Creates all four shared resources and wires them together, then shuts them down cleanly:

```
startup:
  db_pool    ← create_pool()          aiomysql connection pool
  redis      ← from_url(redis_url)    asyncio Redis client
  producer   ← create_producer()      AIOKafkaProducer (for notifications.push)
  consumer   ← create_consumer()      AIOKafkaConsumer (messages.inbound + messages.status)

run:
  run_consumer(consumer, db_pool, redis, producer)   ← blocks until interrupted

shutdown (finally):
  consumer.stop()
  producer.stop()
  redis.aclose()
  db_pool.close() + wait_closed()
```

All four resources are passed down to handlers as arguments. No globals — every function receives exactly what it needs.

---

### `consumer.py` — Kafka Consumer Loop

Subscribes to two topics and routes each record to the right handler:

```python
consumer = AIOKafkaConsumer(
    "messages.inbound", "messages.status",
    group_id="message-processor",
    ...
)

async for msg in consumer:
    if msg.topic == "messages.inbound":
        await handle_message(msg.value, db_pool, redis, producer)
    elif msg.topic == "messages.status":
        await handle_status(msg.value, db_pool, redis)
```

**Consumer group:** `message-processor`. Kafka tracks the committed offset per group, so if this service restarts it resumes from where it left off — no messages are lost or double-processed (see idempotency notes in `store.py` below).

**Partition key:** both topics are keyed by `session_id`. All events for the same session land on the same partition, so within a session events are always processed in the order they were produced.

**Error handling:** exceptions inside a handler are caught and logged; the consumer loop continues. A single bad message does not halt the service.

---

### `handler_message.py` — Inbound Message Handler

Coordinates the full pipeline for a new message:

```
1. store.insert_message()      persist to MySQL
   store.get_username()        resolve sender display name
   (both run concurrently via asyncio.gather)

2. store.get_session_members() get all user IDs in this session

3. Build the delivery payload JSON
   {type:"message", id, session_id, sender_id, sender_username,
    body, msg_type, created_at, statuses:[]}

4. fanout.fanout_to_recipients()   deliver to every member
```

**Why fetch `created_at` from MySQL rather than using the event timestamp?**
The `created_at` column is set by MySQL's `DEFAULT CURRENT_TIMESTAMP(6)` — the database clock, not the producing service's clock. This avoids clock-skew issues if multiple gateway instances run on different machines.

---

### `handler_status.py` — Status Event Handler

Handles `delivered` and `read` receipts:

```
1. store.upsert_status()         write to message_statuses
   (INSERT ... ON DUPLICATE KEY UPDATE — idempotent, handles re-delivery)

2. store.get_message_sender()    look up who sent the original message

3. If sender is online:
     publish {type:"status", session_id, msg_id, user_id, status}
     to user:{sender_id}:inbox
   — this is what drives the ✓ / ✓✓ delivery ticks in the sender's UI
```

**Why check presence before publishing to the sender?**
`redis.publish()` on a channel with no subscribers is a no-op in Redis — it does not fail. The check is not for correctness, it's for observability: skipping the publish when the sender is offline avoids noisy Redis traffic and makes logs cleaner.

---

### `fanout.py` — Presence Check + Delivery Decision

The core routing logic. Called once per message with the full list of session members.

```python
async def deliver_one(user_id: str) -> None:
    is_online = await redis.exists(presence_key(user_id))
    if is_online:
        await redis.publish(inbox_channel(user_id), payload)
    else:
        push = PushNotification(recipient_id=user_id, preview=msg.body[:100], ...)
        await produce(producer, "notifications.push", user_id, push)

await asyncio.gather(*[deliver_one(uid) for uid in recipient_ids])
```

**Concurrent delivery with `asyncio.gather`.**
All members are fanned out concurrently — not sequentially. For a group of 100 members, the Redis presence checks and publishes all happen in parallel on the same event loop, making the latency proportional to the slowest single operation rather than the sum.

**The two delivery paths:**

| Recipient state | How detected | Delivery mechanism |
|---|---|---|
| Online | `redis.exists("presence:{user_id}")` returns 1 | `redis.publish("user:{user_id}:inbox", payload)` → gateway's `subscribe_loop` forwards to WebSocket |
| Offline | `redis.exists(...)` returns 0 | `produce("notifications.push", user_id, PushNotification{...})` → notification-service |

**Preview truncation.** The `PushNotification.preview` field is `msg.body[:100]` — just enough text for a notification banner, not the full body.

---

### `store.py` — MySQL Operations

All database access lives here. No ORM — plain SQL via aiomysql.

#### `insert_message(pool, event) → str`

```sql
INSERT IGNORE INTO messages (session_id, id, sender_id, body, type)
VALUES (%s, %s, %s, %s, %s)
```

`INSERT IGNORE` makes this idempotent. If the gateway retries a produce and the same `msg_id` arrives twice, the second insert is silently dropped. After the insert, the function fetches and returns the DB-assigned `created_at` timestamp — this is what appears in the delivery payload and history API.

#### `upsert_status(pool, event)`

```sql
INSERT INTO message_statuses (session_id, msg_id, user_id, status)
VALUES (%s, %s, %s, %s)
ON DUPLICATE KEY UPDATE status = VALUES(status), updated_at = CURRENT_TIMESTAMP(6)
```

Status values are ordered: `sent → delivered → read`. The upsert does not enforce this ordering — a `delivered` event arriving after `read` (e.g. due to Kafka re-delivery) would overwrite `read` with `delivered`. In practice, Kafka at-least-once delivery and the `(session_id, msg_id, user_id)` primary key make this extremely rare, and the status tick in the UI is best-effort.

#### `get_session_members(pool, session_id) → list[str]`

```sql
SELECT user_id FROM session_members WHERE session_id = %s
```

Returns all members, including the sender. `fanout_to_recipients` sends to all of them — the sender receives their own message back, which is how the UI confirms that the message was persisted (and can display it from the server rather than the local optimistic copy).

#### `get_username(pool, user_id) → str | None`

Resolved concurrently with `insert_message` in `handle_message`. The username is embedded in the delivery payload so recipients don't need to make a separate API call to look up the sender's name.

#### `get_message_sender(pool, session_id, msg_id) → str | None`

Used by `handle_status` to find who to notify about a receipt. Returns `None` if the message doesn't exist (e.g. already archived), which `handle_status` treats as a no-op.

---

### `producer.py` — Kafka Producer

Thin wrapper around `AIOKafkaProducer`. Used only to produce `PushNotification` events to `notifications.push`.

```python
await produce(producer, "notifications.push", user_id, push_event)
```

The partition key is `user_id` — all push notifications for the same user land on the same partition, preserving delivery order for a given recipient.

---

## Kafka Topics

| Topic | Direction | Key | Event type |
|---|---|---|---|
| `messages.inbound` | Consumed | `session_id` | `InboundMessage` |
| `messages.status` | Consumed | `session_id` | `StatusEvent` |
| `notifications.push` | Produced | `user_id` | `PushNotification` |

Event schemas are defined in `shared/events.py`.

---

## Redis Keys

| Key | Operation | Purpose |
|---|---|---|
| `presence:{user_id}` | `EXISTS` (read-only) | Decide online vs offline delivery path |
| `user:{user_id}:inbox` | `PUBLISH` | Deliver message/status payload to a connected gateway |

This service **only reads** presence keys — it never writes them. The gateway owns presence.

---

## MySQL Tables

| Table | Operation | Notes |
|---|---|---|
| `messages` | `INSERT IGNORE` | Idempotent; `created_at` set by DB clock |
| `message_statuses` | `INSERT ... ON DUPLICATE KEY UPDATE` | Upsert; PK is `(session_id, msg_id, user_id)` |
| `session_members` | `SELECT` | Fanout recipient list |
| `users` | `SELECT` | Resolve sender username |

---

## End-to-End Message Flow

### Alice sends "hello" to Bob in session `s1`

```
Gateway produces:
  topic=messages.inbound  key=s1
  {"msg_id":"m1","session_id":"s1","sender_id":"alice","body":"hello","type":"text"}

message-processor receives the record:
  consumer.run_consumer() → handle_message()

  ┌── asyncio.gather ───────────────────────────────────────────────┐
  │  store.insert_message()   INSERT IGNORE messages               │
  │    → returns created_at = "2025-01-15T10:00:00.123456"         │
  │  store.get_username()     SELECT username WHERE id='alice'      │
  │    → returns "alice"                                            │
  └─────────────────────────────────────────────────────────────────┘

  store.get_session_members("s1")
    → ["alice", "bob"]

  payload = {"type":"message","id":"m1","sender_id":"alice",
             "sender_username":"alice","body":"hello",...}

  fanout.fanout_to_recipients(["alice","bob"], payload)
  ┌── asyncio.gather ───────────────────────────────────────────────┐
  │  deliver_one("alice"):                                          │
  │    redis.exists("presence:alice") → 1 (online)                 │
  │    redis.publish("user:alice:inbox", payload)                   │
  │      → alice's gateway subscribe_loop forwards to her WS       │
  │                                                                 │
  │  deliver_one("bob"):                                            │
  │    redis.exists("presence:bob")  → 0 (offline)                 │
  │    produce("notifications.push", key="bob", PushNotification{  │
  │      recipient_id="bob", preview="hello", ...})                 │
  │      → notification-service logs the push payload              │
  └─────────────────────────────────────────────────────────────────┘
```

### Bob comes online, receives the message, sends a delivered receipt

```
Gateway produces:
  topic=messages.status  key=s1
  {"session_id":"s1","msg_id":"m1","user_id":"bob","status":"delivered"}

message-processor receives the record:
  consumer.run_consumer() → handle_status()

  store.upsert_status()
    INSERT INTO message_statuses (s1, m1, bob, "delivered")
    ON DUPLICATE KEY UPDATE status="delivered"

  store.get_message_sender("s1", "m1")
    SELECT sender_id FROM messages WHERE session_id='s1' AND id='m1'
    → "alice"

  redis.exists("presence:alice") → 1 (alice is online)
  redis.publish("user:alice:inbox",
    {"type":"status","session_id":"s1","msg_id":"m1",
     "user_id":"bob","status":"delivered"})
    → alice's gateway subscribe_loop forwards to her WS
    → alice's UI updates message m1 to show ✓✓
```

---

## File Layout

```
services/message-processor/
├── main.py              — lifecycle: create pool/redis/producer/consumer; graceful shutdown
├── consumer.py          — AIOKafkaConsumer on messages.inbound + messages.status; routes by topic
├── handler_message.py   — messages.inbound → store.insert + fanout
├── handler_status.py    — messages.status → store.upsert + notify sender
├── fanout.py            — presence check per member; concurrent asyncio.gather delivery
├── store.py             — all MySQL reads/writes (insert_message, upsert_status, get_*)
├── producer.py          — AIOKafkaProducer factory + produce() helper
├── Dockerfile
├── requirements.txt
├── requirements-test.txt
├── pytest.ini
└── tests/
    ├── conftest.py              — db_pool, redis_client, seeded_session fixtures
    ├── test_store.py            — integration: real MySQL
    ├── test_fanout.py           — integration: real Redis; Kafka produce patched
    ├── test_handler_message.py  — unit: store + fanout mocked
    └── test_handler_status.py   — unit: store + redis mocked
```

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `MYSQL_HOST` | `mysql` | MySQL host. Set to `127.0.0.1` for local dev. |
| `MYSQL_PORT` | `3306` | MySQL port |
| `MYSQL_USER` | `msg` | MySQL user |
| `MYSQL_PASSWORD` | `msg` | MySQL password |
| `MYSQL_DB` | `messaging` | MySQL database |
| `REDIS_URL` | `redis://redis:6379` | Redis connection. Use `redis://127.0.0.1:6379` for local dev. |
| `KAFKA_BOOTSTRAP` | `kafka:9092` | Kafka bootstrap. Use `127.0.0.1:9093` for local dev (host listener). |

---

## Running

### Option A — Docker Compose

```bash
make up
make migrate
make seed
make logs svc=message-processor
# Should show: Starting message-processor
```

### Option B — Local process (infra in Docker)

```bash
make dev-infra
make migrate
make seed
cp .env.example .env   # MYSQL_HOST=127.0.0.1, REDIS_URL=redis://127.0.0.1:6379, KAFKA_BOOTSTRAP=127.0.0.1:9093
make venv-message-processor

source services/message-processor/.venv/bin/activate
python services/message-processor/main.py
```

---

## Testing

Unit tests run with no external dependencies. Integration tests require the Docker infrastructure.

```bash
make dev-infra && make migrate && make seed
make venv-message-processor
source services/message-processor/.venv/bin/activate
cd services/message-processor && pytest -v
```

### Unit tests only (no infra needed)

```bash
pytest tests/test_handler_message.py tests/test_handler_status.py
```

### What each module tests

| Module | Infrastructure | What it exercises |
|---|---|---|
| `test_store.py` | real MySQL | `INSERT IGNORE` idempotency, upsert, `get_session_members`, `get_message_sender` |
| `test_fanout.py` | real Redis; Kafka mocked | online path (PUBLISH arrives at subscriber); offline path (produce called with correct topic/key) |
| `test_handler_message.py` | none (all mocked) | routing: store + fanout called with correct args |
| `test_handler_status.py` | none (all mocked) | upsert called; sender notified when online; no-op when sender not found |

`test_store.py` and `test_fanout.py` use real infrastructure because mocking would only confirm call signatures — not that the SQL is correct or that pub/sub actually delivers. `test_handler_*` mock everything because the logic under test is pure coordination; the correctness of the called functions is verified in their own modules.
