# gateway

Real-time backbone of the messaging system. Every browser tab holds a single persistent WebSocket connection to this service. The gateway authenticates that connection, tracks the user's presence in Redis, forwards incoming frames to Kafka, and pushes messages back down to the client by subscribing to the user's Redis inbox channel.

**Stack:** Python 3.13 · FastAPI · aiokafka · redis-py (asyncio)
**Port:** `8001`

---

## How the Pieces Fit Together

```
  Browser
    │
    │  ws://localhost:8001/ws?token=<jwt>
    │
    ▼
┌───────────────────────────────────────────────────────────────┐
│  gateway  (this service)                                      │
│                                                               │
│  ws_handler.websocket_endpoint()                             │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  on connect                                          │    │
│  │    verify_token(token)  ──────────────── 4001 close  │    │
│  │    register(redis, user_id)                          │    │
│  │    spawn heartbeat_loop()  ─────────────────────┐   │    │
│  │    spawn subscribe_loop()  ──────────────────┐  │   │    │
│  │                                              │  │   │    │
│  │  read loop (client → gateway)                │  │   │    │
│  │    receive frame                             │  │   │    │
│  │    ├─ type=message                           │  │   │    │
│  │    │    consume_token(redis)                 │  │   │    │
│  │    │    ├─ rejected → send error frame       │  │   │    │
│  │    │    └─ allowed  → produce(messages.inbound)│  │   │    │
│  │    │                  send ack frame         │  │   │    │
│  │    ├─ type=delivered → produce(messages.status)│  │   │    │
│  │    └─ type=read      → produce(messages.status)│  │   │    │
│  │                                              │  │   │    │
│  │  on disconnect                               │  │   │    │
│  │    cancel tasks ─────────────────────────────┘  │   │    │
│  │    deregister(redis, user_id)                    │   │    │
│  └──────────────────────────────────────────────────┘   │    │
│                                                          │    │
│  subscribe_loop (write loop: Redis → gateway → client) ──┘    │
│    pubsub.subscribe("user:{user_id}:inbox")                   │
│    on message → ws.send_text(payload)                         │
│                                                               │
│  heartbeat_loop ─────────────────────────────────────────────┘│
│    every 30s: SET presence:{user_id} 1 EX 60                  │
│                                                               │
└──────────────┬───────────────────┬───────────────────────────┘
               │                   │
       Redis   │           Kafka   │
               ▼                   ▼
  ┌────────────────────┐  ┌─────────────────────────────────┐
  │ presence:{user_id} │  │ messages.inbound  (key=session) │
  │   STRING  TTL 60s  │  │ messages.status   (key=session) │
  │                    │  └─────────────────────────────────┘
  │ user:{id}:inbox    │           │
  │   PUB/SUB channel  │           ▼
  │   ▲  published by  │   message-processor
  │   │  msg-processor │   (persists + fans out back to Redis)
  │                    │
  │ ratelimit:{user_id}│
  │   HASH             │
  │   tokens           │
  │   last_refill      │
  └────────────────────┘
```

---

## Component Roles

### `main.py` — App Lifecycle

Creates and tears down the two shared singletons stored on `app.state`:

| State key | Type | Created by | Used by |
|---|---|---|---|
| `app.state.redis` | `redis.asyncio.Redis` | `redis.asyncio.from_url()` | presence, rate limiter, subscriber |
| `app.state.producer` | `AIOKafkaProducer` | `create_producer()` | ws_handler |

Both are created once at startup and closed cleanly at shutdown. All WebSocket connections borrow references to these singletons — no per-connection connections are created.

---

### `ws_handler.py` — Connection Lifecycle & Frame Routing

The single WebSocket endpoint `/ws`. It does three things in sequence.

**1. Auth (before accepting any frames)**

```
token query param  →  verify_token()  →  user_id
                                     ↘  JWTError → close(4001)
```

The JWT is validated synchronously before any async work. On failure the connection is closed with code 4001 (chosen to be outside the range that proxies intercept).

**2. Concurrent tasks**

After auth, two asyncio tasks are spawned for the duration of the connection:

```
heartbeat_task = asyncio.create_task(heartbeat_loop(redis, user_id))
sub_task       = asyncio.create_task(subscribe_loop(redis, user_id, ws))
```

