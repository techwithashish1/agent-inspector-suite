from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from agent_inspector_sdk._config import AgentConfig

INLINE_THRESHOLD_BYTES = 4096
RESERVED_PREFIXES = {"system", "governance", "agent_inspector"}


class SchemaValidationError(ValueError):
    def __init__(self, section: str, key: str, message: str):
        self.section = section
        self.key = key
        super().__init__(f"[{section}.{key}] {message}")


@dataclass
class IdentitySection:
    org_id: str
    team_id: str
    agent_id: str
    session_id: str
    caller_type: str = "agent"
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class TemporalSection:
    decision_seq: int
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class ModelSection:
    model_name: str | None = None
    model_provider: str | None = None
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class ContextSection:
    metadata: dict[str, Any] = field(default_factory=dict)
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class InputSection:
    prompt: str | None = None
    prompt_ref: str | None = None
    prompt_hash_sha256: str | None = None
    conversation_history: str | None = None
    conversation_history_ref: str | None = None
    conversation_history_hash_sha256: str | None = None
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class ReasoningSection:
    summary: str | None = None
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCallsSection:
    calls: list[dict[str, Any]] = field(default_factory=list)
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionPointsSection:
    decision_seq: int
    options_considered: list[str] = field(default_factory=list)
    selected_option: str | None = None
    selection_reason: str | None = None
    confidence: float | None = None
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class OutputSection:
    result: str | None = None
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class GovernanceSection:
    event_hash_sha256: str
    prev_event_hash_sha256: str | None = None
    kms_signature: str | None = None
    signing_key_id: str | None = None
    retention_policy: str = "365d"
    compliance_labels: list[str] = field(default_factory=list)
    replayability: str = "allowed"
    pii_detected: bool = False
    additional_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionEvent:
    event_id: str
    audit_trace_id: str
    span_id: str
    parent_span_id: str | None
    schema_version: str
    event_time_utc: str
    event_time_epoch_ms: int
    identity: IdentitySection
    temporal: TemporalSection
    model: ModelSection
    context: ContextSection
    input: InputSection
    reasoning: ReasoningSection
    tool_calls: ToolCallsSection
    decision_points: DecisionPointsSection
    output: OutputSection
    governance: GovernanceSection

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_additional_fields(fields: dict[str, Any], section_name: str) -> None:
    for key in fields:
        if "." not in key:
            raise SchemaValidationError(
                section=section_name,
                key=key,
                message="must be namespaced (expected prefix.key format)",
            )
        prefix = key.split(".", 1)[0]
        if prefix in RESERVED_PREFIXES:
            raise SchemaValidationError(
                section=section_name,
                key=key,
                message=f"prefix '{prefix}' is reserved",
            )


def compute_event_hash(event_dict: dict[str, Any]) -> str:
    payload = {k: v for k, v in event_dict.items() if k != "governance"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _inline_or_pointer(content: str | None, label: str) -> tuple[str | None, str | None, str | None]:
    if content is None:
        return None, None, None

    raw = content.encode("utf-8")
    if len(raw) <= INLINE_THRESHOLD_BYTES:
        return content, None, None

    content_hash = hashlib.sha256(raw).hexdigest()
    pointer = f"{label}://{uuid.uuid4()}"
    return None, pointer, content_hash


def create_decision_event(
    *,
    config: AgentConfig,
    action: str,
    span_id: str,
    decision_seq: int,
    options_considered: list[str] | None,
    selected_option: str | None,
    selection_reason: str | None,
    confidence: float | None,
    metadata: dict[str, Any] | None,
    parent_span_id: str | None = None,
    prev_event_hash_sha256: str | None = None,
) -> DecisionEvent:
    event_time = datetime.now(timezone.utc)
    event_time_utc = event_time.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    event_time_epoch_ms = int(time.time() * 1000)

    md = metadata or {}
    prompt, prompt_ref, prompt_hash_sha256 = _inline_or_pointer(md.get("prompt"), "prompt")
    conv, conv_ref, conv_hash_sha256 = _inline_or_pointer(
        md.get("conversation_history"),
        "conversation_history",
    )

    additional_sections = {
        "identity": md.get("identity_additional_fields", {}),
        "temporal": md.get("temporal_additional_fields", {}),
        "model": md.get("model_additional_fields", {}),
        "context": md.get("context_additional_fields", {}),
        "input": md.get("input_additional_fields", {}),
        "reasoning": md.get("reasoning_additional_fields", {}),
        "tool_calls": md.get("tool_calls_additional_fields", {}),
        "decision_points": md.get("decision_points_additional_fields", {}),
        "output": md.get("output_additional_fields", {}),
        "governance": md.get("governance_additional_fields", {}),
    }
    for section_name, fields in additional_sections.items():
        validate_additional_fields(fields, section_name)

    event = DecisionEvent(
        event_id=str(uuid.uuid4()),
        audit_trace_id=md.get("audit_trace_id", str(uuid.uuid4())),
        span_id=span_id,
        parent_span_id=parent_span_id,
        schema_version=config.schema_version,
        event_time_utc=event_time_utc,
        event_time_epoch_ms=event_time_epoch_ms,
        identity=IdentitySection(
            org_id=config.org_id,
            team_id=config.team_id,
            agent_id=config.agent_id,
            session_id=config.session_id,
            caller_type=md.get("caller_type", "agent"),
            additional_fields=additional_sections["identity"],
        ),
        temporal=TemporalSection(
            decision_seq=decision_seq,
            additional_fields=additional_sections["temporal"],
        ),
        model=ModelSection(
            model_name=md.get("model_name"),
            model_provider=md.get("model_provider"),
            additional_fields=additional_sections["model"],
        ),
        context=ContextSection(
            metadata=md,
            additional_fields=additional_sections["context"],
        ),
        input=InputSection(
            prompt=prompt,
            prompt_ref=prompt_ref,
            prompt_hash_sha256=prompt_hash_sha256,
            conversation_history=conv,
            conversation_history_ref=conv_ref,
            conversation_history_hash_sha256=conv_hash_sha256,
            additional_fields=additional_sections["input"],
        ),
        reasoning=ReasoningSection(
            summary=selection_reason,
            additional_fields=additional_sections["reasoning"],
        ),
        tool_calls=ToolCallsSection(
            calls=md.get("tool_calls", []),
            additional_fields=additional_sections["tool_calls"],
        ),
        decision_points=DecisionPointsSection(
            decision_seq=decision_seq,
            options_considered=options_considered or [],
            selected_option=selected_option,
            selection_reason=selection_reason,
            confidence=confidence,
            additional_fields=additional_sections["decision_points"],
        ),
        output=OutputSection(
            result=action,
            additional_fields=additional_sections["output"],
        ),
        governance=GovernanceSection(
            event_hash_sha256="",
            prev_event_hash_sha256=prev_event_hash_sha256,
            additional_fields=additional_sections["governance"],
        ),
    )

    event_dict = event.to_dict()
    event.governance.event_hash_sha256 = compute_event_hash(event_dict)
    return event
