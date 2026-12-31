"""Makes the secret files that are missing in secrets/. Shows only names, and never changes a file that is there.

docker compose run --rm tools python /docker/dev_secrets.py
"""

import secrets
from pathlib import Path

NAMES = ("postgres_password",)


def make_missing(folder: Path) -> list[str]:
    lines = []
    for name in NAMES:
        file = folder / name
        if file.is_dir():
            file.rmdir()  # Docker makes an empty folder when the file is missing. A full one is never deleted
        if file.exists():
            lines.append(f"kept {name}")
            continue
        file.write_text(secrets.token_urlsafe(32))
        file.chmod(0o644)  # PostgreSQL reads it as its own user, not as root
        lines.append(f"made {name}")
    return lines


if __name__ == "__main__":
    print("\n".join(make_missing(Path("/secrets"))))
