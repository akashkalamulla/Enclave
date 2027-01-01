"""Locks the small secrets that the server must be able to read again, like the key of the authenticator app.

Never for the owner's files and their names: those are locked in the browser, and the server can't open them.
"""

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import SecretStr

KEY_LENGTH = 32

# Format 1, one part after the other:
#   1 byte    the number of the format
#   12 bytes  a random number, used once
#   48 bytes  the data key, locked with the key of the server
#   12 bytes  a random number, used once
#   the rest  the secret, locked with the data key
# Each secret has its own data key. So a new key for the server only has to lock the data keys again
_FORMAT = b"\x01"
_NONCE = 12
_TAG = 16
_LOCKED_KEY = KEY_LENGTH + _TAG


class CannotOpen(Exception):
    """It was locked with another key or for another purpose, or somebody changed it."""


class ServerKey:
    """The key from secrets/server_master_key. ValueError if the text is not 32 bytes in base64."""

    def __init__(self, text: SecretStr) -> None:
        self._lock = AESGCM(_key_from(text))

    def seal(self, secret: bytes, purpose: str) -> bytes:
        """Lock it. Only the same purpose opens it again, so nobody can swap two locked secrets."""
        data_key = AESGCM.generate_key(bit_length=KEY_LENGTH * 8)
        checked = _FORMAT + purpose.encode()
        return _FORMAT + _locked(self._lock, data_key, checked) + _locked(AESGCM(data_key), secret, checked)

    def unseal(self, sealed: bytes, purpose: str) -> bytes:
        if sealed[:1] != _FORMAT:
            raise CannotOpen("This format is not known")
        checked = _FORMAT + purpose.encode()
        end_of_key = 1 + _NONCE + _LOCKED_KEY
        data_key = _opened(self._lock, sealed[1:end_of_key], checked)
        return _opened(AESGCM(data_key), sealed[end_of_key:], checked)


def _key_from(text: SecretStr) -> bytes:
    try:
        key = base64.b64decode(text.get_secret_value(), validate=True)
    except binascii.Error, ValueError:
        key = b""
    if len(key) != KEY_LENGTH:
        raise ValueError(f"it must be {KEY_LENGTH} bytes, written in base64")
    return key


def _locked(lock: AESGCM, text: bytes, checked: bytes) -> bytes:
    nonce = os.urandom(_NONCE)
    return nonce + lock.encrypt(nonce, text, checked)


def _opened(lock: AESGCM, locked: bytes, checked: bytes) -> bytes:
    if len(locked) < _NONCE + _TAG:
        raise CannotOpen("A part is missing")
    try:
        return lock.decrypt(locked[:_NONCE], locked[_NONCE:], checked)
    except InvalidTag:
        raise CannotOpen("Another key or another purpose, or it was changed") from None
