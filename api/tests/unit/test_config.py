import base64
import traceback
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from enclave.config import SettingsError, load_server_settings, load_worker_settings, read_secrets

# "geheim" stands in every value. So a test sees at once when a value gets out
ADDRESS = "postgresql+asyncpg://enclave_app:geheim@postgres:5432/enclave"
REDIS = "redis://:geheim@redis:6379/0"
MAIL = "smtp://geheim:1025"
# "geheim" four times and 8 more bytes, in base64
KEY = base64.b64encode(b"geheim" * 4 + b"12345678").decode()
FILES = {"db_app_url": ADDRESS, "server_master_key": KEY, "redis_url": REDIS, "smtp_url": MAIL}

Load = Callable[[Path], object]
BOTH = [load_server_settings, load_worker_settings]


@pytest.fixture
def secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder with every secret file. They are good, and so are all other settings."""
    for name, text in FILES.items():
        (tmp_path / name).write_text(text)
    for name in ("ENCLAVE_ENV", "ENCLAVE_VERSION"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://localhost:5173")
    monkeypatch.setenv("OWNER_TIMEZONE", "Asia/Colombo")
    return tmp_path


def test_without_settings_the_strict_mode_is_on(secrets: Path) -> None:
    assert load_server_settings(secrets).enclave_env == "prod"
    assert load_worker_settings(secrets).enclave_env == "prod"


@pytest.mark.parametrize("load", BOTH)
@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ENCLAVE_ENV", "geheim"),
        ("ENCLAVE_VERSION", "1\r\nSet-Cookie: geheim=1"),
        ("ENCLAVE_VERSION", "geheim\n"),
    ],
)
def test_a_wrong_setting_stops_the_start(
    load: Load, name: str, value: str, secrets: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError, match=name) as error:
        load(secrets)
    assert "geheim" not in all_the_text(error)


@pytest.mark.parametrize("good", ["http://localhost:5173", "https://drive.example.com", "http://127.0.0.1:1"])
def test_the_address_of_the_page(good: str, secrets: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", good)
    assert load_server_settings(secrets).public_origin == good


@pytest.mark.parametrize(
    "wrong",
    [
        "",
        "*",
        "null",
        "geheim:5173",
        "ftp://geheim",
        "http://geheim:5173/",
        "http://geheim:5173/start",
        "http://geheim:5173 ",
        "http://geheim:5173\n",
        "http://anna:geheim@localhost:5173",
        # A browser writes small letters and leaves the usual port out. So these would never fit
        "http://Geheim:5173",
        "http://geheim:80",
        "https://geheim:443",
    ],
)
def test_a_browser_would_never_send_this_address(
    wrong: str, secrets: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", wrong)
    with pytest.raises(SettingsError, match="PUBLIC_ORIGIN") as error:
        load_server_settings(secrets)
    assert "geheim" not in all_the_text(error).casefold()


def test_the_worker_knows_the_time_of_the_owner(secrets: Path) -> None:
    zone = load_worker_settings(secrets).owner_timezone
    assert datetime(2027, 1, 1, tzinfo=UTC).astimezone(zone).utcoffset() == timedelta(hours=5, minutes=30)


# "Asia" is a folder in the list of time zones, and the next two are files outside of it
@pytest.mark.parametrize("wrong", ["", "Geheim/Colombo", "Asia", "../geheim", "/etc/passwd"])
def test_a_time_zone_that_is_none(wrong: str, secrets: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OWNER_TIMEZONE", wrong)
    with pytest.raises(SettingsError, match="OWNER_TIMEZONE") as error:
        load_worker_settings(secrets)
    assert "geheim" not in all_the_text(error).casefold()


@pytest.mark.parametrize(
    ("load", "name"), [(load_server_settings, "PUBLIC_ORIGIN"), (load_worker_settings, "OWNER_TIMEZONE")]
)
def test_a_missing_setting_stops_the_start(
    load: Load, name: str, secrets: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(name)
    with pytest.raises(SettingsError, match=name):
        load(secrets)


@pytest.mark.parametrize("end", ["", "\n", "\r\n"])
def test_a_secret_file_may_end_with_a_line_break(end: str, secrets: Path) -> None:
    for name, text in FILES.items():
        (secrets / name).write_bytes((text + end).encode())
    server, worker = load_server_settings(secrets), load_worker_settings(secrets)
    assert server.db_app_url.get_secret_value() == worker.db_app_url.get_secret_value() == ADDRESS
    assert server.redis_url.get_secret_value() == worker.redis_url.get_secret_value() == REDIS
    assert server.server_master_key.get_secret_value() == KEY
    assert worker.smtp_url.get_secret_value() == MAIL


@pytest.mark.parametrize(
    ("load", "name"),
    [
        (load_server_settings, "db_app_url"),
        (load_server_settings, "redis_url"),
        (load_server_settings, "server_master_key"),
        (load_worker_settings, "db_app_url"),
        (load_worker_settings, "redis_url"),
        (load_worker_settings, "smtp_url"),
    ],
)
def test_a_missing_secret_file_stops_the_start(load: Load, name: str, secrets: Path) -> None:
    (secrets / name).unlink()
    with pytest.raises(SettingsError, match=f"secrets/{name}"):
        load(secrets)


def test_nobody_needs_a_secret_that_is_not_for_them(secrets: Path) -> None:
    (secrets / "smtp_url").unlink()
    load_server_settings(secrets)
    (secrets / "smtp_url").write_text(MAIL)
    (secrets / "server_master_key").unlink()
    load_worker_settings(secrets)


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
    ("load", "name", "wrong"),
    [
        (load_server_settings, "db_app_url", "geheim"),
        (load_server_settings, "db_app_url", "postgresql://enclave_app:geheim@postgres/enclave"),
        (load_server_settings, "db_app_url", ADDRESS + "\ngeheim"),
        (load_server_settings, "db_app_url", ADDRESS + "?ssl=geheim"),
        (load_worker_settings, "db_app_url", "geheim"),
        (load_server_settings, "redis_url", "geheim"),
        # Without a password, everybody who reaches Redis could write into it
        (load_server_settings, "redis_url", "redis://geheim:6379/0"),
        (load_server_settings, "redis_url", "redis://:geheim@redis:6379"),
        (load_server_settings, "redis_url", REDIS + "?protocol=geheim"),
        (load_worker_settings, "redis_url", "geheim"),
        (load_worker_settings, "smtp_url", "geheim"),
        (load_worker_settings, "smtp_url", "smtps://geheim:465"),
        (load_worker_settings, "smtp_url", "smtp://geheim"),
        # A sign-in comes with the real mail account. Until then nobody may believe that it works
        (load_worker_settings, "smtp_url", "smtp://anna:geheim@mail.example.com:587"),
    ],
)
def test_an_address_that_is_none_names_the_file_and_not_its_text(
    load: Load, name: str, wrong: str, secrets: Path
) -> None:
    (secrets / name).write_text(wrong)
    with pytest.raises(SettingsError, match=f"secrets/{name}: .*must look like") as error:
        load(secrets)
    assert "geheim" not in all_the_text(error)


@pytest.mark.parametrize(
    "wrong", ["geheim!", KEY[:-4], f"{KEY}\n{KEY}", base64.b64encode(b"x" * 31).decode()]
)
def test_a_server_key_that_is_none_names_the_file_and_not_its_text(wrong: str, secrets: Path) -> None:
    (secrets / "server_master_key").write_text(wrong)
    with pytest.raises(SettingsError, match=r"secrets/server_master_key.*32 bytes") as error:
        load_server_settings(secrets)
    text = all_the_text(error)
    assert wrong not in text and "geheim" not in text


def test_an_environment_variable_is_never_a_secret(secrets: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, text in FILES.items():
        monkeypatch.setenv(name.upper(), text.replace("geheim", "from_the_environment"))
    monkeypatch.setenv("SERVER_MASTER_KEY", base64.b64encode(b"x" * 32).decode())
    server, worker = load_server_settings(secrets), load_worker_settings(secrets)
    assert server.db_app_url.get_secret_value() == worker.db_app_url.get_secret_value() == ADDRESS
    assert server.redis_url.get_secret_value() == worker.redis_url.get_secret_value() == REDIS
    assert server.server_master_key.get_secret_value() == KEY
    assert worker.smtp_url.get_secret_value() == MAIL
    for settings in (server, worker):
        assert "geheim" not in repr(settings) and KEY not in repr(settings)
    for name in FILES:
        (secrets / name).unlink()
    with pytest.raises(SettingsError, match=r"secrets/db_app_url, .*secrets/server_master_key"):
        load_server_settings(secrets)
    with pytest.raises(SettingsError, match=r"secrets/db_app_url, .*secrets/smtp_url"):
        load_worker_settings(secrets)


def all_the_text(error: pytest.ExceptionInfo[SettingsError]) -> str:
    """Everything that Python prints when a program can't start."""
    return "".join(traceback.format_exception(error.value))
