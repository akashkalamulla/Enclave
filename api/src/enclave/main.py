"""Puts the server together."""

import time
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from fastapi import FastAPI

from enclave import audit, health, live
from enclave.alerts import routes as alerts
from enclave.auth import new_password, security, sessions, setup, sign_in, tries
from enclave.auth.counting_line import CountingLine
from enclave.auth.passwords import Passwords
from enclave.body_limit import BodyLimit
from enclave.config import ServerSettings, load_server_settings
from enclave.db import database_answers, make_engine, make_sessions
from enclave.errors import install_error_handlers
from enclave.logs import configure_logging
from enclave.loops import in_the_background
from enclave.middleware import AnswerMiddleware
from enclave.news import Announcer
from enclave.server_key import ServerKey


def create_app(
    settings: ServerSettings | None = None, checks: Sequence[health.Check] | None = None
) -> FastAPI:
    """Build the server. Each check asks one part if it works. Without a list, that is the database."""
    settings = load_server_settings() if settings is None else settings
    configure_logging(settings)
    engine = make_engine(settings.db_app_url)
    passwords = Passwords()
    announcer = Announcer(settings.redis_url)
    db_sessions = make_sessions(engine, announcer.tell)
    hub = live.Hub(db_sessions, settings.redis_url)

    @asynccontextmanager
    async def while_it_runs(app: FastAPI) -> AsyncIterator[None]:
        async with in_the_background(announcer.run), in_the_background(hub.run):
            yield
        await engine.dispose()
        passwords.close()

    # Off: the pages that list every address of the server. They would help an attacker
    app = FastAPI(title="Enclave", docs_url=None, redoc_url=None, openapi_url=None, lifespan=while_it_runs)
    app.state.settings = settings
    app.state.server_key = ServerKey(settings.server_master_key)
    app.state.counting_line = CountingLine()
    app.state.passwords = passwords
    app.state.clock = time.time
    app.state.sessions = db_sessions
    app.state.hub = hub
    app.state.health_checks = [database_answers(engine)] if checks is None else list(checks)
    install_error_handlers(app)
    # The last one is the outermost: it also gives its headers to what the first one refuses
    app.add_middleware(BodyLimit)
    app.add_middleware(AnswerMiddleware, version=settings.enclave_version)
    for part in (health, setup, tries, sign_in, new_password, security, sessions, audit, alerts, live):
        app.include_router(part.router, prefix="/api/v1")
    return app
