"""The settings and the secret files of the server. They are checked once, when it starts."""

import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from enclave.server_key import ServerKey

# Docker shows every secret file here that the container may have
SECRETS_FOLDER = Path("/run/secrets")

_DATABASE_ADDRESS = re.compile(r"postgresql\+asyncpg://[^:/@\s]+:[^:/@\s]+@[^:/@\s]+:\d+/\w+")


class SettingsError(RuntimeError):
    """A setting is wrong. The text names the setting and what is allowed, never its value."""


def _database_address(value: SecretStr) -> SecretStr:
    if not _DATABASE_ADDRESS.fullmatch(value.get_secret_value()):
        raise ValueError("it must look like postgresql+asyncpg://ROLE:PASSWORD@HOST:PORT/DATABASE")
    return value


def _server_key(value: SecretStr) -> SecretStr:
    ServerKey(value)  # It says what is wrong, without the text
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True, hide_input_in_errors=True)

    # "prod" is the strict one, so it counts when nobody says anything
    enclave_env: Literal["dev", "prod"] = "prod"
    # It goes into a header of every answer, so a line break must never get in
    enclave_version: Annotated[str, Field(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$")] = "unknown"
    # The database, with the role that can't change a table
    db_app_url: Annotated[SecretStr, AfterValidator(_database_address)]
    # It locks the small secrets that the server must read again
    server_master_key: Annotated[SecretStr, AfterValidator(_server_key)]


def load_settings(folder: Path = SECRETS_FOLDER) -> Settings:
    secrets = read_secrets("db_app_url", "server_master_key", folder=folder)
    try:
        # What is handed over here wins over an environment variable with the same name
        return Settings(db_app_url=secrets["db_app_url"], server_master_key=secrets["server_master_key"])
    except ValidationError as error:
        problems = []
        for one in error.errors():
            name = ".".join(map(str, one["loc"]))
            problems.append(f"{f'secrets/{name}' if name in secrets else name.upper()}: {one['msg']}")
        # "from None": the first error is not shown, because it could hold the value
        raise SettingsError("The server can't start. " + "; ".join(problems)) from None


def read_secrets(*names: str, folder: Path = SECRETS_FOLDER) -> dict[str, SecretStr]:
    """The content of these files. SettingsError names all that are missing, empty or not readable."""
    texts = {name: _text_of(folder / name) for name in names}
    if missing := [f"secrets/{name}" for name, text in texts.items() if not text]:
        raise SettingsError(
            f"Missing, empty or not readable: {', '.join(missing)}. How to make them is in secrets/README.md"
        )
    return {name: SecretStr(text) for name, text in texts.items()}


def _text_of(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8").strip()
    except OSError, UnicodeDecodeError:
        return ""
