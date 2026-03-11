# notification-service

Consumes the `notifications.push` Kafka topic and delivers push notifications to offline users. The current implementation is a **stub** — it logs each payload instead of calling a real push provider. Swap out `sender.py` to integrate APNs, FCM, or Web Push.

## Responsibilities

- Subscribe to `notifications.push` (produced by `message-processor` when a recipient is offline)
- For each event, call `sender.send()` with the push payload
- Structured logging makes it easy to verify delivery in development

## File Layout

```
notification-service/
├── main.py       — entry point; wires consumer and runs the event loop
├── consumer.py   — aiokafka consumer loop for notifications.push
├── sender.py     — stub push sender; replace with APNs/FCM/Web Push
└── requirements.txt
```

## Kafka Topic

| Topic | Key | Consumed by |
|---|---|---|
| `notifications.push` | `user_id` | notification-service |

### Payload shape (`shared.events.PushNotification`)

```json
{
  "recipient_id": "<user_id>",
  "session_id":   "<session_id>",
  "msg_id":       "<msg_id>",
  "sender_id":    "<user_id>",
  "preview":      "Hey, are you around?"
}
```

`preview` is a truncated version of the message body suitable for a notification banner.

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `KAFKA_BOOTSTRAP` | `kafka:9092` | Kafka broker address |

No MySQL or Redis connection — this service only needs Kafka.

## Running

### Option A — Docker Compose (recommended)

```bash
# From the repo root
make up
```

The service starts automatically with all other containers. Check its logs:

```bash
docker compose logs -f notification-service
```

### Option B — Local process

Prerequisites: Kafka running (e.g. via `make dev-infra`).

```bash
cd /path/to/Scalable-Message-Sending-System
cp .env.example .env          # set KAFKA_BOOTSTRAP=127.0.0.1:9093
make venv-notification-service

source services/notification-service/.venv/bin/activate
python services/notification-service/main.py
```

## Verifying in Development

Send a message from a user who is **not** connected via WebSocket. The `message-processor` will produce to `notifications.push` and you should see a log line like:

```
INFO  notification-service.sender - PUSH to user=<id> session=<id> msg=<id> preview='Hello!'
```

You can also consume the topic directly:

```bash
docker compose exec kafka \
  kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic notifications.push \
  --from-beginning
```

## Integrating a Real Push Provider

Edit `sender.py`. The `payload` dict already has everything needed:

```python
# sender.py
async def send(payload: dict) -> None:
    # FCM example:
    await fcm_client.send({
        "token": await lookup_device_token(payload["recipient_id"]),
        "notification": {
            "title": f"New message from {payload['sender_id']}",
            "body": payload["preview"],
        },
        "data": {
            "session_id": payload["session_id"],
            "msg_id":     payload["msg_id"],
        },
    })
```

No changes to `consumer.py` or `main.py` are needed.
