import traceback

import pytest

from enclave.config import SettingsError, load_settings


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
    # All the text that the server prints when it can't start
    assert "geheim" not in "".join(traceback.format_exception(error.value))
