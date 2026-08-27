"""
The core "single click -> full end-to-end flow" endpoint. This is what the
UI's trace timeline screen calls.

Follows the query pattern from docs/dynamodb-ingestion-design.md
("Query Pattern For One-Click Full Flow"):

1. Read trace summary from AuditTraceTable (pk=org_id, sk=audit_trace_id).
2. Query AgentInvocationTable GSI-1 TraceIndex by audit_trace_id, ordered by
   event_time_utc - this is the execution sequence.
3. Query DecisionEventTable GSI-1 TraceDecisionIndex by audit_trace_id for
   the explicit decision points.
4. Query GovernanceViolationTable for violations tied to this trace. That
   table has no trace_id GSI (see docs/dynamodb-ingestion-design.md), so this
   is a bounded Query-with-FilterExpression scoped to the org partition -
   acceptable because violation volume per org is small relative to trace
   volume; if that stops being true, add a TraceViolationIndex GSI.
5. Build parent/child linkage flags from span_id / parent_span_id so the UI
   doesn't have to re-derive chain-integrity issues client side.

Raw JSON payload retrieval (step 5 in the design doc, deep drilldown) is a
separate call - see routers/raw.py - keyed off the s3_key already present on
each span.
"""

from __future__ import annotations

from boto3.dynamodb.conditions import Attr, Key
from fastapi import APIRouter, HTTPException, Query

from .. import dynamodb as db
from .. import normalize as norm

router = APIRouter(tags=["flow"])


@router.get("/traces/{trace_id}/flow")
def get_trace_flow(trace_id: str, org_id: str = Query(..., description="Organization identifier")):
    trace = db.audit_trace_table().get_item(Key={"pk": org_id, "sk": trace_id}).get("Item")
    if not trace:
        raise HTTPException(status_code=404, detail="Audit trace not found")
    trace = norm.audit_trace(trace)

    spans = db.query_all_pages(
        db.agent_invocation_table(),
        index_name="TraceIndex",
        key_condition=Key("audit_trace_id").eq(trace_id),
        scan_forward=True,
    )
    spans = [norm.invocation_event(s) for s in spans]

    decisions = db.query_all_pages(
        db.decision_event_table(),
        index_name="TraceDecisionIndex",
        key_condition=Key("audit_trace_id").eq(trace_id),
        scan_forward=True,
    )
    decisions = [norm.decision_event(d) for d in decisions]

    violations = db.query_all_pages(
        db.governance_violation_table(),
        key_condition=Key("pk").eq(org_id),
        filter_expression=Attr("audit_trace_id").eq(trace_id),
    )
    violations = [norm.violation(v) for v in violations]

    span_ids = {s.get("span_id") for s in spans if s.get("span_id")}
    span_links = [
        {
            "span_id": s.get("span_id"),
            "parent_span_id": s.get("parent_span_id"),
            "is_root": not s.get("parent_span_id"),
            "parent_missing": bool(s.get("parent_span_id")) and s.get("parent_span_id") not in span_ids,
        }
        for s in spans
    ]

    return {
        "trace": trace,
        "spans": spans,
        "decisions": decisions,
        "violations": violations,
        "span_links": span_links,
    }