The main coroutine becomes the **read loop**: it awaits `ws.receive_text()` in a tight loop and routes each frame. The two background tasks run concurrently on the same event loop thread without blocking the read loop.

**3. Frame routing**

```
{type: "message"}    →  rate check  →  produce(messages.inbound)  →  ack
{type: "delivered"}  →              →  produce(messages.status)
{type: "read"}       →              →  produce(messages.status)
```

**4. Disconnect cleanup**

`WebSocketDisconnect` exits the read loop. The `finally` block cancels both background tasks and calls `deregister()` to remove the presence key from Redis.

---

### `presence.py` — Redis Presence

Tracks whether a user has a live WebSocket connection. The `message-processor` checks this before deciding whether to fan out via Redis pub/sub (online) or Kafka push notifications (offline).

| Function | Redis operation | When called |
|---|---|---|
| `register(redis, user_id)` | `SET presence:{user_id} 1 EX 60` | Immediately after auth |
| `heartbeat_loop(redis, user_id)` | `SET presence:{user_id} 1 EX 60` every 30 s | Background task while connected |
| `deregister(redis, user_id)` | `DEL presence:{user_id}` | On disconnect (finally block) |

**Why a TTL + heartbeat instead of just SET/DEL?**

A clean disconnect calls `deregister()` and removes the key immediately. But if the gateway process crashes or the container is killed, there is no disconnect event — the key would stay in Redis forever and the user would appear online. The 60-second TTL ensures a crashed connection clears itself within one minute. The heartbeat refreshes the TTL every 30 seconds, keeping the window below the TTL for any healthy connection.

```
timeline:
  t=0s   register()         SET presence:alice 1 EX 60
  t=30s  heartbeat_loop()   SET presence:alice 1 EX 60   ← resets TTL to 60 again
  t=60s  heartbeat_loop()   SET presence:alice 1 EX 60
  ...
  t=Xs   crash (no deregister)
  t=X+60s  key expires → presence:alice gone → user treated as offline
```

---

### `subscription.py` — Redis Pub/Sub → WebSocket Delivery

Bridges the Redis inbox channel to the WebSocket. Runs as a background task for the lifetime of the connection.

```python
pubsub = redis.pubsub()
await pubsub.subscribe("user:{user_id}:inbox")
async for msg in pubsub.listen():
    if msg["type"] == "message":
        await ws.send_text(msg["data"])
```

**Who publishes to the inbox?**
`message-processor`. After persisting an inbound message, it looks up all session members, checks each member's `presence:{user_id}` key, and publishes the full message payload to `user:{member_id}:inbox` for every member who is currently online.

**One subscription per connection.**
Each connected user has exactly one `pubsub` object subscribed to their inbox channel. If the same user opens a second tab (second WebSocket connection), a second subscription is created, and both receive the published payload — the browser can deduplicate by `msg_id`.

---

### `rate_limiter.py` — Token Bucket via Redis Lua

Limits how many messages a user can send per second. Runs atomically in Redis to prevent race conditions in multi-instance deployments.

**Redis key:** `ratelimit:{user_id}` (HASH with fields `tokens`, `last_refill`)

**Parameters** (configurable via env):

| Setting | Default | Meaning |
|---|---|---|
| `RATE_LIMIT_CAPACITY` | 20 | Maximum burst: a fresh bucket starts with 20 tokens |
| `RATE_LIMIT_REFILL_RATE` | 5 | Tokens added per second |

**Algorithm** (runs inside a single `EVAL` call — atomic, no race condition):

```
1. Read current tokens and last_refill timestamp from Redis hash
2. Compute elapsed = now - last_refill
3. Add elapsed * refill_rate tokens (capped at capacity)
4. If tokens >= 1: deduct 1, write back, return 1 (allowed)
   Else:           write back (with updated last_refill), return 0 (rejected)
```

**Why Lua?**
A read-then-write sequence with two separate Redis commands would have a race window: two concurrent messages from the same user could both read `tokens=1`, both decide to allow, and both deduct, going to -1. The Lua script executes as a single Redis command — no other client can interleave.

**On rejection:**
The read loop sends `{"type":"error","code":"rate_limited"}` back to the client and continues. The connection stays open; the user can retry after their bucket refills.

