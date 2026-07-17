# Configuration Guide

## Precedence

```text
explicit runtime argument
-> environment variable
-> JSON config file
-> documented default
```

## Environment Variables

| Variable | Meaning | Default |
|---|---|---|
| `YOUTUBE_API_KEY` | Compatibility API key input | none |
| `RESEARCH_SYSTEM_CONFIG_FILE` | JSON config location | none |
| `RESEARCH_SYSTEM_API_TIMEOUT_SECONDS` | HTTP timeout | `30` |
| `RESEARCH_SYSTEM_RETRY_ATTEMPTS` | Total attempts | `4` |
| `RESEARCH_SYSTEM_RETRY_BACKOFF_SECONDS` | Initial backoff | `2.0` |
| `RESEARCH_SYSTEM_CACHE_DIR` | Generic cache location | `cache/youtube` |
| `RESEARCH_SYSTEM_CACHE_ENABLED` | Enable/disable cache | `true` |
| `RESEARCH_SYSTEM_USER_AGENT` | HTTP user agent | `research-system/0.1.0` |

Use `.env.example` only as a field list. Shared Core does not parse or copy `.env` files.

## API Key Compatibility

Recommended:

1. explicit runtime value supplied by a secure caller;
2. `YOUTUBE_API_KEY` environment variable.

Legacy wrappers may pass a `youtube_api_key.txt` path to `resolve_api_key`. The new repository does not search for this file automatically, copy it, log it, or persist its contents. Wrappers should emit a migration warning only after Phase 4 is available.

## Config File

See `config/research_system.example.json`. The config object is immutable and its redacted representation contains no API key.

