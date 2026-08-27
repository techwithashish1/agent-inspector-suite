import os
import boto3

TABLE_NAME = os.environ.get("TABLE_NAME", "")
PROCESSED_PREFIX = os.environ.get("PROCESSED_PREFIX", "processed/")
ddb = boto3.client("dynamodb")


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
    org_id = identity.get("org_id", "unknown")
    trace_id = record.get("audit_trace_id", "unknown")
    event_time = record.get("event_time_utc", "")

    ddb.update_item(
        TableName=TABLE_NAME,
        Key={
            "pk": {"S": org_id},
            "sk": {"S": trace_id},
        },
        UpdateExpression=(
            "SET start_time_utc = if_not_exists(start_time_utc, :start), "
            "last_event_utc = :last, "
            "trace_status = :status, "
            "status_pk = :status_pk, "
            "status_sk = :status_sk, "
            "raw_s3_bucket = :raw_s3_bucket, "
            "raw_s3_key = :raw_s3_key, "
            "source_s3_key = :source_s3_key "
            "ADD span_count :inc"
        ),
        ExpressionAttributeValues={
            ":start": {"S": event_time},
            ":last": {"S": event_time},
            ":status": {"S": "in_progress"},
            ":status_pk": {"S": org_id},
            ":status_sk": {"S": f"in_progress#{event_time}"},
            ":raw_s3_bucket": {"S": meta.get("bucket", "")},
            ":raw_s3_key": {"S": _processed_key(source_key)},
            ":source_s3_key": {"S": source_key},
            ":inc": {"N": "1"},
        },
    )

    return {"status": "ok"}
