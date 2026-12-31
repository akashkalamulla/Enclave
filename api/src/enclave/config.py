"""The settings of the server. They are checked once, when it starts."""

from typing import Annotated, Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class SettingsError(RuntimeError):
    """A setting is wrong. The text names the setting and what is allowed, never its value."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True, hide_input_in_errors=True)

    # "prod" is the strict one, so it counts when nobody says anything
    enclave_env: Literal["dev", "prod"] = "prod"
    # It goes into a header of every answer, so a line break must never get in
    enclave_version: Annotated[str, Field(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$")] = "unknown"


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        problems = [f"{'.'.join(map(str, one['loc'])).upper()}: {one['msg']}" for one in error.errors()]
        # "from None": the first error is not shown, because it could hold the value
        raise SettingsError("The server can't start. " + "; ".join(problems)) from None
