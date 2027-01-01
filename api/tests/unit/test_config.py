import base64
import traceback
from pathlib import Path

import pytest

from enclave.config import SettingsError, load_settings, read_secrets

ADDRESS = "postgresql+asyncpg://enclave_app:geheim@postgres:5432/enclave"
# "geheim" four times and 8 more bytes, in base64
KEY = base64.b64encode(b"geheim" * 4 + b"12345678").decode()


@pytest.fixture
def secrets(tmp_path: Path) -> Path:
    """A folder with every secret file of the server, all of them good."""
    (tmp_path / "db_app_url").write_text(ADDRESS)
    (tmp_path / "server_master_key").write_text(KEY)
    return tmp_path


def test_without_settings_the_strict_mode_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENCLAVE_ENV", raising=False)
    assert load_settings().enclave_env == "prod"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ENCLAVE_ENV", "geheim"),
        ("ENCLAVE_VERSION", "1\r\nSet-Cookie: geheim=1"),
        ("ENCLAVE_VERSION", "geheim\n"),
    ],
)
def test_a_wrong_setting_stops_the_start(name: str, value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError, match=name) as error:
        load_settings()
    assert "geheim" not in all_the_text(error)


@pytest.mark.parametrize("end", ["", "\n", "\r\n"])
def test_a_secret_file_may_end_with_a_line_break(end: str, secrets: Path) -> None:
    (secrets / "db_app_url").write_bytes((ADDRESS + end).encode())
    (secrets / "server_master_key").write_bytes((KEY + end).encode())
    settings = load_settings(secrets)
    assert settings.db_app_url.get_secret_value() == ADDRESS
    assert settings.server_master_key.get_secret_value() == KEY


@pytest.mark.parametrize("name", ["db_app_url", "server_master_key"])
def test_a_missing_secret_file_stops_the_start(name: str, secrets: Path) -> None:
    (secrets / name).unlink()
    with pytest.raises(SettingsError, match=f"secrets/{name}"):
        load_settings(secrets)


def test_a_folder_an_empty_file_and_a_file_of_another_kind_count_as_missing(tmp_path: Path) -> None:
    # Docker makes an empty folder when the file is missing
    (tmp_path / "folder").mkdir()
    (tmp_path / "empty").write_text("")
    (tmp_path / "only_a_line_break").write_text("\n")
    # PowerShell 5 writes this kind with ">"
    (tmp_path / "utf_16").write_bytes("geheim".encode("utf-16"))
    (tmp_path / "good").write_text("geheim")
    with pytest.raises(SettingsError) as error:
        read_secrets("good", "missing", "folder", "empty", "only_a_line_break", "utf_16", folder=tmp_path)
    text = all_the_text(error)
    for name in ("missing", "folder", "empty", "only_a_line_break", "utf_16"):
        assert f"secrets/{name}" in text
    assert "secrets/good" not in text and "geheim" not in text


@pytest.mark.parametrize(
    "wrong",
    [
        "geheim",
        "postgresql://enclave_app:geheim@postgres/enclave",
        ADDRESS + "\ngeheim",
        ADDRESS + "?ssl=geheim",
    ],
)
def test_an_address_that_is_none_names_the_file_and_not_its_text(wrong: str, secrets: Path) -> None:
    (secrets / "db_app_url").write_text(wrong)
    with pytest.raises(SettingsError, match="secrets/db_app_url") as error:
        load_settings(secrets)
    assert "geheim" not in all_the_text(error)


@pytest.mark.parametrize(
    "wrong", ["geheim!", KEY[:-4], f"{KEY}\n{KEY}", base64.b64encode(b"x" * 31).decode()]
)
def test_a_server_key_that_is_none_names_the_file_and_not_its_text(wrong: str, secrets: Path) -> None:
    (secrets / "server_master_key").write_text(wrong)
    with pytest.raises(SettingsError, match=r"secrets/server_master_key.*32 bytes") as error:
        load_settings(secrets)
    text = all_the_text(error)
    assert wrong not in text and "geheim" not in text


def test_an_environment_variable_is_never_a_secret(secrets: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_APP_URL", ADDRESS.replace("geheim", "from_the_environment"))
    monkeypatch.setenv("SERVER_MASTER_KEY", base64.b64encode(b"x" * 32).decode())
    settings = load_settings(secrets)
    assert settings.db_app_url.get_secret_value() == ADDRESS
    assert settings.server_master_key.get_secret_value() == KEY
    assert "geheim" not in repr(settings) and KEY not in repr(settings)
    for name in ("db_app_url", "server_master_key"):
        (secrets / name).unlink()
    with pytest.raises(SettingsError, match=r"secrets/db_app_url, secrets/server_master_key"):
        load_settings(secrets)


def all_the_text(error: pytest.ExceptionInfo[SettingsError]) -> str:
    """Everything that Python prints when the server can't start."""
    return "".join(traceback.format_exception(error.value))
