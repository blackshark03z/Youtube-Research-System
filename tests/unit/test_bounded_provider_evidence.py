from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    bounded_provider_evidence,
    bounded_research_foundation,
    channel_profile_registry,
    channel_workflow,
    ui_server,
)
from research_system.content_development.providers import gemini_grounded_search
from research_system.content_development.workspace.legacy_adapter import (
    ensure_workflow_assets,
)
from tests.unit.test_bounded_research_foundation import (
    CHANNEL_ID,
    FIXED_AT,
    PROJECT_ID,
    _command as foundation_command,
    _project_dir,
    _runtime as foundation_runtime,
)


SECRET_SENTINEL = "research-secret-sentinel-do-not-persist"
PROVIDER_FIXED_AT = "2026-07-23T10:00:00+00:00"


def _binding() -> dict[str, str]:
    return {
        "workflow_profile_id": bounded_provider_evidence.WORKFLOW_PROFILE_ID,
        "workflow_version": bounded_provider_evidence.WORKFLOW_VERSION,
        "workflow_definition_sha256": (
            bounded_provider_evidence.WORKFLOW_DEFINITION_SHA256
        ),
    }


def _runtime(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    root, plan = foundation_runtime(tmp_path)
    foundation = bounded_research_foundation.execute_bounded_research_foundation(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        foundation_command(plan),
        now_iso=FIXED_AT,
    )
    return root, foundation


def _command(source_fingerprint: str) -> dict[str, object]:
    return {
        "source_artifact_fingerprint": source_fingerprint,
        "question_scope": bounded_provider_evidence.QUESTION_SCOPE,
        "workflow_binding": _binding(),
        "stage_id": bounded_provider_evidence.STAGE_ID,
        "provider": bounded_provider_evidence.PROVIDER_ID,
        "model": bounded_provider_evidence.MODEL_ID,
        "request_limit": 1,
        "source_item_limit": 10,
        "stop_after_stage": True,
        "production_package": False,
        "authorization": {
            "decision": bounded_provider_evidence.AUTHORIZATION_DECISION,
            "authorized_by": "Owner",
            "authorization_reference": "test:bounded-provider-evidence",
        },
    }


def _environment(*, enabled: bool = True, credential: bool = True) -> dict[str, str]:
    result: dict[str, str] = {}
    if enabled:
        result[gemini_grounded_search.LIVE_ENABLED_ENV] = (
            gemini_grounded_search.LIVE_ENABLED_VALUE
        )
    if credential:
        result[gemini_grounded_search.CREDENTIAL_ENV] = SECRET_SENTINEL
    return result


def _provider_response(*, malformed: bool = False) -> gemini_grounded_search.ProviderResponse:
    payload: dict[str, object]
    if malformed:
        payload = {"evidence_items": "not-an-array"}
    else:
        payload = {
            "evidence_items": [
                {
                    "source_url": "https://example.edu/roman-army",
                    "source_title": "Roman Army Loyalty and Patronage",
                    "publisher": "Example University",
                    "publication_date": "2024-01-15",
                    "source_type": "academic_reference",
                    "supported_finding": (
                        "Commanders used military patronage and material rewards to "
                        "build personal loyalty among soldiers."
                    ),
                    "question_scope": bounded_provider_evidence.QUESTION_SCOPE,
                    "confidence_or_limitation": (
                        "Supports a documented mechanism; period-specific variation remains."
                    ),
                    "citation_id": "grounding-1",
                    "support_status": "SUPPORTED_BY_SOURCE",
                    "claim_classification": "DOCUMENTED_MECHANISM",
                },
                {
                    "source_url": "https://example.edu/roman-army",
                    "source_title": "Duplicate",
                    "publisher": None,
                    "publication_date": None,
                    "source_type": "academic_reference",
                    "supported_finding": "Duplicate finding.",
                    "question_scope": bounded_provider_evidence.QUESTION_SCOPE,
                    "confidence_or_limitation": "Duplicate.",
                    "citation_id": "grounding-1b",
                    "support_status": "SUPPORTED_BY_SOURCE",
                    "claim_classification": "DOCUMENTED_MECHANISM",
                },
                {
                    "source_url": "not a url",
                    "source_title": "Malformed",
                    "publisher": None,
                    "publication_date": None,
                    "source_type": "web",
                    "supported_finding": "Malformed source.",
                    "question_scope": bounded_provider_evidence.QUESTION_SCOPE,
                    "confidence_or_limitation": "Invalid URL.",
                    "citation_id": None,
                    "support_status": "SUPPORTED_BY_SOURCE",
                    "claim_classification": "DOCUMENTED_MECHANISM",
                },
                {
                    "source_url": "",
                    "source_title": "Unsourced",
                    "publisher": None,
                    "publication_date": None,
                    "source_type": "web",
                    "supported_finding": "Claim without source.",
                    "question_scope": bounded_provider_evidence.QUESTION_SCOPE,
                    "confidence_or_limitation": "No source.",
                    "citation_id": None,
                    "support_status": "SUPPORTED_BY_SOURCE",
                    "claim_classification": "DOCUMENTED_MECHANISM",
                },
                {
                    "source_url": "https://example.edu/out-of-scope",
                    "source_title": "Out of Scope",
                    "publisher": "Example University",
                    "publication_date": None,
                    "source_type": "web",
                    "supported_finding": "A modern unrelated claim.",
                    "question_scope": "question:demand_specificity",
                    "confidence_or_limitation": "Wrong scope.",
                    "citation_id": "grounding-2",
                    "support_status": "SUPPORTED_BY_SOURCE",
                    "claim_classification": "DOCUMENTED_MECHANISM",
                },
            ],
            "unsupported_findings": [
                {
                    "finding": "Every Roman soldier followed a general for money alone.",
                    "reason": "The causal statement is not supported by a source.",
                }
            ],
            "unresolved_gaps": [
                {
                    "gap": "Period coverage",
                    "reason": "Evidence does not cover every phase of the Roman Republic.",
                }
            ],
        }
    encoded = json.dumps({"payload": payload}, sort_keys=True).encode("utf-8")
    return gemini_grounded_search.ProviderResponse(
        structured_payload=payload,
        grounded_sources=(
            {
                "url": "https://example.edu/roman-army",
                "title": "Roman Army Loyalty and Patronage",
            },
            {
                "url": "https://example.edu/out-of-scope",
                "title": "Out of Scope",
            },
        ),
        response_sha256=__import__("hashlib").sha256(encoded).hexdigest(),
        response_size_bytes=len(encoded),
    )


class FakeProvider:
    provider_id = bounded_provider_evidence.PROVIDER_ID
    model_id = bounded_provider_evidence.MODEL_ID

    def __init__(
        self,
        response: gemini_grounded_search.ProviderResponse | None = None,
        failure: Exception | None = None,
    ):
        self.response = response or _provider_response()
        self.failure = failure
        self.request_count = 0
        self.requests: list[dict[str, object]] = []

    def acquire(
        self,
        *,
        question_scope: str,
        source_item_limit: int,
    ) -> gemini_grounded_search.ProviderResponse:
        self.request_count += 1
        self.requests.append(
            {
                "question_scope": question_scope,
                "source_item_limit": source_item_limit,
            }
        )
        if self.failure is not None:
            raise self.failure
        return self.response


def _execute(
    root: Path,
    foundation: dict[str, object],
    provider: FakeProvider,
    **kwargs: object,
) -> dict[str, object]:
    artifact = foundation["artifact"]
    assert isinstance(artifact, dict)
    return bounded_provider_evidence.execute_bounded_provider_evidence(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        _command(str(artifact["artifact_fingerprint"])),
        environment=_environment(),
        provider_client=provider,
        now_iso=PROVIDER_FIXED_AT,
        **kwargs,
    )


def test_adapter_uses_exact_model_header_one_request_and_structured_json() -> None:
    calls: list[dict[str, object]] = []
    structured = {
        "evidence_items": [],
        "unsupported_findings": [],
        "unresolved_gaps": [],
    }
    raw = json.dumps(
        {
            "candidates": [
                {
                    "content": {
                        "parts": [{"text": json.dumps(structured)}],
                    },
                    "groundingMetadata": {
                        "groundingChunks": [
                            {
                                "web": {
                                    "uri": "https://example.edu/source",
                                    "title": "Source",
                                }
                            }
                        ]
                    },
                }
            ]
        }
    ).encode("utf-8")

    def transport(
        url: str,
        body: bytes,
        headers: dict[str, str],
        timeout: int,
        maximum: int,
    ) -> bytes:
        calls.append(
            {
                "url": url,
                "body": json.loads(body),
                "header_key": headers["x-goog-api-key"],
                "timeout": timeout,
                "maximum": maximum,
            }
        )
        return raw

    client = gemini_grounded_search.GeminiGroundedSearchClient(
        SECRET_SENTINEL,
        transport=transport,
    )
    response = client.acquire(
        question_scope=gemini_grounded_search.QUESTION_SCOPE,
        source_item_limit=10,
    )

    assert client.request_count == 1
    assert len(calls) == 1
    assert calls[0]["url"] == gemini_grounded_search.API_ENDPOINT
    assert f"/models/{gemini_grounded_search.MODEL_ID}:" in str(calls[0]["url"])
    assert calls[0]["header_key"] == SECRET_SENTINEL
    assert SECRET_SENTINEL not in json.dumps(calls[0]["body"])
    assert calls[0]["timeout"] == gemini_grounded_search.TIMEOUT_SECONDS
    assert calls[0]["maximum"] == gemini_grounded_search.MAX_RESPONSE_BYTES
    assert response.structured_payload == structured


def test_preflight_is_fail_closed_before_provider_dispatch(tmp_path: Path) -> None:
    root, foundation = _runtime(tmp_path)
    artifact = foundation["artifact"]
    assert isinstance(artifact, dict)
    command = _command(str(artifact["artifact_fingerprint"]))
    provider = FakeProvider()
    cases = [
        ({}, command, "PROVIDER_EXECUTION_DISABLED"),
        (
            _environment(credential=False),
            command,
            "RESEARCH_CREDENTIAL_REQUIRED",
        ),
        (
            _environment(),
            {**command, "request_limit": 2},
            "PROVIDER_REQUEST_LIMIT_REQUIRED",
        ),
        (
            _environment(),
            {**command, "source_item_limit": 11},
            "SOURCE_ITEM_LIMIT_INVALID",
        ),
        (
            _environment(),
            {**command, "model": "implicit-latest"},
            "EXPLICIT_PROVIDER_MODEL_MISMATCH",
        ),
        (
            _environment(),
            {
                **command,
                "authorization": {
                    **command["authorization"],
                    "decision": "NOT_AUTHORIZED",
                },
            },
            "OWNER_AUTHORIZATION_REQUIRED",
        ),
        (
            _environment(),
            {**command, "source_artifact_fingerprint": "0" * 64},
            "STALE_SOURCE_ARTIFACT",
        ),
    ]
    for environment, case, expected in cases:
        with pytest.raises(
            bounded_provider_evidence.BoundedProviderEvidenceError
        ) as excinfo:
            bounded_provider_evidence.execute_bounded_provider_evidence(
                root,
                CHANNEL_ID,
                PROJECT_ID,
                case,
                environment=environment,
                provider_client=provider,
            )
        assert excinfo.value.code == expected
    assert provider.request_count == 0
    assert not (
        _project_dir(root) / bounded_provider_evidence.RUN_DIRECTORY
    ).exists()
    assert not (
        _project_dir(root) / "research" / bounded_provider_evidence.RECOVERY_FILENAME
    ).exists()


def test_fake_provider_persists_only_grounded_structured_evidence(
    tmp_path: Path,
) -> None:
    root, foundation = _runtime(tmp_path)
    provider = FakeProvider()

    result = _execute(root, foundation, provider)

    artifact = result["artifact"]
    execution = result["execution"]
    assert provider.request_count == 1
    assert provider.requests == [
        {
            "question_scope": bounded_provider_evidence.QUESTION_SCOPE,
            "source_item_limit": 10,
        }
    ]
    assert artifact["accepted_item_count"] == 1
    assert artifact["evidence_items"][0]["source_url"] == (
        "https://example.edu/roman-army"
    )
    assert artifact["external_evidence_acquired"] is True
    assert {
        item["reason_code"]
        for item in artifact["rejected_or_unsupported_findings"]
    } >= {
        "DUPLICATE_SOURCE",
        "MALFORMED_OR_SECRET_BEARING_URL",
        "UNSOURCED",
        "OUT_OF_SCOPE",
        "PROVIDER_MARKED_UNSUPPORTED",
    }
    assert all(
        item["status"] == "NOT_PROVEN"
        for item in artifact["rejected_or_unsupported_findings"]
    )
    assert execution["provider_requests_performed"] == 1
    assert execution["result"]["downstream_stage_count"] == 0
    assert execution["result"]["next_stage_authorized"] is False
    assert execution["result"]["production_package_created"] is False
    project_dir = _project_dir(root)
    assert not list(project_dir.rglob("*topic*"))
    assert not list(project_dir.rglob("*script*"))
    assert not list(project_dir.rglob("*job*"))
    assert not list(project_dir.rglob("*production_package*"))
    persisted = b"".join(
        path.read_bytes()
        for path in project_dir.rglob("*")
        if path.is_file()
    )
    assert SECRET_SENTINEL.encode() not in persisted


def test_completed_retry_is_byte_stable_and_makes_no_second_request(
    tmp_path: Path,
) -> None:
    root, foundation = _runtime(tmp_path)
    provider = FakeProvider()
    first = _execute(root, foundation, provider)
    run_dir = _project_dir(root) / bounded_provider_evidence.RUN_DIRECTORY
    before = {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in run_dir.iterdir()
    }

    second = _execute(root, foundation, provider)
    after = {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in run_dir.iterdir()
    }

    assert second == first
    assert provider.request_count == 1
    assert after == before

    source_artifact = foundation["artifact"]
    assert isinstance(source_artifact, dict)
    conflict = _command(str(source_artifact["artifact_fingerprint"]))
    conflict["source_item_limit"] = 9
    with pytest.raises(
        bounded_provider_evidence.BoundedProviderEvidenceError
    ) as excinfo:
        bounded_provider_evidence.execute_bounded_provider_evidence(
            root,
            CHANNEL_ID,
            PROJECT_ID,
            conflict,
            environment=_environment(),
            provider_client=provider,
        )
    assert excinfo.value.code == "PROVIDER_EVIDENCE_EXECUTION_CONFLICT"
    assert provider.request_count == 1


@pytest.mark.parametrize(
    ("provider", "fail_stage"),
    [
        (
            FakeProvider(
                failure=gemini_grounded_search.GeminiProviderError(
                    "PROVIDER_TRANSPORT_ERROR",
                    "simulated timeout",
                    request_started=True,
                )
            ),
            None,
        ),
        (FakeProvider(response=_provider_response(malformed=True)), None),
        (FakeProvider(), "after_provider_response"),
        (FakeProvider(), "before_publish"),
    ],
)
def test_post_dispatch_failure_requires_recovery_and_never_retries(
    tmp_path: Path,
    provider: FakeProvider,
    fail_stage: str | None,
) -> None:
    root, foundation = _runtime(tmp_path)
    with pytest.raises(
        bounded_provider_evidence.BoundedProviderEvidenceError
    ) as excinfo:
        _execute(
            root,
            foundation,
            provider,
            **({"fail_stage": fail_stage} if fail_stage else {}),
        )
    assert excinfo.value.code == "PROVIDER_EVIDENCE_RECOVERY_REQUIRED"
    assert provider.request_count == 1
    project_dir = _project_dir(root)
    assert not (project_dir / bounded_provider_evidence.RUN_DIRECTORY).exists()
    marker = project_dir / "research" / bounded_provider_evidence.RECOVERY_FILENAME
    assert marker.is_file()
    assert SECRET_SENTINEL not in marker.read_text(encoding="utf-8")

    with pytest.raises(
        bounded_provider_evidence.BoundedProviderEvidenceError
    ) as retry:
        _execute(root, foundation, provider)
    assert retry.value.code == "PROVIDER_EVIDENCE_RECOVERY_REQUIRED"
    assert provider.request_count == 1


def test_api_preview_is_exact_disabled_and_fake_post_is_bounded(
    tmp_path: Path,
) -> None:
    root, foundation = _runtime(tmp_path)
    source_artifact = foundation["artifact"]
    assert isinstance(source_artifact, dict)
    provider = FakeProvider()
    context = ui_server.build_app_context(
        root=root,
        research_provider_client=provider,
        research_environment=_environment(),
    )
    route = (
        f"/api/v2/channel-profiles/{CHANNEL_ID}/projects/{PROJECT_ID}/"
        "historical-evidence-stage"
    )

    status, preview = ui_server.dispatch_v2_request(
        "GET",
        route,
        context=context,
    )
    post_status, result = ui_server.dispatch_v2_request(
        "POST",
        route,
        _command(str(source_artifact["artifact_fingerprint"])),
        context=context,
    )
    profile = channel_profile_registry.build_channel_profile_registry_view(
        root,
        channel_id=CHANNEL_ID,
    )["profiles"][0]

    assert status == 200
    assert preview["provider"] == bounded_provider_evidence.PROVIDER_ID
    assert preview["model"] == bounded_provider_evidence.MODEL_ID
    assert preview["request_limit"] == 1
    assert preview["source_item_limit_maximum"] == 10
    assert preview["external_network_call"] is True
    assert preview["possible_provider_cost"] is True
    assert preview["live_execution_default"] == "DISABLED"
    assert post_status == 201
    assert provider.request_count == 1
    assert profile["bounded_provider_evidence"][0]["result"] == result
    for expected_text in (
        "google_gemini_grounded_search",
        "gemini-2.5-pro",
        "question:historical_mechanisms",
        "Maximum requests",
        "Maximum source items",
        "External network call",
        "Possible provider cost",
        "Production Package",
        "Live execution disabled",
    ):
        assert expected_text in ui_server.HTML_PAGE
    assert "data-run-provider" not in ui_server.HTML_PAGE
    assert SECRET_SENTINEL not in ui_server.HTML_PAGE
    assert SECRET_SENTINEL not in json.dumps(preview)
    assert SECRET_SENTINEL not in json.dumps(result)


def test_workflow_registration_preserves_mist_and_zero_provider_compatibility(
    tmp_path: Path,
) -> None:
    root = tmp_path / "runtime"
    ensure_workflow_assets(root)
    registry = channel_workflow.load_workflow_registry(root)
    profile = channel_workflow.build_workflow_profile_registry_view(
        root,
        workflow_id=bounded_provider_evidence.WORKFLOW_PROFILE_ID,
        workflow_version=bounded_provider_evidence.WORKFLOW_VERSION,
    )["profiles"][0]

    assert registry["channel_defaults"] == {
        "mist_of_ages": {"workflow_id": "mist_of_ages_assisted_content"}
    }
    assert bounded_research_foundation.WORKFLOW_PROFILE_ID in registry["workflows"]
    assert profile["workflow_digest"] == (
        bounded_provider_evidence.WORKFLOW_DEFINITION_SHA256
    )
    assert profile["stages"][0]["execution"] == {
        "provider": "NOT_CONFIGURED",
        "model": bounded_provider_evidence.MODEL_ID,
    }
    inspected_source = "\n".join(
        (
            inspect.getsource(bounded_provider_evidence),
            inspect.getsource(gemini_grounded_search),
        )
    ).lower()
    assert "youtube-auto" not in inspected_source
    assert ".codex-credential" not in inspected_source
