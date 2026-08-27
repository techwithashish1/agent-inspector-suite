import json
import boto3

s3 = boto3.client("s3")


def _normalize_event_message(raw_event):
    message = raw_event

    if isinstance(message, dict):
        message = message.get("event", message)
    elif isinstance(message, str):
        message = json.loads(message)

    if isinstance(message, str):
        message = json.loads(message)

    # Some test harnesses provide a one-item array with {"event": {...}}.
    if isinstance(message, list) and message:
        first = message[0]
        if isinstance(first, dict) and "event" in first:
            return first["event"]
        if isinstance(first, dict):
            return first

    if isinstance(message, dict) and "event" in message and isinstance(message["event"], dict):
        return message["event"]

    return message


def handler(event, context):
    # Input can come from EventBridge Pipe or manual test payloads.
    message = _normalize_event_message(event)
    detail = message.get("detail", {}) if isinstance(message, dict) else {}
    bucket = detail.get("bucket", {}).get("name")
    key = detail.get("object", {}).get("key")

    if not bucket or not key:
        raise ValueError("Missing S3 bucket or key in event payload")

    obj = s3.get_object(Bucket=bucket, Key=key)
    body = obj["Body"].read().decode("utf-8")
    parsed = json.loads(body)

    records = parsed if isinstance(parsed, list) else [parsed]

    return {
        "meta": {
            "bucket": bucket,
            "key": key,
        },
        "records": records,
    }
