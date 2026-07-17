from __future__ import annotations

import io
import json
import logging
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from research_system.shared.config import ConfigError, load_config, resolve_api_key
from research_system.shared.logging import build_logger
from research_system.shared.secrets import contains_secret_fields, redact, redact_url, validate_no_secret_fields


class ConfigSecretLoggingTests(unittest.TestCase):
    def test_01_config_precedence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps({"api_timeout_seconds": 10, "retry_attempts": 2}), encoding="utf-8")
            config = load_config(explicit={"api_timeout_seconds": 40}, env={"RESEARCH_SYSTEM_API_TIMEOUT_SECONDS": "30", "RESEARCH_SYSTEM_RETRY_ATTEMPTS": "3"}, config_path=path)
            self.assertEqual(40, config.api_timeout_seconds)
            self.assertEqual(3, config.retry_attempts)

    def test_02_missing_config_file(self):
        with self.assertRaises(ConfigError):
            load_config(config_path="missing-config.json", env={})

    def test_03_invalid_config_value(self):
        with self.assertRaises(ConfigError):
            load_config(explicit={"api_timeout_seconds": "bad"}, env={})

    def test_04_config_is_immutable(self):
        config = load_config(env={})
        with self.assertRaises(FrozenInstanceError):
            config.retry_attempts = 99  # type: ignore[misc]

    def test_05_config_boolean_parsing(self):
        self.assertFalse(load_config(env={"RESEARCH_SYSTEM_CACHE_ENABLED": "false"}).cache_enabled)
        with self.assertRaises(ConfigError):
            load_config(env={"RESEARCH_SYSTEM_CACHE_ENABLED": "maybe"})

    def test_06_api_key_precedence_and_legacy_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "youtube_api_key.txt"
            path.write_text("legacy-key", encoding="utf-8")
            self.assertEqual("explicit-key", resolve_api_key(explicit="explicit-key", env={"YOUTUBE_API_KEY": "env-key"}, key_file=path))
            self.assertEqual("env-key", resolve_api_key(env={"YOUTUBE_API_KEY": "env-key"}, key_file=path))
            self.assertEqual("legacy-key", resolve_api_key(env={}, key_file=path))

    def test_07_missing_api_key(self):
        with self.assertRaises(ConfigError):
            resolve_api_key(env={})

    def test_08_secret_redaction_recursive(self):
        value = {"api_key": "secret", "nested": {"refreshToken": "secret", "safe": 1}}
        self.assertTrue(contains_secret_fields(value))
        self.assertEqual("[REDACTED]", redact(value)["api_key"])
        self.assertEqual("[REDACTED]", redact(value)["nested"]["refreshToken"])

    def test_09_secret_field_artifact_rejection(self):
        for alias in ("api_key", "access_token", "refreshToken", "client-secret", "authorization", "authorization_header", "cookie", "session_token"):
            with self.subTest(alias=alias):
                with self.assertRaises(ValueError):
                    validate_no_secret_fields({"nested": {alias: "value"}})

    def test_10_url_redaction(self):
        clean = redact_url("https://example.test/videos?part=snippet&key=real-secret&api_key=other")
        self.assertNotIn("real-secret", clean)
        self.assertNotIn("other", clean)
        self.assertIn("part=snippet", clean)

    def test_11_structured_logging_redaction(self):
        stream = io.StringIO()
        logger = build_logger("test", stream=stream, json_lines=True, level=logging.DEBUG)
        logger.info("payload=%s", {"api_key": "real-secret", "safe": "ok"})
        output = stream.getvalue()
        self.assertNotIn("real-secret", output)
        self.assertIn("REDACTED", output)

    def test_12_redacted_config_has_no_secret_fields(self):
        representation = load_config(env={}).redacted()
        validate_no_secret_fields(representation)

