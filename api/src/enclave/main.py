"""Puts the server together."""

from collections.abc import Sequence

from fastapi import FastAPI

from enclave import health
from enclave.config import Settings, load_settings
from enclave.errors import install_error_handlers
from enclave.logs import configure_logging
from enclave.middleware import AnswerMiddleware


def create_app(settings: Settings | None = None, checks: Sequence[health.Check] = ()) -> FastAPI:
    """Build the server. Each check asks one part, such as the database, if it works."""
    settings = load_settings() if settings is None else settings
    configure_logging(settings)
    # Off: the pages that list every address of the server. They would help an attacker
    app = FastAPI(title="Enclave", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.health_checks = list(checks)
    install_error_handlers(app)
    app.add_middleware(AnswerMiddleware, version=settings.enclave_version)
    app.include_router(health.router, prefix="/api/v1")
    return app
