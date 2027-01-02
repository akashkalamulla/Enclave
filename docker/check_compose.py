"""Checks rules of the Compose files that are easy to forget. Ends with 1 if there is a problem.

docker compose --profile "*" config --format json | docker compose run --rm -T tools python /docker/check_compose.py
"""

import json
import sys
from typing import Any
from urllib.parse import urlsplit

REAL_BUILD = "enclave-check"
NAMES = ("enclave-dev", REAL_BUILD)  # "enclave" is the real one, with the owner's files
SECRET_WORDS = ("PASSWORD", "SECRET", "TOKEN", "KEY")

# Who may have which secret. A new secret needs a line here
ONLY_FOR = {
    "postgres_password": {"postgres", "db-roles"},
    "db_app_url": {"api", "worker", "db-roles"},
    "db_migrate_url": {"migrate", "db-roles"},
    "server_master_key": {"api"},
    "redis_url": {"api", "worker", "redis"},
    "smtp_url": {"worker"},
}
# In the building copy, the tests in api make tables
ALSO_WHILE_BUILDING = {"db_migrate_url": {"api"}}


def problems(config: dict[str, Any]) -> list[str]:
    found = []
    if config["name"] not in NAMES:
        found.append(f"the project name is {config['name']!r}, but only {' and '.join(NAMES)} are allowed")
    for name, service in config["services"].items():
        found += [f"{name}: {problem}" for problem in _problems_of_one(name, service, config["name"] == REAL_BUILD)]
    return found + _problems_of_the_origin(config["services"])


def _problems_of_one(name: str, service: dict[str, Any], real_build: bool) -> list[str]:
    found = []
    for port in service.get("ports", []):
        if port.get("host_ip") != "127.0.0.1":
            found.append(f"port {port['published']} is open to other devices, bind it to 127.0.0.1")
    if "build" not in service and "@sha256:" not in service["image"]:
        found.append("the image has no fingerprint (@sha256:...)")
    environment = service.get("environment") or {}
    for variable in environment:
        word = variable.upper()
        if any(secret in word for secret in SECRET_WORDS) and not word.endswith("_FILE"):
            found.append(f"{variable} looks like a secret in an environment variable, use a file")
    if real_build and "ENCLAVE_TEST_DB" in environment:
        found.append("ENCLAVE_TEST_DB makes the test database, and the real build must not have one")
    if name == "api" and service.get("ports"):
        found.append("it has an open port. Who goes past Caddy can make up any address, and is never locked out")
    if name == "worker" and service.get("restart") != "on-failure":
        found.append("it needs restart: on-failure. Otherwise it stays dead, and then no alert can say that")
    return found + _problems_of_secrets(name, service, real_build)


def _problems_of_secrets(name: str, service: dict[str, Any], real_build: bool) -> list[str]:
    found = []
    for secret in sorted({one["source"] for one in service.get("secrets") or []}):
        allowed = ONLY_FOR.get(secret)
        if allowed is None:
            found.append(f"it gets the secret {secret}, and no rule says who may have it. Add it to ONLY_FOR")
        elif name not in allowed | (set() if real_build else ALSO_WHILE_BUILDING.get(secret, set())):
            found.append(f"it gets the secret {secret}, which is only for {', '.join(sorted(allowed))}")
    return found


def _problems_of_the_origin(services: dict[str, Any]) -> list[str]:
    """The live line takes only the exact address of the page. So it must follow a changed port."""
    page = services.get("caddy") or services["web"]
    port = page["ports"][0]["published"]
    origin = (services["api"].get("environment") or {}).get("PUBLIC_ORIGIN", "")
    if urlsplit(origin).port == int(port):
        return []
    return [f"api: PUBLIC_ORIGIN is {origin!r}, but the page is open at port {port}. The live line would not open"]


if __name__ == "__main__":
    found = problems(json.load(sys.stdin))
    print("\n".join(found) or "The Compose files follow the rules.")
    sys.exit(bool(found))
