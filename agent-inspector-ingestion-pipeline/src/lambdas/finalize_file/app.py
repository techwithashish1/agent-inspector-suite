import os
import boto3

s3 = boto3.client("s3")
PROCESSED_PREFIX = os.environ.get("PROCESSED_PREFIX", "processed/")
FAILED_PREFIX = os.environ.get("FAILED_PREFIX", "failed/")


def _extract_meta(payload):
    event_data = payload
    if isinstance(event_data, list) and event_data:
        first = event_data[0]
        if isinstance(first, dict):
            event_data = first

    if not isinstance(event_data, dict):
        return {}

    meta = event_data.get("read", {}).get("meta", {})
    if meta:
        return meta

    # Fallback for alternate wrappers.
    return event_data.get("meta", {})


def handler(event, context):
    meta = _extract_meta(event)
    bucket = meta.get("bucket")
    key = meta.get("key")

    if not bucket or not key:
        return {"status": "skipped", "reason": "Missing bucket/key in state"}

    target_prefix = PROCESSED_PREFIX
    target_key = f"{target_prefix}{key.split('/', 1)[-1]}"

    s3.copy_object(Bucket=bucket, CopySource={"Bucket": bucket, "Key": key}, Key=target_key)
    s3.delete_object(Bucket=bucket, Key=key)

    return {
        "status": "ok",
        "moved_to": f"s3://{bucket}/{target_key}",
    }
