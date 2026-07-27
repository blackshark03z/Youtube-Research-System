from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from typing import Protocol


TARGET_NAME = "ResearchSystem/PublicYouTubeDataApiKey"


class CredentialStore(Protocol):
    def save(self, value: str) -> None: ...
    def exists(self) -> bool: ...
    def read_value(self) -> str: ...
    def delete(self) -> None: ...


class CredentialStoreError(RuntimeError):
    pass


class MemoryCredentialStore:
    def __init__(self, value: str | None = None):
        self._value = value

    def save(self, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise CredentialStoreError("Public API credential is empty.")
        self._value = value.strip()

    def exists(self) -> bool:
        return bool(self._value)

    def read_value(self) -> str:
        if not self._value:
            raise CredentialStoreError("Public API credential is not configured.")
        return self._value

    def delete(self) -> None:
        self._value = None


if os.name == "nt":
    class _CREDENTIALW(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]


class WindowsCredentialStore:
    """Store the Research public API key in Windows Credential Manager."""

    def __init__(self, target_name: str = TARGET_NAME):
        if os.name != "nt":
            raise CredentialStoreError("Windows Credential Manager is unavailable.")
        self.target_name = target_name
        self._api = ctypes.windll.Advapi32
        self._api.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), wintypes.DWORD]
        self._api.CredWriteW.restype = wintypes.BOOL
        self._api.CredReadW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
        self._api.CredReadW.restype = wintypes.BOOL
        self._api.CredDeleteW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        self._api.CredDeleteW.restype = wintypes.BOOL
        self._api.CredFree.argtypes = [ctypes.c_void_p]
        self._api.CredFree.restype = None

    def save(self, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise CredentialStoreError("Public API credential is empty.")
        encoded = value.strip().encode("utf-16-le")
        blob = (ctypes.c_ubyte * len(encoded)).from_buffer_copy(encoded)
        credential = _CREDENTIALW()
        credential.Type = 1
        credential.TargetName = self.target_name
        credential.CredentialBlobSize = len(encoded)
        credential.CredentialBlob = ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte))
        credential.Persist = 2
        credential.UserName = "Research System"
        if not self._api.CredWriteW(ctypes.byref(credential), 0):
            raise CredentialStoreError("Windows Credential Manager rejected the credential.")

    def _read_raw(self) -> tuple[ctypes.c_void_p, _CREDENTIALW] | None:
        pointer = ctypes.c_void_p()
        if not self._api.CredReadW(self.target_name, 1, 0, ctypes.byref(pointer)):
            return None
        return pointer, ctypes.cast(pointer, ctypes.POINTER(_CREDENTIALW)).contents

    def exists(self) -> bool:
        raw = self._read_raw()
        if raw is None:
            return False
        pointer, credential = raw
        try:
            return bool(credential.CredentialBlob and credential.CredentialBlobSize)
        finally:
            self._api.CredFree(pointer)

    def read_value(self) -> str:
        raw = self._read_raw()
        if raw is None:
            raise CredentialStoreError("Public API credential is not configured.")
        pointer, credential = raw
        try:
            data = ctypes.string_at(credential.CredentialBlob, credential.CredentialBlobSize)
            return data.decode("utf-16-le")
        finally:
            self._api.CredFree(pointer)

    def delete(self) -> None:
        self._api.CredDeleteW(self.target_name, 1, 0)
