"""
Normalizes raw DynamoDB items into the business-level shape the frontend
expects (frontend/src/api/types.ts). The deployed tables store a composite
pk/sk (plus computed GSI partition keys) rather than duplicating every
business field as its own attribute - confirmed by sampling live items with
`aws dynamodb scan`. Fields like org_id, audit_trace_id (on AuditTraceTable),
span_id, team_id, violation_type, etc. are therefore absent from the raw item
and have to be derived from the composite keys before the API returns them.

Uses setdefault throughout so a field already present on the item (e.g.
audit_trace_id on AgentInvocationTable/DecisionEventTable, which *are*
stored directly) is never overwritten.
"""

from __future__ import annotations

from typing import Any, Optional


def _split2(value: Optional[str], sep: str = "#") -> tuple[Optional[str], Optional[str]]:
    if not value:
        return None, None
    head, _, tail = value.partition(sep)
    return head, (tail or None)


def _with_s3_key(item: dict[str, Any]) -> dict[str, Any]:
    """All four tables carry raw_s3_key/raw_s3_bucket pointing at the
    canonical event JSON in the archive bucket (docs/dynamodb-ingestion-design.md,
    "Large Payload Strategy") - confirmed via `aws dynamodb scan`. The
    frontend/API contract calls this s3_key (see InvocationEvent.s3_key in
    frontend/src/api/types.ts); items don't store it under that name, only
    under raw_s3_key, so it's derived here. source_s3_key is also present on
    some items but has been observed 404-ing against the archive bucket
    (likely lifecycle-expired pre-validation copies) - raw_s3_key is the one
    that resolves.
    """
    item.setdefault("s3_key", item.get("raw_s3_key"))
    return item


def audit_trace(item: dict[str, Any]) -> dict[str, Any]:
    """AuditTraceTable: pk=org_id, sk=audit_trace_id."""
    if not item:
        return item
    item.setdefault("org_id", item.get("pk"))
    item.setdefault("audit_trace_id", item.get("sk"))
    return _with_s3_key(item)


def invocation_event(item: dict[str, Any]) -> dict[str, Any]:
    """AgentInvocationTable: pk=org_id#audit_trace_id, sk=span_id,
    org_team_id=org_id#team_id (GSI-5 attribute, also usable here)."""
    if not item:
        return item
    item.setdefault("span_id", item.get("sk"))
    org_id, _ = _split2(item.get("pk"))
    item.setdefault("org_id", org_id)
    _, team_id = _split2(item.get("org_team_id"))
    item.setdefault("team_id", team_id)
    return _with_s3_key(item)


def decision_event(item: dict[str, Any]) -> dict[str, Any]:
    """DecisionEventTable: pk=agent_id, sk=span_id#decision_seq,
    org_env=org_id#env, decision_type_time=decision_type#event_time_utc."""
    if not item:
        return item
    item.setdefault("agent_id", item.get("pk"))
    span_id, decision_seq = _split2(item.get("sk"))
    item.setdefault("span_id", span_id)
    if decision_seq is not None:
        item.setdefault("decision_seq", int(decision_seq) if decision_seq.isdigit() else decision_seq)
    org_id, env = _split2(item.get("org_env"))
    item.setdefault("org_id", org_id)
    item.setdefault("env", env)
    decision_type, _ = _split2(item.get("decision_type_time"))
    item.setdefault("decision_type", decision_type)
    return _with_s3_key(item)


def violation(item: dict[str, Any]) -> dict[str, Any]:
    """GovernanceViolationTable: pk=org_id, sk=violation_time_utc#event_id.
    violation_type/team_id are only recoverable when the item came back via
    ViolationTypeIndex (org_violation_type) or TeamViolationIndex
    (org_team_id) - absent on base-table queries, which is fine since the
    field stays unset (matches the frontend's optional typing) rather than
    being incorrectly derived."""
    if not item:
        return item
    item.setdefault("org_id", item.get("pk"))
    violation_time_utc, event_id = _split2(item.get("sk"))
    item.setdefault("violation_time_utc", violation_time_utc)
    item.setdefault("event_id", event_id)
    _, violation_type = _split2(item.get("org_violation_type"))
    item.setdefault("violation_type", violation_type)
    _, team_id = _split2(item.get("org_team_id"))
    item.setdefault("team_id", team_id)
    return _with_s3_key(item)
