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
    decision_seq = record.get("temporal", {}).get("decision_seq", record.get("decision_points", {}).get("decision_seq", 0))
    pk = f"{record.get('identity', {}).get('org_id', 'unknown')}#{record.get('audit_trace_id', 'unknown')}"
    sk = record.get("span_id", "unknown")

    table = ddb.Table(TABLE_NAME)
    table.put_item(
        Item={
            "pk": pk,
            "sk": sk,
            "audit_trace_id": record.get("audit_trace_id"),
            "event_time_utc": record.get("event_time_utc"),
            "decision_seq": int(decision_seq) if decision_seq is not None else 0,
            "agent_id": record.get("identity", {}).get("agent_id"),
            "session_id": record.get("identity", {}).get("session_id"),
            "transaction_id": record.get("transaction_id", "n/a"),
            "org_team_id": f"{record.get('identity', {}).get('org_id', 'unknown')}#{record.get('identity', {}).get('team_id', 'unknown')}",
            "raw_s3_bucket": meta.get("bucket", ""),
            "raw_s3_key": _processed_key(source_key),
            "source_s3_key": source_key,
        },
        ConditionExpression="attribute_not_exists(pk) AND attribute_not_exists(sk)",
    )

    return {"status": "ok"}
