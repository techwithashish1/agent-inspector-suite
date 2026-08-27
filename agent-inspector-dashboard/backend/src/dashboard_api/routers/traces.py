from __future__ import annotations

from typing import Optional

from boto3.dynamodb.conditions import Attr, Key
from fastapi import APIRouter, HTTPException, Query

from .. import dynamodb as db
from .. import normalize as norm

router = APIRouter(tags=["traces"])

DEFAULT_LIST_LIMIT = 20
MAX_LIST_LIMIT = 100


def _time_filter(start_time: Optional[str], end_time: Optional[str]):
    cond = None
    if start_time:
        cond = Attr("event_time_utc").gte(start_time)
    if end_time:
        end_cond = Attr("event_time_utc").lte(end_time)
        cond = end_cond if cond is None else (cond & end_cond)
    return cond


@router.get("/orgs/{org_id}/traces")
def list_traces(
    org_id: str,
    trace_status: Optional[str] = Query(default=None),
    start_time: Optional[str] = Query(default=None, description="ISO 8601, filters last_event_utc"),
    end_time: Optional[str] = Query(default=None, description="ISO 8601, filters last_event_utc"),
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    try:
        start_key = db.decode_token(next_token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    tbl = db.audit_trace_table()

    if trace_status:
        # GSI-2 StatusIndex: attribute names confirmed via
        # `aws dynamodb describe-table` against the deployed table - the
        # TraceAssembler Lambda projects org_id/trace_status#event_time_utc
        # under the literal attribute names status_pk/status_sk (not the
        # conceptual pk/sk names used in docs/dynamodb-ingestion-design.md).
        prefix = f"{trace_status}#"
        key_condition = Key("status_pk").eq(org_id) & Key("status_sk").begins_with(prefix)
        items, last_key = db.query(
            tbl,
            index_name="StatusIndex",
            key_condition=key_condition,
            limit=limit,
            exclusive_start_key=start_key,
            scan_forward=False,
        )
    else:
        # Base table primary key is pk=org_id, sk=audit_trace_id (confirmed
        # via describe-table).
        key_condition = Key("pk").eq(org_id)
        filter_expr = _time_filter(start_time, end_time)
        items, last_key = db.query(
            tbl,
            key_condition=key_condition,
            filter_expression=filter_expr,
            limit=limit,
            exclusive_start_key=start_key,
            scan_forward=False,
        )

    return {
        "items": [norm.audit_trace(i) for i in items],
        "next_token": db.encode_token(last_key),
        "item_count": len(items),
    }


@router.get("/orgs/{org_id}/traces/{trace_id}")
def get_trace(org_id: str, trace_id: str):
    tbl = db.audit_trace_table()
    response = tbl.get_item(Key={"pk": org_id, "sk": trace_id})
    item = response.get("Item")
    if not item:
        raise HTTPException(status_code=404, detail="Audit trace not found")
    return norm.audit_trace(item)


@router.get("/transactions/{transaction_id}/traces")
def list_traces_by_transaction(
    transaction_id: str,
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    try:
        start_key = db.decode_token(next_token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    tbl = db.audit_trace_table()
    items, last_key = db.query(
        tbl,
        index_name="TransactionTraceIndex",
        key_condition=Key("transaction_id").eq(transaction_id),
        limit=limit,
        exclusive_start_key=start_key,
    )
    return {
        "items": [norm.audit_trace(i) for i in items],
        "next_token": db.encode_token(last_key),
        "item_count": len(items),
    }
