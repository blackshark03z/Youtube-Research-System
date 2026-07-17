from __future__ import annotations

import json
from pathlib import Path

from .shared.config import load_config
from .shared.retry.policy import RetryPolicy
from .shared.time.utc import parse_utc
from .shared.schemas import SchemaRegistry
from .shared.validation.policies import validate_instance
from .shared.youtube_api import PooledYouTubeClient, YouTubeApiClient, resolve_api_keys


def build_youtube_client(*, api_keys: list[str] | None, config_path: str | None, allow_legacy_file: bool = True) -> PooledYouTubeClient:
    config = load_config(config_path=config_path)
    keys = resolve_api_keys(
        explicit=api_keys,
        config_path=config_path,
        legacy_key_file=Path("youtube_api_key.txt"),
        allow_legacy_file=allow_legacy_file,
    )

    def factory(key: str) -> YouTubeApiClient:
        return YouTubeApiClient(
            key,
            timeout_seconds=config.api_timeout_seconds,
            retry_policy=RetryPolicy(max_attempts=config.retry_attempts, backoff_seconds=config.retry_backoff_seconds),
            user_agent=config.user_agent,
        )

    return PooledYouTubeClient(keys, client_factory=factory)


def parse_anchor(value: str | None):
    return parse_utc(value) if value else None


def load_domain_profile_reference(path: str | None) -> dict[str, str] | None:
    if not path:
        return None
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("domain profile reference must be a JSON object")
    if value.get("schema_name") == "domain_profile_reference":
        validate_instance(SchemaRegistry.from_repository(), "domain_profile_reference", value)
    required = ("domain_profile_id", "domain_profile_version", "domain_type", "profile_location")
    missing = [key for key in required if not value.get(key)]
    if missing:
        raise ValueError(f"domain profile reference is missing: {', '.join(missing)}")
    return {key: str(value[key]) for key in required}