---

### `producer.py` — Kafka Producer

A thin wrapper around `AIOKafkaProducer`. Created once at startup, shared across all connections.

```python
await produce(producer, "messages.inbound", session_id, InboundMessage(...))
await produce(producer, "messages.status",  session_id, StatusEvent(...))
```

The **partition key is `session_id`**. Kafka guarantees that all messages for the same session land on the same partition, which means `message-processor` consumers see them in order — no out-of-order delivery within a session.

---

## Concurrency Model

Each WebSocket connection runs as a single `async def` coroutine inside uvicorn's asyncio event loop. The two background tasks (`heartbeat_loop`, `subscribe_loop`) are asyncio tasks on the same thread — not threads and not processes.

```
Event loop (single thread)
│
├── ws_handler coroutine (Alice)     ← awaits ws.receive_text()
│     ├── heartbeat_task (Alice)     ← awaits asyncio.sleep(30)
│     └── subscribe_task (Alice)     ← awaits pubsub.listen()
│
├── ws_handler coroutine (Bob)       ← awaits ws.receive_text()
│     ├── heartbeat_task (Bob)
│     └── subscribe_task (Bob)
│
└── ... (one set of 3 coroutines per connected user)
```

When any coroutine is waiting on I/O (Redis, Kafka, WebSocket), the event loop runs another coroutine. There are no blocking calls on the hot path.

---

## Message Flows

### Sending a message (client → other users)

```
1. Client sends:  {type:"message", session_id:"s1", body:"hello"}

2. ws_handler:
   consume_token(redis, alice)        → Redis Lua (atomic)
   ├─ rejected → send {type:"error", code:"rate_limited"}; stop
   └─ allowed  →
        produce(messages.inbound, key="s1", InboundMessage{...})
        send {type:"ack", msg_id:"m1", ...}   ← client marks message as "sent"

3. message-processor (separate service):
   INSERT INTO messages (session_id, id, ...) VALUES (...)
   for each member of session s1:
       if presence:{member_id} exists:
           PUBLISH user:{member_id}:inbox  <message payload JSON>
       else:
           produce(notifications.push, ...)

4. subscribe_loop (in gateway, for each online member):
   receives PUBLISH event from Redis
   ws.send_text(payload)              ← message appears in their browser
```

### Receiving a delivered/read receipt

```
1. Client B's browser auto-sends: {type:"delivered", session_id:"s1", msg_id:"m1"}

2. ws_handler:
   produce(messages.status, key="s1", StatusEvent{status:"delivered"})

3. message-processor:
   UPSERT message_statuses (session_id, msg_id, user_id, status="delivered")
   if presence:{sender_id} exists:
       PUBLISH user:{sender_id}:inbox  {type:"status", msg_id:"m1", status:"delivered"}

4. subscribe_loop (in gateway, for sender):
   ws.send_text(status payload)       ← sender sees ✓✓ tick
```

---

## File Layout

```
services/gateway/
├── main.py           — FastAPI app; Redis + Kafka producer created on startup
├── ws_handler.py     — /ws endpoint: auth, read loop, frame routing, cleanup
├── presence.py       — register / deregister / heartbeat_loop (Redis STRING TTL)
├── subscription.py   — subscribe_loop: Redis pub/sub → ws.send_text()
├── rate_limiter.py   — consume_token(): token bucket via Redis Lua EVAL
├── producer.py       — AIOKafkaProducer factory + produce() helper
├── Dockerfile
├── requirements.txt
├── requirements-test.txt
├── pytest.ini
└── tests/
    ├── conftest.py          — redis_client fixture (real Docker Redis)
    ├── test_jwt.py          — unit: sign/verify round-trip, tampered token
    ├── test_presence.py     — real Redis: register TTL, deregister, heartbeat
    ├── test_rate_limiter.py — real Redis Lua: allow, exhaust, capacity, isolation
    └── test_ws_handler.py   — mocked deps: auth rejection, ack, rate-limit error, status frames
```

---

## Redis Keys Reference

All key names are defined in `shared/redis_keys.py` — the single source of truth. Never hardcode these strings.

