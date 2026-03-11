"""
Push notification sender — stub implementation.

To integrate a real push provider, replace the log statement below with
an API call to APNs (Apple), FCM (Firebase), or Web Push (VAPID).

Expected payload shape (matches shared.events.PushNotification):
  {
    "recipient_id": "<user_id>",
    "session_id":   "<session_id>",
    "msg_id":       "<msg_id>",
    "sender_id":    "<user_id>",
    "preview":      "Hey, are you around?"
  }
"""
import logging

logger = logging.getLogger(__name__)


async def send(payload: dict) -> None:
    """Log the push payload. Replace with real delivery in production."""
    logger.info(
        "PUSH to user=%s session=%s msg=%s preview=%r",
        payload.get("recipient_id"),
        payload.get("session_id"),
        payload.get("msg_id"),
        payload.get("preview"),
    )
