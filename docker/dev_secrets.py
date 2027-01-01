"""Makes the secret files that are missing in secrets/. Shows only names, and never changes a file that is there.

docker compose run --rm tools python /docker/dev_secrets.py
"""

import base64
import secrets
from collections.abc import Callable
from pathlib import Path


def _password() -> str:
    # Only letters, digits, "-" and "_": it also fits into an address without any change
    return secrets.token_urlsafe(32)


def _database_address(role: str) -> str:
    return f"postgresql+asyncpg://{role}:{_password()}@postgres:5432/enclave"


def _key() -> str:
    return base64.b64encode(secrets.token_bytes(32)).decode()


FILES: dict[str, Callable[[], str]] = {
    "postgres_password": _password,
    "db_app_url": lambda: _database_address("enclave_app"),
    "db_migrate_url": lambda: _database_address("enclave_migrate"),
    "server_master_key": _key,
    "redis_url": lambda: f"redis://:{_password()}@redis:6379/0",
    # The test mailbox. It takes every email without a sign-in
    "smtp_url": lambda: "smtp://mailpit:1025",
}


def _keep_or_make(file: Path, make: Callable[[], str]) -> str:
    if file.exists():
        file.read_bytes()  # On Windows, a file that is long gone can still look as if it was there
        return "kept"
    file.write_text(make())
    file.chmod(0o644)  # The programs in the containers read it as their own user, not as root
    return "made"


def make_missing(folder: Path) -> list[str]:
    lines = []
    for name, make in FILES.items():
        file = folder / name
        if file.is_dir():
            file.rmdir()  # Docker makes an empty folder when the file is missing. A full one is never deleted
        try:
            lines.append(f"{_keep_or_make(file, make)} {name}")
        except OSError:
            raise SystemExit(
                f"Docker still holds an old secrets/{name}. Run `docker compose down`, then this command again."
            ) from None
    return lines


if __name__ == "__main__":
    print("\n".join(make_missing(Path("/secrets"))))
