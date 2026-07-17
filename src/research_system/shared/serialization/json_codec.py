from __future__ import annotations

import json
from typing import Any


def deterministic_dumps(value: Any, *, newline: bool = True) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return text + ("\n" if newline else "")


def deterministic_json_bytes(value: Any) -> bytes:
    return deterministic_dumps(value).encode("utf-8")


def round_trip(value: Any) -> Any:
    return json.loads(deterministic_dumps(value))

