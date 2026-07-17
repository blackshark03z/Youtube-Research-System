from __future__ import annotations

import json
import logging
from typing import Any, TextIO

from ..secrets.safety import redact, redact_url


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, dict):
            record.args = redact(record.args)
        elif isinstance(record.args, tuple):
            record.args = tuple(redact(value) for value in record.args)
        if isinstance(record.msg, str) and "http" in record.msg and "?" in record.msg:
            record.msg = " ".join(redact_url(part) if part.startswith("http") else part for part in record.msg.split())
        return True


class JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for name in ("research_run_id", "channel_id", "content_project_id", "reason_code"):
            if hasattr(record, name):
                payload[name] = getattr(record, name)
        return json.dumps(redact(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_logger(name: str, *, stream: TextIO | None = None, json_lines: bool = False, level: int = logging.INFO) -> logging.Logger:
    logger = logging.Logger(name, level=level)
    handler = logging.StreamHandler(stream)
    handler.addFilter(RedactionFilter())
    handler.setFormatter(JsonLineFormatter() if json_lines else logging.Formatter("%(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger

