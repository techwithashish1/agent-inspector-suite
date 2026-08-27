import os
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
    decision = record.get("decision_points", {})

    agent_id = identity.get("agent_id", "unknown")
    span_id = record.get("span_id", "unknown")
    decision_seq = decision.get("decision_seq", record.get("temporal", {}).get("decision_seq", 0))

    table = ddb.Table(TABLE_NAME)
    table.put_item(
        Item={
            "pk": agent_id,
            "sk": f"{span_id}#{decision_seq}",
            "audit_trace_id": record.get("audit_trace_id"),
            "event_time_utc": record.get("event_time_utc"),
            "org_env": f"{identity.get('org_id', 'unknown')}#{record.get('env', 'prod')}",
            "decision_type_time": f"route#{record.get('event_time_utc', '')}",
            "raw_s3_bucket": meta.get("bucket", ""),
            "raw_s3_key": _processed_key(source_key),
            "source_s3_key": source_key,
        },
        ConditionExpression="attribute_not_exists(pk) AND attribute_not_exists(sk)",
    )

    return {"status": "ok"}
