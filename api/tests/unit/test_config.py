import traceback
from pathlib import Path

import pytest

from enclave.config import SettingsError, load_settings, read_secrets

ADDRESS = "postgresql+asyncpg://enclave_app:geheim@postgres:5432/enclave"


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
def test_a_secret_file_may_end_with_a_line_break(end: str, tmp_path: Path) -> None:
    (tmp_path / "db_app_url").write_bytes((ADDRESS + end).encode())
    assert load_settings(tmp_path).db_app_url.get_secret_value() == ADDRESS


def test_a_missing_secret_file_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="secrets/db_app_url"):
        load_settings(tmp_path)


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
def test_an_address_that_is_none_names_the_file_and_not_its_text(wrong: str, tmp_path: Path) -> None:
    (tmp_path / "db_app_url").write_text(wrong)
    with pytest.raises(SettingsError, match="secrets/db_app_url") as error:
        load_settings(tmp_path)
    assert "geheim" not in all_the_text(error)


def test_an_environment_variable_is_never_a_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_APP_URL", ADDRESS.replace("geheim", "from_the_environment"))
    with pytest.raises(SettingsError, match="secrets/db_app_url"):
        load_settings(tmp_path)
    (tmp_path / "db_app_url").write_text(ADDRESS)
    settings = load_settings(tmp_path)
    assert settings.db_app_url.get_secret_value() == ADDRESS
    assert "geheim" not in repr(settings)


def all_the_text(error: pytest.ExceptionInfo[SettingsError]) -> str:
    """Everything that Python prints when the server can't start."""
    return "".join(traceback.format_exception(error.value))
