"""The PIN lock for secret codes (passwords, API keys).

A secret is locked twice over. Windows DPAPI (CryptProtectData) ties it to this Windows account, and a key made
from the PIN (scrypt, slow on purpose) goes in as DPAPI's extra secret. So a copied t-notes.db opens nowhere else,
and on this PC the PIN is still needed. The PIN itself is never stored, only a small check value locked with it.
Nothing to install: ctypes and hashlib come with Python.

On a Mac a random key in the user's Keychain (through keyring) takes DPAPI's place: the secret is encrypted with a
key made from both (HMAC-SHA256 in counter mode, with an HMAC check), so again a copied t-notes.db opens nowhere
else, and the PIN is still needed. A test copy (T_NOTES_HOME) keeps its key under a Keychain name of its own.
"""
from __future__ import annotations

import ctypes
import hashlib
import hmac
import os
import sys
import time
import unicodedata

if sys.platform == "win32":
    from ctypes import wintypes

IS_MAC = sys.platform == "darwin"
AVAILABLE = sys.platform == "win32" or IS_MAC
KEYCHAIN_SERVICE = "T-Notes" + (f" test {hashlib.sha1(os.environ['T_NOTES_HOME'].encode()).hexdigest()[:10]}"
                                if os.environ.get("T_NOTES_HOME") else "")
KEYCHAIN_ACCOUNT = "secret codes key"
MAC_MAGIC = b"TNm1"
MIN_PIN = 4
IDLE_SECONDS = 5 * 60           # unlocked secrets lock again after 5 minutes without use
CHECK = b"T-Notes PIN check v1"
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}
CRYPTPROTECT_UI_FORBIDDEN = 0x01


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]       # DWORD, pointer


if sys.platform == "win32":
    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _crypt32.CryptProtectData.argtypes = [ctypes.POINTER(_Blob), wintypes.LPCWSTR, ctypes.POINTER(_Blob),
                                          ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob),
                                            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p


def _blob(data: bytes) -> tuple[_Blob, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _take(blob: _Blob) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        _kernel32.LocalFree(ctypes.cast(blob.pbData, ctypes.c_void_p))


def _mac_machine_key(make: bool = True) -> bytes | None:
    """The Mac's half of the lock: a random key in the user's Keychain (made the first time)."""
    import keyring
    value = keyring.get_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT)
    if not value and make:
        value = os.urandom(32).hex()
        keyring.set_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT, value)
    return bytes.fromhex(value) if value else None


def forget_mac_key() -> None:
    """Takes a test copy's key out of the Keychain again (the tests)."""
    import keyring
    try:
        keyring.delete_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT)
    except Exception:  # noqa: BLE001 - not there
        pass


def _mac_keys(machine: bytes, entropy: bytes) -> tuple[bytes, bytes]:
    key = hmac.new(machine, b"T-Notes secret codes" + entropy, hashlib.sha256).digest()
    return hmac.new(key, b"encrypt", hashlib.sha256).digest(), hmac.new(key, b"check", hashlib.sha256).digest()


