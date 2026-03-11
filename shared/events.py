"""
Kafka event schemas shared across all services.
All fields are plain types so instances serialize cleanly with dataclasses.asdict().
"""
from dataclasses import dataclass


@dataclass
class InboundMessage:
    """Produced by gateway → consumed by message-processor (topic: messages.inbound)."""
    msg_id: str
    session_id: str
    sender_id: str
    body: str
    type: str = "text"         # text | image | file


@dataclass
class StatusEvent:
    """Produced by gateway → consumed by message-processor (topic: messages.status)."""
    session_id: str
    msg_id: str
    user_id: str
    status: str                # sent | delivered | read


@dataclass
class PushNotification:
    """Produced by message-processor → consumed by notification-service (topic: notifications.push)."""
    recipient_id: str
    session_id: str
    msg_id: str
    sender_id: str
    preview: str               # truncated message body for push display
