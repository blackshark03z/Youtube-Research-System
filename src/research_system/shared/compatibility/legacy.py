from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class LegacyImportResult:
    target_schema: str
    payload: dict[str, Any]
    legacy_extra_fields: dict[str, Any]
    warnings: tuple[str, ...] = ()


class LegacyAdapter(Protocol):
    source_format: str
    target_schema: str

    def import_payload(self, source: dict[str, Any]) -> LegacyImportResult: ...


class LegacyMappingRegistry:
    def __init__(self) -> None:
        self._mappings: dict[str, tuple[str, str]] = {}

    def register(self, command: str, module: str, status: str = "PLANNED") -> None:
        self._mappings[command] = (module, status)

    def lookup(self, command: str) -> tuple[str, str]:
        return self._mappings[command]

    def as_dict(self) -> dict[str, dict[str, str]]:
        return {command: {"target_module": module, "status": status} for command, (module, status) in sorted(self._mappings.items())}


def retain_extra_fields(source: dict[str, Any], known_fields: set[str]) -> dict[str, Any]:
    return {name: deepcopy(value) for name, value in source.items() if name not in known_fields}


def deprecation_message(command: str, replacement: str, *, enabled: bool = False) -> str | None:
    if not enabled:
        return None
    return f"{command} is deprecated; use {replacement}."

