from fastapi import FastAPI

from services.api import auth, groups, sessions, messages


def register_routes(app: FastAPI) -> None:
    app.include_router(auth.router,     prefix="/sso",      tags=["auth"])
    app.include_router(groups.router,   prefix="/groups",   tags=["groups"])
    app.include_router(sessions.router, prefix="/sessions", tags=["sessions"])
    app.include_router(messages.router, prefix="/sessions", tags=["messages"])
