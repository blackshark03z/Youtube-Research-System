from __future__ import annotations

import re
from copy import deepcopy
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


SECRET_ALIASES = {
    "apikey",
    "accesstoken",
    "refreshtoken",
    "clientsecret",
    "authorization",
    "authorizationheader",
    "cookie",
    "sessiontoken",
}


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def contains_secret_fields(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_key(str(name)) in SECRET_ALIASES or contains_secret_fields(child) for name, child in value.items())
    if isinstance(value, list):
        return any(contains_secret_fields(child) for child in value)
    return False


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {name: "[REDACTED]" if _key(str(name)) in SECRET_ALIASES else redact(child) for name, child in value.items()}
    if isinstance(value, list):
        return [redact(child) for child in value]
    return deepcopy(value)


def validate_no_secret_fields(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for name, child in value.items():
            if _key(str(name)) in SECRET_ALIASES:
                raise ValueError(f"{path}.{name}: secret-like field is forbidden")
            validate_no_secret_fields(child, f"{path}.{name}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            validate_no_secret_fields(child, f"{path}[{index}]")


def redact_url(url: str) -> str:
    parts = urlsplit(url)
    query = [(name, "[REDACTED]" if _key(name) in SECRET_ALIASES or name.lower() == "key" else value) for name, value in parse_qsl(parts.query, keep_blank_values=True)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
