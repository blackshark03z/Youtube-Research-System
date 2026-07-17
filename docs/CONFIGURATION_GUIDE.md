# Configuration Guide

Start from `.env.example` and `config/research_system.example.json`. Never put real credentials in either tracked file.

YouTube key precedence is repeated `--api-key`, `YOUTUBE_API_KEYS`, `YOUTUBE_API_KEY`, config JSON, then ignored legacy compatibility files. Multiple environment keys are comma-separated. Cache, timeout, retry, and user-agent settings are runtime concerns and do not belong in canonical artifacts.

Offline tests and fixture acceptance require no key. Live acceptance reads keys only from the current process environment and scans generated outputs before reporting success.

Portable configuration uses relative paths. Keep secrets under an operator-controlled location outside the repository and workspace exports.
