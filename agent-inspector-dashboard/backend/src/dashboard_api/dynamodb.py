"""
Thin DynamoDB access layer: table handles, a generic query helper, and
opaque pagination tokens built on top of DynamoDB's LastEvaluatedKey.

Kept deliberately generic (no per-table business logic here) so the
routers/services stay readable - they pass key conditions in, this module
takes care of the boto3/base64 plumbing.
"""

from __future__ import annotations

import base64
import json
from functools import lru_cache
from typing import Any, Optional

import boto3

from .config import settings

_dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)
_s3 = boto3.client("s3", region_name=settings.aws_region)


@lru_cache(maxsize=None)
def table(name: str):
    return _dynamodb.Table(name)


def audit_trace_table():
    return table(settings.audit_trace_table_name)


def agent_invocation_table():
    return table(settings.agent_invocation_table_name)


def decision_event_table():
    return table(settings.decision_event_table_name)


def governance_violation_table():
    return table(settings.governance_violation_table_name)


def s3_client():
    return _s3


def encode_token(last_evaluated_key: Optional[dict]) -> Optional[str]:
    if not last_evaluated_key:
        return None
    raw = json.dumps(last_evaluated_key, default=str).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        return json.loads(raw)
    except Exception as exc:  # noqa: BLE001 - surfaced as a 400 by the caller
        raise ValueError("Invalid next_token") from exc


def query(
    tbl,
    *,
    index_name: Optional[str] = None,
    key_condition,
    filter_expression=None,
    limit: int = 20,
    exclusive_start_key: Optional[dict] = None,
    scan_forward: bool = True,
) -> tuple[list[dict[str, Any]], Optional[dict]]:
    """Run a single-page Query and return (items, last_evaluated_key)."""
    kwargs: dict[str, Any] = {
        "KeyConditionExpression": key_condition,
        "Limit": limit,
        "ScanIndexForward": scan_forward,
    }
    if index_name:
        kwargs["IndexName"] = index_name
    if filter_expression is not None:
        kwargs["FilterExpression"] = filter_expression
    if exclusive_start_key:
        kwargs["ExclusiveStartKey"] = exclusive_start_key

    response = tbl.query(**kwargs)
    return response.get("Items", []), response.get("LastEvaluatedKey")


def query_all_pages(
    tbl,
    *,
    index_name: Optional[str] = None,
    key_condition,
    filter_expression=None,
    scan_forward: bool = True,
    max_items: int = 2000,
) -> list[dict[str, Any]]:
    """Drain every page. Only used for small, bounded result sets (e.g. one
    trace's spans/decisions/violations) - never for open-ended list views,
    which stay paginated via `query`."""
    items: list[dict[str, Any]] = []
    exclusive_start_key: Optional[dict] = None
    while True:
        page_items, last_key = query(
            tbl,
            index_name=index_name,
            key_condition=key_condition,
            filter_expression=filter_expression,
            limit=max_items - len(items),
            exclusive_start_key=exclusive_start_key,
            scan_forward=scan_forward,
        )
        items.extend(page_items)
        if not last_key or len(items) >= max_items:
            break
        exclusive_start_key = last_key
    return items
