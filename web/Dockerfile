# The build context is the root of the repository.
# dev: Vite with auto-reload. build: makes the finished files. prod: Caddy with these files. e2e: the robot browser.
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS base
WORKDIR /app

FROM base AS dev
# The folder web/ is mounted over these copies. They are here so that a changed package makes a new image:
# then `docker compose up --build` starts the container again, and the script below installs it.
COPY web/package.json web/package-lock.json web/.npmrc ./
COPY web/docker-dev.sh /usr/local/bin/docker-dev.sh
CMD ["sh", "/usr/local/bin/docker-dev.sh"]

FROM base AS build
COPY web/package.json web/package-lock.json web/.npmrc ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-fund
COPY web ./
RUN npm run build

FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS prod
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
USER 1000:1000

# This version must be the same as "@playwright/test" in package.json
FROM mcr.microsoft.com/playwright:v1.66.1-noble@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 AS e2e
WORKDIR /app
COPY --from=build /app ./
CMD ["npm", "run", "e2e"]
