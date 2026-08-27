from __future__ import annotations

import json
import uuid

import pytest

from agent_inspector_sdk._config import AgentConfig
from agent_inspector_sdk._schema import (
    INLINE_THRESHOLD_BYTES,
    SchemaValidationError,
    compute_event_hash,
    create_decision_event,
    validate_additional_fields,
)


def _config() -> AgentConfig:
    return AgentConfig(
        s3_bucket="bucket",
        org_id="org",
        team_id="team",
        agent_id="agent",
        env="dev",
        session_id="session",
    )


def test_required_fields_present_in_decision_event() -> None:
    event = create_decision_event(
        config=_config(),
        action="act",
        span_id=str(uuid.uuid4()),
        decision_seq=1,
        options_considered=["a", "b"],
        selected_option="a",
        selection_reason="best",
        confidence=0.9,
        metadata={"audit_trace_id": "trace-1"},
    )
    payload = event.to_dict()

    for key in (
        "event_id",
        "audit_trace_id",
        "span_id",
        "parent_span_id",
        "schema_version",
        "event_time_utc",
        "event_time_epoch_ms",
        "identity",
        "temporal",
        "model",
        "context",
        "input",
        "reasoning",
        "tool_calls",
        "decision_points",
        "output",
        "governance",
    ):
        assert key in payload


def test_hash_hex_length_and_order_independence() -> None:
    event_a = {"a": 1, "b": {"x": 1, "y": 2}, "governance": {"event_hash_sha256": "x"}}
    event_b = {"b": {"y": 2, "x": 1}, "a": 1, "governance": {"event_hash_sha256": "y"}}
    hash_a = compute_event_hash(event_a)
    hash_b = compute_event_hash(event_b)
    assert len(hash_a) == 64
    int(hash_a, 16)
    assert hash_a == hash_b


def test_governance_excluded_from_hash() -> None:
    base = {"a": 1, "governance": {"event_hash_sha256": "old"}}
    h1 = compute_event_hash(base)
    modified = {"a": 1, "governance": {"event_hash_sha256": "new"}}
    h2 = compute_event_hash(modified)
    assert h1 == h2


def test_ref_pointer_threshold_boundary() -> None:
    small_prompt = "a" * INLINE_THRESHOLD_BYTES
    large_prompt = "a" * (INLINE_THRESHOLD_BYTES + 1)

    event_small = create_decision_event(
        config=_config(),
        action="act",
        span_id="s1",
        decision_seq=1,
        options_considered=None,
        selected_option=None,
        selection_reason=None,
        confidence=None,
        metadata={"prompt": small_prompt},
    ).to_dict()
    assert event_small["input"]["prompt"] == small_prompt
    assert event_small["input"]["prompt_ref"] is None

    event_large = create_decision_event(
        config=_config(),
        action="act",
        span_id="s2",
        decision_seq=2,
        options_considered=None,
        selected_option=None,
        selection_reason=None,
        confidence=None,
        metadata={"prompt": large_prompt},
    ).to_dict()
    assert event_large["input"]["prompt"] is None
    assert event_large["input"]["prompt_ref"] is not None
    assert event_large["input"]["prompt_hash_sha256"] is not None


def test_additional_fields_namespace_validation() -> None:
    validate_additional_fields({"team_risk.score": 0.9}, "context")
    with pytest.raises(SchemaValidationError):
        validate_additional_fields({"custom_score": 0.9}, "context")


