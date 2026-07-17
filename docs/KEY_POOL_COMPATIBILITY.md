# API Key Pool Compatibility

Owner: `research_system.shared.youtube_api.key_pool`

Precedence is repeated explicit CLI values, `YOUTUBE_API_KEYS`, `YOUTUBE_API_KEY`, config JSON (`youtube_api_keys` or `youtube_api_key`), then `youtube_api_key.txt` only when the compatibility path permits it. Values are trimmed and deduplicated in first-seen order.

Selection starts deterministically at index `0`. Rotation is bounded to one attempt per unique key for a request. Rotation categories are `quota`, `invalid_key`, `rate_limit`, and `forbidden`; malformed requests, local errors, schema errors, and non-rotatable API errors are raised immediately. Shared-client retry completes before pool rotation, keeping request retry distinct from key rotation.

Diagnostics expose only pool indices and reason codes. They never expose key content. Exhaustion raises `KeyPoolExhausted` with attempted-key count only. No key is serialized into manifests, artifacts, cache metadata, tests, or logs.

Legacy key-file support is enabled by wrappers and available to the source-checkout CLI for compatibility. The file remains ignored by Git and is never copied from canonical sources.
