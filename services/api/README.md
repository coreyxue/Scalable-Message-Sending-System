# api

REST API service for the messaging system. Handles mock SSO authentication, group management, direct-message session creation, and message history retrieval.

**Stack:** Python 3.13 · FastAPI · aiomysql · python-jose
**Port:** `8000`

---

## Responsibilities

| Concern | What it does |
|---|---|
| Mock SSO | Lists seed users for a login picker; issues JWTs — no password needed |
| Groups | Create public groups, join them, list members |
| Direct sessions | Open or retrieve a 1-on-1 DM session between two users |
| Message history | Paginated read-only view of past messages with per-message delivery statuses |

This service is **read/write for metadata** (users, sessions, group membership) but **read-only for messages**. Messages are written exclusively by `message-processor` after flowing through the gateway → Kafka pipeline. The api service only serves history.

---

## File Layout

```
services/api/
├── main.py          # FastAPI app, lifespan (MySQL pool), CORS
├── router.py        # Mounts all sub-routers under their prefixes
├── deps.py          # Shared FastAPI dependencies: get_db, get_current_user
├── auth.py          # GET /sso/users · POST /sso/login
├── groups.py        # GET/POST /groups · POST /groups/:id/join · GET /groups/:id/members
├── sessions.py      # POST /sessions/direct · GET /sessions/:id/members
├── messages.py      # GET /sessions/:id/messages
├── requirements.txt
├── requirements-test.txt
└── tests/
    ├── conftest.py       # MySQL testcontainer, pool, HTTP client fixtures
    ├── test_auth.py
    ├── test_groups.py
    ├── test_sessions.py
    └── test_messages.py
```

---

## Starting the Service

There are two ways to run the api: fully inside Docker, or as a local Python process with only the database in Docker. The local process approach gives you faster reloads during development.

### Prerequisites

- Docker (with the daemon running)
- **Rancher Desktop users**: export the socket path once so all tools find it:
  ```bash
  export DOCKER_HOST=unix://$HOME/.rd/docker.sock
  # Add to ~/.zshrc or ~/.bashrc to make it permanent
  ```

---

### Option A — Full Docker Compose (all services in Docker)

Builds and runs the api container alongside MySQL, Redis, Kafka, and all other services.

```bash
# From the repo root
make up       # build images + start all containers
make migrate  # create tables (run once, or after a make down)
make seed     # insert seed users (alice, bob, carol, dave, eve)
```

Check that the api container started cleanly:

```bash
make logs svc=api
# Should end with: "Application startup complete."
```

The api is now available at **http://localhost:8000**.

Interactive docs (Swagger UI): **http://localhost:8000/docs**

---

### Option B — Local Python process (infrastructure in Docker)

Runs MySQL, Redis, and Kafka in Docker while the api runs as a plain `uvicorn` process on your machine. Edits take effect immediately without rebuilding the image.

**Step 1 — start infrastructure**

```bash
make dev-infra   # starts mysql, redis, kafka, zookeeper and waits until mysql is healthy
```

**Step 2 — apply schema and seed data**

```bash
make migrate
make seed
```

**Step 3 — configure local environment**

pydantic-settings automatically reads `.env` from the working directory on startup. Copy the provided example:

```bash
cp .env.example .env
```

The example is pre-filled for the Docker Compose infrastructure ports (MySQL on `127.0.0.1:3307`). Edit `.env` if your setup differs. The file is gitignored.

> **Why port 3307?** `docker-compose.yml` maps `3307→3306` so the containerised MySQL doesn't clash with any locally installed MySQL instance.

**Step 4 — create the virtual environment**

```bash
make venv-api
```

This creates `services/api/.venv` with Python 3.13, installs all runtime and test dependencies, and writes a `.pth` file so that `import shared` resolves without any `PYTHONPATH` prefix.

To recreate venvs for all services at once: `make venv`.

**Step 5 — activate and run the api**

```bash
source services/api/.venv/bin/activate
uvicorn services.api.main:app --reload --port 8000
```

`--reload` watches for file changes and restarts automatically. The api is now available at **http://localhost:8000**.

To stop, press `Ctrl+C` and `deactivate`. Infrastructure keeps running until `make down`.

---

### Environment Variables

The service reads configuration from environment variables (or a `.env` file at the repo root). All have defaults that match the Docker Compose setup, so you only need to set variables when they differ.

