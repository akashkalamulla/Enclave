# The build context is the root of the repository.
# dev: Vite with auto-reload. The targets build, prod and e2e come with task 7 of feature 1.
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS base
WORKDIR /app

FROM base AS dev
# The folder web/ is mounted over these copies. They are here so that a changed package makes a new image:
# then `docker compose up --build` starts the container again, and the script below installs it.
COPY web/package.json web/package-lock.json web/.npmrc ./
COPY web/docker-dev.sh /usr/local/bin/docker-dev.sh
CMD ["sh", "/usr/local/bin/docker-dev.sh"]
