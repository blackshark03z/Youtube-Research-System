from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    api_timeout_seconds: int = 30
    retry_attempts: int = 4
    retry_backoff_seconds: float = 2.0
    cache_dir: Path | None = Path("cache/youtube")
    cache_enabled: bool = True
    user_agent: str = "research-system/0.2.0"

    def redacted(self) -> dict[str, object]:
        return {
            "api_timeout_seconds": self.api_timeout_seconds,
            "retry_attempts": self.retry_attempts,
            "retry_backoff_seconds": self.retry_backoff_seconds,
            "cache_dir": str(self.cache_dir) if self.cache_dir else None,
            "cache_enabled": self.cache_enabled,
            "user_agent": self.user_agent,
        }


def _file_values(path: Path | None) -> dict[str, object]:
    if path is None:
        return {}
    if not path.exists():
        raise ConfigError(f"config file does not exist: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"could not read config file: {path}") from exc
    if not isinstance(data, dict):
        raise ConfigError("config file root must be an object")
    return data


def _value(explicit: Mapping[str, object], env: Mapping[str, str], file_values: Mapping[str, object], key: str, env_key: str, default: object) -> object:
    if key in explicit and explicit[key] is not None:
        return explicit[key]
    if env_key in env and env[env_key] != "":
        return env[env_key]
    if key in file_values and file_values[key] is not None:
        return file_values[key]
    return default


def _as_int(value: object, name: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if parsed < 0:
        raise ConfigError(f"{name} must be non-negative")
    return parsed


def _as_bool(value: object, name: str) -> bool:
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be a boolean")


def load_config(*, explicit: Mapping[str, object] | None = None, env: Mapping[str, str] | None = None, config_path: Path | str | None = None) -> Config:
    explicit = explicit or {}
    env = env or os.environ
    config_path_value = config_path or env.get("RESEARCH_SYSTEM_CONFIG_FILE")
    file_values = _file_values(Path(config_path_value) if config_path_value else None)
    cache_dir_value = _value(explicit, env, file_values, "cache_dir", "RESEARCH_SYSTEM_CACHE_DIR", "cache/youtube")
    cache_dir = Path(str(cache_dir_value)) if cache_dir_value else None
    config = Config(
        api_timeout_seconds=_as_int(_value(explicit, env, file_values, "api_timeout_seconds", "RESEARCH_SYSTEM_API_TIMEOUT_SECONDS", 30), "api_timeout_seconds"),
        retry_attempts=_as_int(_value(explicit, env, file_values, "retry_attempts", "RESEARCH_SYSTEM_RETRY_ATTEMPTS", 4), "retry_attempts"),
        retry_backoff_seconds=float(_value(explicit, env, file_values, "retry_backoff_seconds", "RESEARCH_SYSTEM_RETRY_BACKOFF_SECONDS", 2.0)),
        cache_dir=cache_dir,
        cache_enabled=_as_bool(_value(explicit, env, file_values, "cache_enabled", "RESEARCH_SYSTEM_CACHE_ENABLED", True), "cache_enabled"),
        user_agent=str(_value(explicit, env, file_values, "user_agent", "RESEARCH_SYSTEM_USER_AGENT", "research-system/0.2.0")),
    )
    if config.api_timeout_seconds == 0:
        raise ConfigError("api_timeout_seconds must be greater than zero")
    return config


def resolve_api_key(*, explicit: str | None = None, env: Mapping[str, str] | None = None, key_file: Path | str | None = None, allow_legacy_file: bool = True) -> str:
    env = env or os.environ
    candidates = [explicit, env.get("YOUTUBE_API_KEY")]
    if allow_legacy_file and key_file is not None:
        path = Path(key_file)
        if path.exists():
            candidates.append(path.read_text(encoding="utf-8").strip())
    for candidate in candidates:
        if candidate and candidate.strip():
            return candidate.strip()
    raise ConfigError("YouTube API key is not configured")
