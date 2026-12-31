"""Saves the list of all routes in api/openapi.json. The page's client is made from it (D31).

docker compose exec api python tests/save_routes.py
"""

import json
from pathlib import Path

from helpers import SETTINGS

from enclave.main import create_app

FILE = Path(__file__).parents[1] / "openapi.json"


def all_routes() -> str:
    return json.dumps(create_app(SETTINGS).openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    FILE.write_text(all_routes(), encoding="utf-8", newline="\n")
    print("Saved the list of all routes in api/openapi.json")