def test_generated_event_required_and_allowed_null_fields() -> None:
    event = create_decision_event(
        config=_config(),
        action="classify_request",
        span_id="span-1",
        decision_seq=1,
        options_considered=["billing", "technical_support", "general"],
        selected_option="billing",
        selection_reason="Detected billing keywords.",
        confidence=0.9,
        metadata={
            "audit_trace_id": "trace-1",
            "prompt": "Route this support request",
            "model_name": "mock-router",
            "model_provider": "mock",
            "tool_calls": [{"name": "lookup_invoice", "arguments": {"invoice_id": "inv-1"}}],
            "context_additional_fields": {"sample.workflow": "support_triage"},
        },
    ).to_dict()

    required_top = {
        "event_id",
        "audit_trace_id",
        "span_id",
        "parent_span_id",
        "schema_version",
        "event_time_utc",
        "event_time_epoch_ms",
        "identity",
        "temporal",
        "model",
        "context",
        "input",
        "reasoning",
        "tool_calls",
        "decision_points",
        "output",
        "governance",
    }
    assert required_top.issubset(event.keys())

    section_required = {
        "identity": {"org_id", "team_id", "agent_id", "session_id", "caller_type", "additional_fields"},
        "temporal": {"decision_seq", "additional_fields"},
        "model": {"model_name", "model_provider", "additional_fields"},
        "context": {"metadata", "additional_fields"},
        "input": {
            "prompt",
            "prompt_ref",
            "prompt_hash_sha256",
            "conversation_history",
            "conversation_history_ref",
            "conversation_history_hash_sha256",
            "additional_fields",
        },
        "reasoning": {"summary", "additional_fields"},
        "tool_calls": {"calls", "additional_fields"},
        "decision_points": {
            "decision_seq",
            "options_considered",
            "selected_option",
            "selection_reason",
            "confidence",
            "additional_fields",
        },
        "output": {"result", "additional_fields"},
        "governance": {
            "event_hash_sha256",
            "prev_event_hash_sha256",
            "kms_signature",
            "signing_key_id",
            "retention_policy",
            "compliance_labels",
            "replayability",
            "pii_detected",
            "additional_fields",
        },
    }
    for section_name, required_keys in section_required.items():
        assert required_keys.issubset(event[section_name].keys())

    # These optional fields are expected to be null for a typical inlined prompt event.
    assert event["input"]["prompt_ref"] is None
    assert event["input"]["prompt_hash_sha256"] is None
    assert event["input"]["conversation_history"] is None
    assert event["input"]["conversation_history_ref"] is None
    assert event["input"]["conversation_history_hash_sha256"] is None
    assert event["governance"]["prev_event_hash_sha256"] is None
    assert event["governance"]["kms_signature"] is None
    assert event["governance"]["signing_key_id"] is None


def test_generated_event_populates_pointer_and_history_fields() -> None:
    large_prompt = "p" * (INLINE_THRESHOLD_BYTES + 10)
    large_history = "h" * (INLINE_THRESHOLD_BYTES + 25)
    event = create_decision_event(
        config=_config(),
        action="draft_response",
        span_id="span-2",
        decision_seq=2,
        options_considered=["billing", "technical_support", "general"],
        selected_option="billing",
        selection_reason="Templated route response.",
        confidence=0.95,
        metadata={
            "audit_trace_id": "trace-1",
            "prompt": large_prompt,
            "conversation_history": large_history,
            "model_name": "template-responder",
            "model_provider": "local",
            "identity_additional_fields": {"sample.owner": "platform"},
            "temporal_additional_fields": {"sample.step": 2},
            "model_additional_fields": {"sample.variant": "v1"},
            "context_additional_fields": {"sample.workflow": "support_triage"},
            "input_additional_fields": {"sample.request_id": "req-1"},
            "reasoning_additional_fields": {"sample.source": "template"},
            "tool_calls_additional_fields": {"sample.calls_logged": True},
            "decision_points_additional_fields": {"sample.policy": "default"},
            "output_additional_fields": {"sample.channel": "support"},
            "governance_additional_fields": {"sample.region": "us-east-1"},
            "tool_calls": [
                {
                    "name": "lookup_invoice",
                    "arguments": {"invoice_id": "inv-2"},
                    "status": "ok",
                }
            ],
        },
        parent_span_id="span-1",
        prev_event_hash_sha256="prev-hash-1",
    ).to_dict()

    assert event["parent_span_id"] == "span-1"
    assert event["governance"]["prev_event_hash_sha256"] == "prev-hash-1"
    assert event["input"]["prompt"] is None
    assert event["input"]["prompt_ref"] is not None
    assert event["input"]["prompt_hash_sha256"] is not None
    assert event["input"]["conversation_history"] is None
    assert event["input"]["conversation_history_ref"] is not None
    assert event["input"]["conversation_history_hash_sha256"] is not None
    assert event["tool_calls"]["calls"]
    assert event["identity"]["additional_fields"]["sample.owner"] == "platform"
    assert event["governance"]["additional_fields"]["sample.region"] == "us-east-1"
