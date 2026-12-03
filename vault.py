"""The PIN lock for secret codes (passwords, API keys).

A secret is locked twice over. Windows DPAPI (CryptProtectData) ties it to this Windows account, and a key made
from the PIN (scrypt, slow on purpose) goes in as DPAPI's extra secret. So a copied t-notes.db opens nowhere else,
and on this PC the PIN is still needed. The PIN itself is never stored, only a small check value locked with it.
Nothing to install: ctypes and hashlib come with Python.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import time
import unicodedata
from ctypes import wintypes

AVAILABLE = sys.platform == "win32"
MIN_PIN = 4
IDLE_SECONDS = 5 * 60           # unlocked secrets lock again after 5 minutes without use
CHECK = b"T-Notes PIN check v1"
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}
CRYPTPROTECT_UI_FORBIDDEN = 0x01


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


if AVAILABLE:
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


def protect(data: bytes, entropy: bytes) -> bytes:
    plain, keep_plain = _blob(data)
    extra, keep_extra = _blob(entropy)
    out = _Blob()
    if not _crypt32.CryptProtectData(ctypes.byref(plain), "T-Notes", ctypes.byref(extra), None, None,
                                     CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        raise OSError(ctypes.get_last_error(), "CryptProtectData failed")
    return _take(out)


def unprotect(data: bytes, entropy: bytes) -> bytes | None:
    """The original bytes, or None when the PIN key (entropy) or the Windows account doesn't fit."""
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
