#!/usr/bin/env bash
# Starts Redis with its password, or asks it if it answers. The service "redis" uses both.
#
# redis.sh start  This program becomes Redis itself, so Docker can stop it cleanly.
# redis.sh ping   The health check.
#
# The password never stands on a command line: there, every program in the container could read it.
set -euo pipefail

stop() {
  echo "$1" >&2
  exit 1
}

file=/run/secrets/redis_url
# Docker makes an empty folder when a secret file is missing
[[ -f $file && -s $file ]] || stop "Missing or empty: secrets/redis_url. How to make it is in secrets/README.md"
address=$(tr -d '\r\n' <"$file") || stop "Can't read secrets/redis_url. Run: docker compose down, and then start again"
# Only signs that mean nothing special in an address or in the settings of Redis
[[ $address =~ ^redis://:([A-Za-z0-9._~-]+)@redis:6379/[0-9]+$ ]] ||
  stop "secrets/redis_url must look like redis://:PASSWORD@redis:6379/0, and the password may have only letters, digits and . _ ~ -"
password=${BASH_REMATCH[1]}

case ${1:-} in
  start)
    # "-": Redis reads its settings from here. appendonly: what is in the queue survives a restart
    exec redis-server - <<<"requirepass $password
appendonly yes"
    ;;
  ping)
    [[ $(REDISCLI_AUTH=$password redis-cli -h 127.0.0.1 ping) == PONG ]]
    ;;
  *)
    stop "Use it with start or ping"
    ;;
esac