def _mac_stream(key: bytes, nonce: bytes, length: int) -> bytes:
    blocks = [hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
              for counter in range((length + 31) // 32)]
    return b"".join(blocks)[:length]


def _mac_protect(data: bytes, entropy: bytes) -> bytes:
    secret, check = _mac_keys(_mac_machine_key(), entropy)
    nonce = os.urandom(16)
    locked = bytes(a ^ b for a, b in zip(data, _mac_stream(secret, nonce, len(data))))
    return MAC_MAGIC + nonce + locked + hmac.new(check, MAC_MAGIC + nonce + locked, hashlib.sha256).digest()


def _mac_unprotect(data: bytes, entropy: bytes) -> bytes | None:
    if len(data) < 52 or not data.startswith(MAC_MAGIC):
        return None
    machine = _mac_machine_key(make=False)
    if machine is None:
        return None
    secret, check = _mac_keys(machine, entropy)
    nonce, locked, tag = data[4:20], data[20:-32], data[-32:]
    if not hmac.compare_digest(tag, hmac.new(check, MAC_MAGIC + nonce + locked, hashlib.sha256).digest()):
        return None
    return bytes(a ^ b for a, b in zip(locked, _mac_stream(secret, nonce, len(locked))))


def protect(data: bytes, entropy: bytes) -> bytes:
    if IS_MAC:
        try:
            return _mac_protect(data, entropy)
        except Exception as error:  # noqa: BLE001 - the Keychain said no
            raise OSError(f"the Keychain couldn't be used: {error}") from error
    plain, keep_plain = _blob(data)
    extra, keep_extra = _blob(entropy)
    out = _Blob()
    if not _crypt32.CryptProtectData(ctypes.byref(plain), "T-Notes", ctypes.byref(extra), None, None,
                                     CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        raise OSError(ctypes.get_last_error(), "CryptProtectData failed")
    return _take(out)


def unprotect(data: bytes, entropy: bytes) -> bytes | None:
    """The original bytes, or None when the PIN key (entropy) or the Windows account (the Mac's Keychain key)
    doesn't fit."""
    if IS_MAC:
        try:
            return _mac_unprotect(data, entropy)
        except Exception:  # noqa: BLE001 - the Keychain said no
            return None
    locked, keep_locked = _blob(data)
    extra, keep_extra = _blob(entropy)
    out = _Blob()
    if not _crypt32.CryptUnprotectData(ctypes.byref(locked), None, ctypes.byref(extra), None, None,
                                       CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        return None
    return _take(out)


def derive(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(unicodedata.normalize("NFC", pin).encode("utf-8"), salt=salt, **SCRYPT)


class Vault:
    """Holds the PIN key while the secrets are unlocked. store: a store.Store (meta pin_salt, pin_check)."""

    def __init__(self, store, idle_seconds: float = IDLE_SECONDS):
        self.store = store
        self.idle_seconds = idle_seconds
        self._key: bytes | None = None
        self._used = 0.0

    def has_pin(self) -> bool:
        return self.store.get_meta("pin_salt") is not None and self.store.get_meta("pin_check") is not None

    def is_unlocked(self) -> bool:
        if self._key is not None and time.monotonic() - self._used > self.idle_seconds:
            self.lock()
        return self._key is not None

    def touch(self) -> None:
        """A secret was just used: the 5 minutes start again."""
        self._used = time.monotonic()

    def lock(self) -> None:
        self._key = None

    def create(self, pin: str) -> None:
        """Makes the first PIN (or a new one after reset())."""
        salt = os.urandom(16)
        key = derive(pin, salt)
        check = protect(CHECK, key)
        with self.store.transaction():
            self.store.set_meta("pin_salt", salt)
            self.store.set_meta("pin_check", check)
        self._key = key
        self.touch()

    def unlock(self, pin: str) -> bool:
        salt, check = self.store.get_meta("pin_salt"), self.store.get_meta("pin_check")
        if salt is None or check is None:
            return False
        key = derive(pin, bytes(salt))
        if unprotect(bytes(check), key) != CHECK:
            return False
        self._key = key
        self.touch()
        return True

    def encrypt(self, text: str) -> bytes:
        if not self.is_unlocked():
            raise PermissionError("the secrets are locked")
        self.touch()
        return protect(text.encode("utf-8"), self._key)

    def decrypt(self, data: bytes) -> str | None:
        if not self.is_unlocked():
            raise PermissionError("the secrets are locked")
        self.touch()
        plain = unprotect(bytes(data), self._key)
        return None if plain is None else plain.decode("utf-8")

    def change(self, new_pin: str) -> None:
        """Locks every secret again with a new PIN. Needs the secrets unlocked with the current PIN."""
        if not self.is_unlocked():
            raise PermissionError("the secrets are locked")
        salt = os.urandom(16)
        key = derive(new_pin, salt)
        with self.store.transaction():
            for row in self.store.locked_codes():
                plain = unprotect(bytes(row["locked"]), self._key)
                if plain is None:
                    raise ValueError(f"code {row['id']} can't be opened with the current PIN")
                self.store.set_locked(row["id"], protect(plain, key))
            self.store.set_meta("pin_salt", salt)
            self.store.set_meta("pin_check", protect(CHECK, key))
        self._key = key
        self.touch()

    def reset(self) -> int:
        """Forgot the PIN: deletes the locked codes (nobody can open them any more) and the PIN.
        Returns how many codes were deleted."""
        with self.store.transaction():
            count = self.store.delete_locked_codes()
            self.store.delete_meta("pin_salt")
            self.store.delete_meta("pin_check")
        self._key = None
        return count
