"""Checks rules of the Compose files that are easy to forget. Ends with 1 if there is a problem.

docker compose --profile "*" config --format json | docker compose run --rm -T tools python /docker/check_compose.py
"""

import json
import sys
from typing import Any

REAL_BUILD = "enclave-check"
NAMES = ("enclave-dev", REAL_BUILD)  # "enclave" is the real one, with the owner's files
SECRET_WORDS = ("PASSWORD", "SECRET", "TOKEN", "KEY")

# Who may have the two strong keys of the database. In the building copy, the tests in api need the second one
ADMIN_PASSWORD_FOR = {"postgres", "db-roles"}
MIGRATE_KEY_FOR = {"db-roles", "migrate"}
SERVER_KEY_FOR = {"api"}


def problems(config: dict[str, Any]) -> list[str]:
    found = []
    if config["name"] not in NAMES:
        found.append(f"the project name is {config['name']!r}, but only {' and '.join(NAMES)} are allowed")
    for name, service in config["services"].items():
        found += [f"{name}: {problem}" for problem in _problems_of_one(name, service, config["name"] == REAL_BUILD)]
    return found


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
    secrets = {secret["source"] for secret in service.get("secrets") or []}
    if "postgres_password" in secrets and name not in ADMIN_PASSWORD_FOR:
        found.append("it gets the secret postgres_password, the admin password of the database")
    if real_build and "db_migrate_url" in secrets and name not in MIGRATE_KEY_FOR:
        found.append("it gets the secret db_migrate_url, and with that it could change tables")
    if "server_master_key" in secrets and name not in SERVER_KEY_FOR:
        found.append("it gets the secret server_master_key, and only the server may open what it locks")
    return found


if __name__ == "__main__":
    found = problems(json.load(sys.stdin))
    print("\n".join(found) or "The Compose files follow the rules.")
    sys.exit(bool(found))
