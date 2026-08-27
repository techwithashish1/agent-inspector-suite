"""
Response models. DynamoDB items already carry well-defined attributes (see
docs/dynamodb-ingestion-design.md and docs/schema.json in the sibling
agent-inspector-external-api project), so these models are intentionally
permissive (`extra="allow"`) rather than re-declaring every field: they
document the fields the dashboard UI actually relies on and pass the rest
through untouched.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class DynamoItem(BaseModel):
    model_config = ConfigDict(extra="allow")


class AuditTrace(DynamoItem):
    org_id: Optional[str] = None
    audit_trace_id: Optional[str] = None
    transaction_id: Optional[str] = None
    trace_status: Optional[str] = None
    span_count: Optional[int] = None
    root_span_id: Optional[str] = None
    start_time_utc: Optional[str] = None
    last_event_utc: Optional[str] = None
    agent_ids: Optional[list[str]] = None
    session_ids: Optional[list[str]] = None


class InvocationEvent(DynamoItem):
    event_id: Optional[str] = None
    audit_trace_id: Optional[str] = None
    span_id: Optional[str] = None
    parent_span_id: Optional[str] = None
    org_id: Optional[str] = None
    team_id: Optional[str] = None
    agent_id: Optional[str] = None
    session_id: Optional[str] = None
    transaction_id: Optional[str] = None
    event_time_utc: Optional[str] = None
    event_time_epoch_ms: Optional[int] = None
    decision_seq: Optional[int] = None
    model_name: Optional[str] = None
    model_provider: Optional[str] = None
    selected_option: Optional[str] = None
    confidence: Optional[float] = None
    output: Optional[dict[str, Any]] = None
    event_hash_sha256: Optional[str] = None
    prev_event_hash_sha256: Optional[str] = None
    s3_key: Optional[str] = None


class DecisionEvent(DynamoItem):
    audit_trace_id: Optional[str] = None
    org_id: Optional[str] = None
    env: Optional[str] = None
    agent_id: Optional[str] = None
    span_id: Optional[str] = None
    event_time_utc: Optional[str] = None
    action: Optional[str] = None
    decision_type: Optional[str] = None
    inputs_hash: Optional[str] = None
    outputs_hash: Optional[str] = None
    is_redacted: Optional[bool] = None
    confidence: Optional[float] = None
    selected_option: Optional[str] = None


class Violation(DynamoItem):
    org_id: Optional[str] = None
    violation_type: Optional[str] = None
    severity: Optional[str] = None
    team_id: Optional[str] = None
    agent_id: Optional[str] = None
    audit_trace_id: Optional[str] = None
    is_resolved: Optional[bool] = None
    violation_time_utc: Optional[str] = None
    event_id: Optional[str] = None


class PageResponse(BaseModel):
    items: list[dict[str, Any]]
    next_token: Optional[str] = None
    item_count: int


class SpanLink(BaseModel):
    """Flags surfaced per-span so the UI can highlight chain problems without
    re-deriving them from the raw span/parent graph."""

    span_id: str
    parent_span_id: Optional[str] = None
    is_root: bool
    parent_missing: bool


class FlowResponse(BaseModel):
    trace: dict[str, Any]
    spans: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    violations: list[dict[str, Any]]
    span_links: list[SpanLink]
