"""
Lookups against GovernanceViolationTable and its GSIs (see
docs/dynamodb-ingestion-design.md). Base table pk/sk and composite
partition-key attribute names (e.g. "org_violation_type", "org_team_id")
are confirmed against the deployed table via `aws dynamodb describe-table`.
"""

from __future__ import annotations

from typing import Optional

from boto3.dynamodb.conditions import Attr, Key
from fastapi import APIRouter, HTTPException, Query

from .. import dynamodb as db
from .. import normalize as norm

router = APIRouter(tags=["violations"])

DEFAULT_LIST_LIMIT = 20
MAX_LIST_LIMIT = 100


def _optional_bool_filter(is_resolved: Optional[bool]):
    if is_resolved is None:
        return None
    return Attr("is_resolved").eq(is_resolved)


@router.get("/orgs/{org_id}/violations")
def list_violations(
    org_id: str,
    violation_type: Optional[str] = Query(default=None),
    is_resolved: Optional[bool] = Query(default=None),
    start_time: Optional[str] = Query(default=None),
    end_time: Optional[str] = Query(default=None),
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    try:
        start_key = db.decode_token(next_token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    tbl = db.governance_violation_table()
    filter_expr = _optional_bool_filter(is_resolved)

    if violation_type:
        # GSI-1 ViolationTypeIndex: pk=org_violation_type (valued org_id#violation_type), sk=violation_time_utc
        key_condition = Key("org_violation_type").eq(f"{org_id}#{violation_type}")
        if start_time and end_time:
            key_condition &= Key("violation_time_utc").between(start_time, end_time)
        elif start_time:
            key_condition &= Key("violation_time_utc").gte(start_time)
        elif end_time:
            key_condition &= Key("violation_time_utc").lte(end_time)
        items, last_key = db.query(
            tbl,
            index_name="ViolationTypeIndex",
            key_condition=key_condition,
            filter_expression=filter_expr,
            limit=limit,
            exclusive_start_key=start_key,
            scan_forward=False,
        )
    else:
        # Base table is pk=org_id, sk=violation_time_utc#event_id (composite),
        # so a clean sk range isn't available here - key on pk alone and
        # filter the time range as an attribute filter instead.
        key_condition = Key("pk").eq(org_id)
        time_filter = Attr("violation_time_utc").gte(start_time) if start_time else None
        if end_time:
            end_filter = Attr("violation_time_utc").lte(end_time)
            time_filter = end_filter if time_filter is None else (time_filter & end_filter)
        if time_filter is not None:
            filter_expr = time_filter if filter_expr is None else (filter_expr & time_filter)
        items, last_key = db.query(
            tbl,
            key_condition=key_condition,
            filter_expression=filter_expr,
            limit=limit,
            exclusive_start_key=start_key,
            scan_forward=False,
        )

    return {
        "items": [norm.violation(i) for i in items],
        "next_token": db.encode_token(last_key),
        "item_count": len(items),
    }


@router.get("/orgs/{org_id}/teams/{team_id}/violations")
def list_violations_by_team(
    org_id: str,
    team_id: str,
    limit: int = Query(default=DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    next_token: Optional[str] = Query(default=None),
):
    try:
        start_key = db.decode_token(next_token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    items, last_key = db.query(
        db.governance_violation_table(),
        index_name="TeamViolationIndex",
        key_condition=Key("org_team_id").eq(f"{org_id}#{team_id}"),
        limit=limit,
        exclusive_start_key=start_key,
        scan_forward=False,
    )
    return {
        "items": [norm.violation(i) for i in items],
        "next_token": db.encode_token(last_key),
        "item_count": len(items),
    }
