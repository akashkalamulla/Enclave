"""The settings and the secret files of each program. They are checked once, when it starts."""

import re
from pathlib import Path
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BeforeValidator, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from enclave.server_key import ServerKey

# Docker shows every secret file here that the container may have
SECRETS_FOLDER = Path("/run/secrets")


class SettingsError(RuntimeError):
    """A setting is wrong. The text names the setting and what is allowed, never its value."""


def _address_like(example: str, pattern: str) -> AfterValidator:
    def check(value: SecretStr) -> SecretStr:
        if not re.fullmatch(pattern, value.get_secret_value()):
            raise ValueError(f"it must look like {example}")
        return value

    return AfterValidator(check)


def _server_key(value: SecretStr) -> SecretStr:
    ServerKey(value)  # It says what is wrong, without the text
    return value


def _origin(value: str) -> str:
    """The address of the page, exactly as a browser sends it. Any other one would never fit."""
    usual_port = re.fullmatch(r"http://.*:80|https://.*:443", value)
    if usual_port or not re.fullmatch(r"https?://[a-z0-9.-]+(:[0-9]+)?", value):
        raise ValueError(
            "it must look like https://NAME or http://NAME:PORT. Small letters, no path, no / at the end,"
            " and without the port when it is the usual one (80 or 443)"
        )
    return value


def _time_zone(name: object) -> ZoneInfo:
    try:
        return ZoneInfo(str(name))
    except LookupError, ValueError:
        raise ValueError("there is no such time zone. It must look like Asia/Colombo") from None


class Settings(BaseSettings):
    """What every program of Enclave needs.

    Each `SecretStr` is a file in secrets/. Everything else comes from an environment variable.
    """

    model_config = SettingsConfigDict(frozen=True, hide_input_in_errors=True)

    # "prod" is the strict one, so it counts when nobody says anything
    enclave_env: Literal["dev", "prod"] = "prod"
    # It goes into a header of every answer, so a line break must never get in
    enclave_version: Annotated[str, Field(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$")] = "unknown"
    # The database, with the role that can't change a table
    db_app_url: Annotated[
        SecretStr,
        _address_like(
            "postgresql+asyncpg://ROLE:PASSWORD@HOST:PORT/DATABASE",
            r"postgresql\+asyncpg://[^:/@\s]+:[^:/@\s]+@[^:/@\s]+:\d+/\w+",
        ),
    ]
    redis_url: Annotated[
        SecretStr,
        _address_like("redis://:PASSWORD@HOST:PORT/NUMBER", r"redis://:[^:/@\s]+@[^:/@\s]+:\d+/\d+"),
    ]


class ServerSettings(Settings):
    # It locks the small secrets that the server must read again
    server_master_key: Annotated[SecretStr, AfterValidator(_server_key)]
    # The live line opens only for a page from here
    public_origin: Annotated[str, AfterValidator(_origin)]


class WorkerSettings(Settings):
    """It has no key of the server, because nothing that it does needs one yet."""

    smtp_url: Annotated[
        SecretStr, _address_like("smtp://HOST:PORT, without a sign-in", r"smtp://[^:/@\s]+:\d+")
    ]
    # The times in the emails, and when "every night" is
    owner_timezone: Annotated[ZoneInfo, BeforeValidator(_time_zone)]


def load_server_settings(folder: Path = SECRETS_FOLDER) -> ServerSettings:
    return _load(ServerSettings, "The server", folder)


def load_worker_settings(folder: Path = SECRETS_FOLDER) -> WorkerSettings:
    return _load(WorkerSettings, "The worker", folder)


def _load[OneProgram: Settings](settings: type[OneProgram], who: str, folder: Path) -> OneProgram:
    files = [name for name, field in settings.model_fields.items() if field.annotation is SecretStr]
    secrets: dict[str, Any] = {**read_secrets(*files, folder=folder)}
    try:
        # What is handed over here wins over an environment variable with the same name
        return settings(**secrets)
    except ValidationError as error:
        problems = []
        for one in error.errors():
            name = ".".join(map(str, one["loc"]))
            problems.append(f"{f'secrets/{name}' if name in secrets else name.upper()}: {one['msg']}")
        # "from None": the first error is not shown, because it could hold the value
        raise SettingsError(f"{who} can't start. " + "; ".join(problems)) from None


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
