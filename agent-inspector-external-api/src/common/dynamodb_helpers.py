import base64
import json
import os
from decimal import Decimal

import boto3


def get_table_name(env_name, default):
    return os.getenv(env_name, default)


def get_dynamodb_resource():
    return boto3.resource("dynamodb", region_name=os.getenv("DEPLOYMENT_REGION", "us-east-1"))


def get_table(table_name):
    return get_dynamodb_resource().Table(table_name)


def serialize_value(value):
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, list):
        return [serialize_value(v) for v in value]
    if isinstance(value, dict):
        return {k: serialize_value(v) for k, v in value.items()}
    return value


def json_response(status_code, payload):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(serialize_value(payload), default=str),
    }


def error_response(status_code, error_code, message, details=None):
    payload = {"error_code": error_code, "message": message}
    if details:
        payload["details"] = details
    return json_response(status_code, payload)


def parse_limit(event, default=20, max_limit=100):
    value = (event.get("queryStringParameters") or {}).get("limit")
    if not value:
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError("limit must be an integer")
    if parsed < 1:
        parsed = 1
    if parsed > max_limit:
        parsed = max_limit
    return parsed


def parse_next_token(event):
    token = (event.get("queryStringParameters") or {}).get("next_token")
    if not token:
        return None
    try:
        return json.loads(base64.b64decode(token).decode("utf-8"))
    except Exception:
        raise ValueError("next_token is invalid")


def encode_next_token(last_evaluated_key):
    if not last_evaluated_key:
        return None
    return base64.b64encode(json.dumps(last_evaluated_key).encode("utf-8")).decode("utf-8")


def get_query_param(event, key):
    return (event.get("queryStringParameters") or {}).get(key)


def get_path_param(event, key):
    return (event.get("pathParameters") or {}).get(key)
