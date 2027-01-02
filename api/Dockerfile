# The build context is the root of the repository.
# dev: the server with tests and tools, for building.
# prod: only the server. No tools, no compilers, no admin rights.
FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

FROM base AS uv
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=0 UV_LINK_MODE=copy
# The packages come first: they change rarely, so Docker can keep this step
COPY api/pyproject.toml api/uv.lock ./

FROM uv AS dev
ENV PATH=/app/.venv/bin:$PATH
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-install-project
COPY api/src ./src
COPY api/tests ./tests
COPY api/alembic.ini ./
COPY api/alembic ./alembic
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked
# Only enclave/ip.py decides who may tell the address of a visitor, so uvicorn's own way is off.
# Windows does not tell Docker about a saved file, so the reloader looks by itself
CMD ["uvicorn", "enclave.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "src", "--no-access-log", "--no-proxy-headers", "--ws-max-size", "1024"]

FROM uv AS packages
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project --compile-bytecode
COPY api/src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-editable --compile-bytecode

FROM base AS prod
COPY --from=packages /app/.venv ./.venv
COPY api/alembic.ini ./
COPY api/alembic ./alembic
ARG ENCLAVE_VERSION=unknown
ENV PATH=/app/.venv/bin:$PATH ENCLAVE_ENV=prod ENCLAVE_VERSION=$ENCLAVE_VERSION
USER 10001:10001
CMD ["uvicorn", "enclave.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers", "--no-server-header", "--ws-max-size", "1024"]
