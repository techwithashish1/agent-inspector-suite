"""
Lookups against AgentInvocationTable's secondary indexes (GSI-1..5, see
docs/dynamodb-ingestion-design.md). Composite partition-key attribute names
used below (e.g. "org_team_id" for GSI-5 OrgTeamIndex, valued as
org_id#team_id) are confirmed against the deployed table via
`aws dynamodb describe-table`.
"""

from __future__ import annotations

from typing import Optional

from boto3.dynamodb.conditions import Key
from fastapi import APIRouter, HTTPException, Query

from .. import dynamodb as db
from .. import normalize as norm

router = APIRouter(tags=["invocations"])

DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 100


def _paged(
    tbl,
    *,
    index_name: str,
    key_condition,
    limit: int,
    next_token: Optional[str],
):
    try:
        start_key = db.decode_token(next_token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    items, last_key = db.query(
        tbl,
        index_name=index_name,
        key_condition=key_condition,
        limit=limit,
        exclusive_start_key=start_key,
    )
    return {
        "items": [norm.invocation_event(i) for i in items],
        "next_token": db.encode_token(last_key),
        "item_count": len(items),
    }


def _time_range_key(pk_name: str, pk_value: str, start_time: Optional[str], end_time: Optional[str]):
    key = Key(pk_name).eq(pk_value)
    if start_time and end_time:
        return key & Key("event_time_utc").between(start_time, end_time)
    if start_time:
        return key & Key("event_time_utc").gte(start_time)
    if end_time:
        return key & Key("event_time_utc").lte(end_time)
    return key


@router.get("/agents/{agent_id}/invocations")
def list_invocations_by_agent(
    agent_id: str,
    start_time: Optional[str] = Query(default=None),
    end_time: Optional[str] = Query(default=None),
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    key_condition = _time_range_key("agent_id", agent_id, start_time, end_time)
    return _paged(
        db.agent_invocation_table(),
        index_name="AgentTimeIndex",
        key_condition=key_condition,
        limit=limit,
        next_token=next_token,
    )


@router.get("/sessions/{session_id}/invocations")
def list_invocations_by_session(
    session_id: str,
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    return _paged(
        db.agent_invocation_table(),
        index_name="SessionIndex",
        key_condition=Key("session_id").eq(session_id),
        limit=limit,
        next_token=next_token,
    )


@router.get("/transactions/{transaction_id}/invocations")
def list_invocations_by_transaction(
    transaction_id: str,
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    return _paged(
        db.agent_invocation_table(),
        index_name="TransactionIndex",
        key_condition=Key("transaction_id").eq(transaction_id),
        limit=limit,
        next_token=next_token,
    )


@router.get("/orgs/{org_id}/teams/{team_id}/invocations")
def list_invocations_by_team(
    org_id: str,
    team_id: str,
    start_time: Optional[str] = Query(default=None),
    end_time: Optional[str] = Query(default=None),
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    key_condition = _time_range_key("org_team_id", f"{org_id}#{team_id}", start_time, end_time)
    return _paged(
        db.agent_invocation_table(),
        index_name="OrgTeamIndex",
        key_condition=key_condition,
        limit=limit,
        next_token=next_token,
    )
