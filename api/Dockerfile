# The build context is the root of the repository.
# dev: the server with tests and tools, for building. The target prod comes with task 7 of feature 1.
FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

FROM base AS dev
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=0 UV_LINK_MODE=copy PATH=/app/.venv/bin:$PATH
# The packages come first: they change rarely, so Docker can keep this step
COPY api/pyproject.toml api/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-install-project
COPY api/src ./src
COPY api/tests ./tests
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked
# Windows does not tell Docker about a saved file, so the reloader looks by itself
CMD ["uvicorn", "enclave.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "src", "--no-access-log"]
