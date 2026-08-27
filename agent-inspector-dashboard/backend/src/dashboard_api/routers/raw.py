"""
Deep-drilldown endpoint: fetch the canonical raw event JSON from the S3
archive for a single span (docs/dynamodb-ingestion-design.md, "Large Payload
Strategy"). Only registered when RAW_EVENT_BUCKET_NAME is configured -
DynamoDB items already carry the query-efficient projection the rest of the
UI needs, this is purely for "show me everything" on one event.
"""

from __future__ import annotations

import json

from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException, Query

from .. import dynamodb as db
from ..config import settings

router = APIRouter(tags=["raw"])


@router.get("/events/raw")
def get_raw_event(s3_key: str = Query(..., description="s3_key attribute from an InvocationEvent")):
    if not settings.raw_event_lookup_enabled:
        raise HTTPException(status_code=503, detail="Raw event lookup is not configured (no RAW_EVENT_BUCKET_NAME)")

    try:
        response = db.s3_client().get_object(Bucket=settings.raw_event_bucket_name, Key=s3_key)
        body = response["Body"].read()
    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code", "")
        if error_code in ("NoSuchKey", "404"):
            raise HTTPException(status_code=404, detail="Raw event not found in archive") from exc
        raise HTTPException(status_code=502, detail="Failed to read raw event from S3") from exc

    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="Raw event in archive is not valid JSON") from exc