| Variable | Default | Description |
|---|---|---|
| `MYSQL_HOST` | `mysql` | MySQL hostname. Set to `127.0.0.1` in `.env` for local dev. |
| `MYSQL_PORT` | `3306` | MySQL port. Set to `3307` in `.env` to match the Docker Compose mapping. |
| `MYSQL_USER` | `msg` | MySQL username |
| `MYSQL_PASSWORD` | `msg` | MySQL password |
| `MYSQL_DB` | `messaging` | Database name |
| `JWT_SECRET` | `dev-secret-change-in-prod` | HMAC secret for signing JWTs. **Change in production.** |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `JWT_EXPIRE_SECONDS` | `86400` | Token lifetime (24 hours) |

For Option B, `.env` is required — the defaults in `shared/config.py` point to `mysql:3306` (inside Docker), not `127.0.0.1:3307` (local dev). `cp .env.example .env` sets the correct values.

---

### Verify the Service is Working

With the api running (either option), try these requests:

```bash
# 1. List seed users
curl http://localhost:8000/sso/users | jq

# 2. Log in as alice → save the token
TOKEN=$(curl -s -X POST http://localhost:8000/sso/login \
  -H "Content-Type: application/json" \
  -d '{"user_id": "11111111-0000-0000-0000-000000000001"}' \
  | jq -r .token)

# 3. Create a group
curl -X POST http://localhost:8000/groups \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "general"}' | jq

# 4. List all groups
curl http://localhost:8000/groups \
  -H "Authorization: Bearer $TOKEN" | jq
```

---

## API Reference

All endpoints except `GET /sso/users` and `POST /sso/login` require:

```
Authorization: Bearer <jwt>
```

### Authentication

#### `GET /sso/users`
Returns all users. Used by the login picker UI. No auth required.

**Response `200`**
```json
[
  { "id": "aaaaaaaa-...", "username": "alice", "email": "alice@example.com" },
  { "id": "bbbbbbbb-...", "username": "bob",   "email": "bob@example.com"   }
]
```

---

#### `POST /sso/login`
Exchange a `user_id` for a JWT. No password — this is mock SSO.

**Request**
```json
{ "user_id": "11111111-0000-0000-0000-000000000001" }
```

**Response `200`**
```json
{
  "token":    "<jwt>",
  "user_id":  "11111111-0000-0000-0000-000000000001",
  "username": "alice"
}
```

**Errors**
| Status | Reason |
|---|---|
| `404` | `user_id` not found |
| `422` | `user_id` field missing from request body |

---

### Groups

All groups are **public** — any authenticated user can see and join any group.

#### `GET /groups`
List every group with member count.

**Response `200`**
```json
[
  {
    "id":                   "cccccccc-...",
    "name":                 "general",
    "created_by":           "aaaaaaaa-...",
    "created_by_username":  "alice",
    "member_count":         3
  }
]
```

---

#### `POST /groups`
Create a new group. The creator is automatically added as the first member.

**Request**
```json
{ "name": "general" }
```

**Response `201`**
```json
{ "id": "cccccccc-...", "name": "general" }
```

---

#### `POST /groups/:id/join`
Join a group. **Idempotent** — calling it multiple times has the same effect as calling it once.

**Response `200`**
```json
{ "session_id": "cccccccc-...", "user_id": "bbbbbbbb-..." }
```

**Errors**
| Status | Reason |
|---|---|
| `404` | Group not found |

---

#### `GET /groups/:id/members`
List all members of a group, ordered by join time.

**Response `200`**
```json
[
  { "id": "aaaaaaaa-...", "username": "alice", "email": "alice@example.com", "joined_at": "2024-01-01T00:00:00" },
  { "id": "bbbbbbbb-...", "username": "bob",   "email": "bob@example.com",   "joined_at": "2024-01-02T00:00:00" }
]
```

**Errors**
| Status | Reason |
|---|---|
| `404` | Group not found |

---

### Sessions

A *session* is the shared context for a conversation — either `direct` (1-on-1) or `group`. Groups are created via `/groups`; direct sessions are created here.

#### `POST /sessions/direct`
Open a 1-on-1 DM session with another user. If a session already exists between the two users it is returned unchanged (`"created": false`). Safe to call on every page load.

**Request**
```json
{ "other_user_id": "bbbbbbbb-0000-0000-0000-000000000002" }
```

**Response `200`**
```json
{ "session_id": "dddddddd-...", "created": true }
```

| Field | Meaning |
|---|---|
| `session_id` | Use this as the session identifier for WebSocket and history calls |
| `created` | `true` if a new session was just created; `false` if an existing one was returned |

