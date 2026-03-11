import dataclasses
import json

from aiokafka import AIOKafkaProducer

from shared.config import settings


async def create_producer() -> AIOKafkaProducer:
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap,
        value_serializer=lambda v: json.dumps(v).encode(),
        key_serializer=lambda k: k.encode() if k else None,
    )
    await producer.start()
    return producer


async def produce(producer: AIOKafkaProducer, topic: str, key: str, event_dataclass) -> None:
    await producer.send(topic, key=key, value=dataclasses.asdict(event_dataclass))
