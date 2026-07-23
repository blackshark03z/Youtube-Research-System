from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping


PROVIDER_ID = "google_gemini_grounded_search"
MODEL_ID = "gemini-2.5-pro"
CREDENTIAL_ENV = "RESEARCH_GEMINI_API_KEY"
LIVE_ENABLED_ENV = "RESEARCH_PROVIDER_LIVE_ENABLED"
LIVE_ENABLED_VALUE = "YES"
API_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{MODEL_ID}:generateContent"
)
TIMEOUT_SECONDS = 45
MAX_RESPONSE_BYTES = 1024 * 1024
QUESTION_SCOPE = "question:historical_mechanisms"


class GeminiProviderError(RuntimeError):
    def __init__(self, code: str, message: str, *, request_started: bool):
        super().__init__(message)
        self.code = code
        self.message = message
        self.request_started = request_started


@dataclass(frozen=True)
class ProviderResponse:
    structured_payload: dict[str, Any]
    grounded_sources: tuple[dict[str, str], ...]
    response_sha256: str
    response_size_bytes: int


Transport = Callable[[str, bytes, Mapping[str, str], int, int], bytes]


def _default_transport(
    url: str,
    body: bytes,
    headers: Mapping[str, str],
    timeout_seconds: int,
    max_response_bytes: int,
) -> bytes:
    request = urllib.request.Request(
        url,
        data=body,
        headers=dict(headers),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            payload = response.read(max_response_bytes + 1)
    except urllib.error.HTTPError as exc:
        raise GeminiProviderError(
            "PROVIDER_HTTP_ERROR",
            f"Gemini returned HTTP status {exc.code}.",
            request_started=True,
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GeminiProviderError(
            "PROVIDER_TRANSPORT_ERROR",
            "Gemini request failed after dispatch; recovery is required.",
            request_started=True,
        ) from exc
    if len(payload) > max_response_bytes:
        raise GeminiProviderError(
            "PROVIDER_RESPONSE_TOO_LARGE",
            "Gemini response exceeded the configured byte limit.",
            request_started=True,
        )
    return payload


def build_structured_evidence_prompt(source_item_limit: int) -> str:
    return (
        "Research only the authorized scope question:historical_mechanisms. "
        "Find documented institutional, financial, and personal-loyalty mechanisms "
        "that led Roman soldiers to follow individual generals. Return JSON only, "
        "not Markdown and not an essay. The top-level object must contain "
        "evidence_items, unsupported_findings, and unresolved_gaps arrays. Return "
        f"at most {source_item_limit} evidence_items. Every evidence item must have "
        "source_url, source_title, publisher, publication_date, source_type, "
        "supported_finding, question_scope, confidence_or_limitation, citation_id, "
        "support_status, and claim_classification. question_scope must be exactly "
        "question:historical_mechanisms; support_status must be "
        "SUPPORTED_BY_SOURCE; claim_classification must be DOCUMENTED_MECHANISM. "
        "Use only URLs returned by grounded search and put unsourced or uncertain "
        "claims in unsupported_findings. Each unsupported finding must contain "
        "finding and reason. Each unresolved gap must contain gap and reason."
    )


class GeminiGroundedSearchClient:
    provider_id = PROVIDER_ID
    model_id = MODEL_ID

    def __init__(
        self,
        api_key: str,
        *,
        transport: Transport | None = None,
        timeout_seconds: int = TIMEOUT_SECONDS,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
    ):
        if not isinstance(api_key, str) or not api_key.strip():
            raise GeminiProviderError(
                "RESEARCH_CREDENTIAL_REQUIRED",
                f"{CREDENTIAL_ENV} must be present.",
                request_started=False,
            )
        self._api_key = api_key.strip()
        self._transport = transport or _default_transport
        self.timeout_seconds = timeout_seconds
        self.max_response_bytes = max_response_bytes
        self.request_count = 0

    def acquire(self, *, question_scope: str, source_item_limit: int) -> ProviderResponse:
        if question_scope != QUESTION_SCOPE:
            raise GeminiProviderError(
                "PROVIDER_SCOPE_INVALID",
                f"The adapter accepts only {QUESTION_SCOPE}.",
                request_started=False,
            )
        if (
            isinstance(source_item_limit, bool)
            or not isinstance(source_item_limit, int)
            or not 1 <= source_item_limit <= 10
        ):
            raise GeminiProviderError(
                "PROVIDER_LIMIT_INVALID",
                "source_item_limit must be between 1 and 10.",
                request_started=False,
            )
        request_body = json.dumps(
            {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": build_structured_evidence_prompt(
                                    source_item_limit
                                )
                            }
                        ],
                    }
                ],
                "tools": [{"google_search": {}}],
                "generationConfig": {
                    "temperature": 0,
                    "maxOutputTokens": 8192,
                    "responseMimeType": "application/json",
                },
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "research-system/1.0",
            "x-goog-api-key": self._api_key,
        }
        self.request_count += 1
        try:
            raw = self._transport(
                API_ENDPOINT,
                request_body,
                headers,
                self.timeout_seconds,
                self.max_response_bytes,
            )
        except GeminiProviderError:
            raise
        except Exception as exc:
            raise GeminiProviderError(
                "PROVIDER_TRANSPORT_ERROR",
                "Gemini request failed after dispatch; recovery is required.",
                request_started=True,
            ) from exc
        if not isinstance(raw, bytes):
            raise GeminiProviderError(
                "PROVIDER_RESPONSE_INVALID",
                "Gemini transport returned an invalid response type.",
                request_started=True,
            )
        if len(raw) > self.max_response_bytes:
            raise GeminiProviderError(
                "PROVIDER_RESPONSE_TOO_LARGE",
                "Gemini response exceeded the configured byte limit.",
                request_started=True,
            )
        response_hash = hashlib.sha256(raw).hexdigest()
        try:
            envelope = json.loads(raw.decode("utf-8"))
            candidate = envelope["candidates"][0]
            parts = candidate["content"]["parts"]
            text = "".join(
                part["text"]
                for part in parts
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
            structured = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise GeminiProviderError(
                "PROVIDER_RESPONSE_INVALID",
                "Gemini response did not contain the required structured JSON.",
                request_started=True,
            ) from exc
        if not isinstance(structured, dict):
            raise GeminiProviderError(
                "PROVIDER_RESPONSE_INVALID",
                "Gemini structured response must be an object.",
                request_started=True,
            )
        metadata = candidate.get("groundingMetadata") or {}
        chunks = metadata.get("groundingChunks") or []
        grounded_sources: list[dict[str, str]] = []
        for chunk in chunks:
            web = chunk.get("web") if isinstance(chunk, dict) else None
            if not isinstance(web, dict) or not isinstance(web.get("uri"), str):
                continue
            grounded_sources.append(
                {
                    "url": web["uri"],
                    "title": web.get("title") if isinstance(web.get("title"), str) else "",
                }
            )
        return ProviderResponse(
            structured_payload=structured,
            grounded_sources=tuple(grounded_sources),
            response_sha256=response_hash,
            response_size_bytes=len(raw),
        )
