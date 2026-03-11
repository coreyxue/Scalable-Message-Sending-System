import redis.asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.config import settings
from services.gateway.producer import create_producer
from services.gateway.ws_handler import ws_router

app = FastAPI(title="Messaging Gateway", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    app.state.redis = redis.asyncio.from_url(settings.redis_url)
    app.state.producer = await create_producer()


@app.on_event("shutdown")
async def shutdown():
    await app.state.redis.aclose()
    await app.state.producer.stop()


app.include_router(ws_router)
