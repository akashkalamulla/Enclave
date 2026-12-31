#!/bin/sh
# node_modules lives in a Docker volume. Install again only when package-lock.json has changed.
set -e
if ! cmp -s package-lock.json node_modules/.lock-installed; then
  echo "Installing the packages. This takes a moment."
  npm ci --no-fund
  cp package-lock.json node_modules/.lock-installed
fi
exec npm run dev
