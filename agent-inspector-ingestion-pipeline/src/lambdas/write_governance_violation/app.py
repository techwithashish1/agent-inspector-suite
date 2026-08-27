import os
import datetime
import boto3

TABLE_NAME = os.environ.get("TABLE_NAME", "")
PROCESSED_PREFIX = os.environ.get("PROCESSED_PREFIX", "processed/")
ddb = boto3.resource("dynamodb")


def _processed_key(source_key):
    if not source_key:
        return ""
    return f"{PROCESSED_PREFIX}{source_key.split('/', 1)[-1]}"


def handler(event, context):
    if not TABLE_NAME:
        return {"status": "skipped", "reason": "TABLE_NAME not configured"}

    record = event.get("record", {})
    meta = event.get("meta", {})
    source_key = meta.get("key", "")
    identity = record.get("identity", {})

    now = datetime.datetime.utcnow().isoformat(timespec="milliseconds") + "Z"
    org_id = identity.get("org_id", "unknown")
    event_id = record.get("event_id", "unknown")
    violation_type = "schema_or_policy"

    table = ddb.Table(TABLE_NAME)
    table.put_item(
        Item={
            "pk": org_id,
            "sk": f"{now}#{event_id}",
            "org_violation_type": f"{org_id}#{violation_type}",
            "violation_time_utc": now,
            "org_team_id": f"{org_id}#{identity.get('team_id', 'unknown')}",
            "audit_trace_id": record.get("audit_trace_id"),
            "agent_id": identity.get("agent_id"),
            "severity": "medium",
            "raw_s3_bucket": meta.get("bucket", ""),
            "raw_s3_key": _processed_key(source_key),
            "source_s3_key": source_key,
        }
    )

    return {"status": "ok"}