---

#### `GET /sessions/:id/members`
List members of any session — direct or group.

**Response `200`** — same shape as `GET /groups/:id/members`.

**Errors**
| Status | Reason |
|---|---|
| `404` | Session not found |

---

### Messages

#### `GET /sessions/:id/messages`
Return message history for a session. Caller must be a member.

**Query parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| `limit` | int | `50` | Number of messages to return. Max `100`. |
| `before` | string | — | Cursor: return only messages **older** than this `msg_id`. Omit for the first page. |

**Pagination pattern**

```
First page:   GET /sessions/:id/messages?limit=50
              ← returns messages newest → oldest, e.g. [msg_50, msg_49, ..., msg_1]

Next page:    GET /sessions/:id/messages?limit=50&before=msg_1
              ← returns [msg_100, msg_99, ..., msg_51]
```

The cursor is the `id` of the **oldest message on the current page** (the last item in the returned array).

**Response `200`**
```json
[
  {
    "id":               "eeeeeeee-...",
    "sender_id":        "aaaaaaaa-...",
    "sender_username":  "alice",
    "body":             "hello!",
    "type":             "text",
    "created_at":       "2024-06-01T12:00:00.123456",
    "statuses": [
      { "user_id": "bbbbbbbb-...", "status": "read" }
    ]
  }
]
```

**Errors**
| Status | Reason |
|---|---|
| `403` | Caller is not a member of this session |
| `404` | `before` cursor message not found |

---

## Testing

Tests use [testcontainers](https://testcontainers-python.readthedocs.io/) to spin up a real MySQL 8.0 instance inside Docker — no mocks, no manual setup required. The MySQL container is separate from the one used by the application, so running tests never touches application data.

**Requires:** Docker running. Rancher Desktop users need `DOCKER_HOST` set (see above).

### Setup

Test dependencies are included in the venv created by `make venv-api`. If you haven't done that yet:

```bash
make venv-api
source services/api/.venv/bin/activate
```

### Run all tests

```bash
# venv must be active; pytest.ini sets testpaths=services/api/tests
pytest
```

### Common flags

```bash
pytest -v                               # verbose: show each test name
pytest -s                               # show log/print output
pytest -v -k "test_join_is_idempotent"  # run one test by name
pytest services/api/tests/test_auth.py  # run one module
```

---

## How the Tests Work

### Fixture hierarchy

```
mysql_container  (session-scoped)   — one Docker container for the whole run (~5 s startup)
    └── pool     (function-scoped)  — new aiomysql pool per test (cheap: container already up)
            ├── client              — unauthenticated HTTP client
            ├── alice_client        — Bearer JWT for Alice
            └── bob_client          — Bearer JWT for Bob
```

**`mysql_container`** starts a `mysql:8.0` Docker container once at the beginning of the session (takes ~5 s) and tears it down at the end. All 29 tests share this one container.

**`pool`** is function-scoped: each test gets a fresh aiomysql connection pool. This avoids the event-loop mismatch that occurs when an async object created in one loop is used in another (pytest-asyncio gives each test its own loop). Re-connecting per test is cheap because the container is already running.

On each pool creation, the fixture re-runs the migrations (idempotent — `CREATE TABLE IF NOT EXISTS`; index-creation errors are ignored) and re-inserts the two seed users (`INSERT IGNORE`).

**`alice_client` / `bob_client`** are httpx `AsyncClient` instances that talk to the FastAPI app **in-process** via `ASGITransport` — no network socket involved. The `get_db` dependency is overridden to return the test pool, so the app's startup event (which would try to connect to the Docker Compose MySQL) is never needed.

### Test isolation

Tests insert their own data with unique UUIDs generated at runtime, so they don't depend on run order. The shared MySQL container means data accumulates across tests, but no test asserts exact counts on pre-existing rows.

### What is and isn't tested

| Tested | Not tested |
|---|---|
| Every endpoint's happy path | The gateway WebSocket pipeline |
| Auth: missing header (422), invalid token (401), unknown user (404) | Kafka message delivery |
| Group idempotency (`INSERT IGNORE`) | The archiver |
| DM session idempotency (SQL self-join lookup) | Notification service |
| Cursor pagination: ordering, non-overlapping pages | |
| Member-only access enforcement (403) | |

End-to-end flow (gateway → Kafka → message-processor → history endpoint) is covered by the manual verification steps in the root `README.md`.