| Key | Type | TTL | Set by | Read by |
|---|---|---|---|---|
| `presence:{user_id}` | STRING (`1`) | 60 s | gateway (register, heartbeat) | message-processor (fanout decision) |
| `user:{user_id}:inbox` | PUB/SUB channel | — | message-processor (PUBLISH) | gateway (subscribe_loop) |
| `ratelimit:{user_id}` | HASH (`tokens`, `last_refill`) | auto | gateway (Lua script) | gateway (Lua script) |

---

## Kafka Topics Reference

| Topic | Key | Produced by | Consumed by |
|---|---|---|---|
| `messages.inbound` | `session_id` | gateway | message-processor |
| `messages.status` | `session_id` | gateway | message-processor |

Partitioning by `session_id` guarantees in-order processing per session.

---

## WebSocket Protocol

Connect:
```
ws://localhost:8001/ws?token=<jwt>
```

### Client → Gateway

| `type` | Required fields | What happens |
|---|---|---|
| `message` | `session_id`, `body` | Rate check → Kafka `messages.inbound` → ACK sent back |
| `delivered` | `session_id`, `msg_id` | Kafka `messages.status` (status=delivered) |
| `read` | `session_id`, `up_to_msg_id` | Kafka `messages.status` (status=read) |

### Gateway → Client

| `type` | Fields | When |
|---|---|---|
| `ack` | `msg_id`, `session_id`, `body`, `msg_type` | After a `message` frame is queued to Kafka |
| `message` | full message object | Forwarded from Redis `user:{user_id}:inbox` |
| `status` | `msg_id`, `status`, `user_id` | Forwarded from Redis `user:{user_id}:inbox` |
| `error` | `code: "rate_limited"` | Rate limiter rejection — connection stays open |

Auth failure: server closes with WebSocket close code **4001**.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `REDIS_URL` | `redis://redis:6379` | Redis connection. Use `redis://127.0.0.1:6379` for local dev. |
| `KAFKA_BOOTSTRAP` | `kafka:9092` | Kafka bootstrap. Use `127.0.0.1:9093` for local dev (host listener). |
| `JWT_SECRET` | `dev-secret-change-in-prod` | Must match `api`. **Change in production.** |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm. |
| `RATE_LIMIT_CAPACITY` | `20` | Token bucket max burst. |
| `RATE_LIMIT_REFILL_RATE` | `5` | Tokens refilled per second. |

> **Why port 9093 for Kafka?** Kafka exposes two listeners: `PLAINTEXT://kafka:9092` for container-to-container traffic and `PLAINTEXT_HOST://localhost:9093` for host access. `docker-compose.yml` maps both. Use `kafka:9092` in Docker; `127.0.0.1:9093` in `.env` for a local process.

---

## Running

### Option A — Docker Compose

```bash
make up
make migrate
make seed
```

Check startup:
```bash
make logs svc=gateway
# Should end with: Application startup complete.
```

Gateway is available at **ws://localhost:8001/ws**.

### Option B — Local process (infra in Docker)

```bash
make dev-infra          # starts Redis, Kafka, MySQL in Docker
cp .env.example .env    # REDIS_URL=redis://127.0.0.1:6379, KAFKA_BOOTSTRAP=127.0.0.1:9093
make venv-gateway

source services/gateway/.venv/bin/activate
uvicorn services.gateway.main:app --reload --port 8001
```

---

## Testing

Tests require Redis (and Kafka for some) to be running:

```bash
make dev-infra
make venv-gateway
source services/gateway/.venv/bin/activate
cd services/gateway && pytest -v
```

| Module | What it exercises | External deps |
|---|---|---|
| `test_jwt.py` | sign/verify, tampered token rejection | none |
| `test_presence.py` | register TTL, deregister, heartbeat | real Redis |
| `test_rate_limiter.py` | allow, exhaust, capacity, per-user isolation | real Redis (Lua) |
| `test_ws_handler.py` | frame routing, auth rejection, ack, rate-limit error, status frames | mocked |

`test_ws_handler.py` mocks all async gateway functions (`register`, `deregister`, `heartbeat_loop`, `subscribe_loop`, `produce`, `consume_token`). This isolates the frame-routing logic from external state. Presence and rate-limiter correctness are each validated in their own dedicated modules with real Redis, so nothing meaningful is lost by mocking them in the handler tests.
