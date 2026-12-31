"""Checks rules of the Compose files that are easy to forget. Ends with 1 if there is a problem.

docker compose --profile "*" config --format json | docker compose run --rm -T tools python /docker/check_compose.py
"""

import json
import sys
from typing import Any

NAMES = ("enclave-dev", "enclave-check")  # "enclave" is the real one, with the owner's files
SECRET_WORDS = ("PASSWORD", "SECRET", "TOKEN", "KEY")


def problems(config: dict[str, Any]) -> list[str]:
    found = []
    if config["name"] not in NAMES:
        found.append(f"the project name is {config['name']!r}, but only {' and '.join(NAMES)} are allowed")
    for name, service in config["services"].items():
        for port in service.get("ports", []):
            if port.get("host_ip") != "127.0.0.1":
                found.append(f"{name}: port {port['published']} is open to other devices, bind it to 127.0.0.1")
        if "build" not in service and "@sha256:" not in service["image"]:
            found.append(f"{name}: the image has no fingerprint (@sha256:...)")
        for variable in service.get("environment") or {}:
            word = variable.upper()
            if any(secret in word for secret in SECRET_WORDS) and not word.endswith("_FILE"):
                found.append(f"{name}: {variable} looks like a secret in an environment variable, use a file")
    return found


if __name__ == "__main__":
    found = problems(json.load(sys.stdin))
    print("\n".join(found) or "The Compose files follow the rules.")
    sys.exit(bool(found))
