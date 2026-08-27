"""
Single Lambda router for AWS Bedrock AgentCore agent runtimes.

Input event shape (invoked manually, e.g. via `aws lambda invoke` or the
Lambda console test button):

    {
        "agent": "resource_utilization_agent",   # required - key into AGENTS_CONFIG
        "input": { ... }                          # optional - arbitrary JSON payload
                                                    #   sent to the agent runtime.
                                                    #   If omitted, "prompt" is used instead.
        "prompt": "some text",                     # optional shorthand for {"prompt": "..."}
        "sessionId": "..."                         # optional - reuse a session across calls.
                                                    #   Auto-generated (UUID4) if not provided.
    }

The set of available agents and their AgentCore Runtime ARNs is configured
via the AGENTS_CONFIG environment variable (JSON), set in template.yaml.
"""

import json
import logging
import os
import uuid

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

AGENTS = json.loads(os.environ.get("AGENTS_CONFIG", "{}"))
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")

_client = boto3.client("bedrock-agentcore", region_name=AWS_REGION)


def handler(event, context):
    logger.info("Received event: %s", json.dumps(event))

    agent_key = event.get("agent")
    if not agent_key:
        return _error(400, f"Missing required field 'agent'. Available agents: {sorted(AGENTS)}")

    agent_cfg = AGENTS.get(agent_key)
    if not agent_cfg:
        return _error(400, f"Unknown agent '{agent_key}'. Available agents: {sorted(AGENTS)}")

    payload = event.get("input")
    if payload is None:
        payload = {"prompt": event.get("prompt", "")}

    # AgentCore requires a runtimeSessionId of 33+ characters.
    # str(uuid.uuid4()) is 36 chars, so it satisfies this on its own.
    session_id = event.get("sessionId") or str(uuid.uuid4())

    invoke_kwargs = {
        "agentRuntimeArn": agent_cfg["arn"],
        "runtimeSessionId": session_id,
        "payload": json.dumps(payload).encode("utf-8"),
    }
    qualifier = agent_cfg.get("qualifier")
    if qualifier:
        invoke_kwargs["qualifier"] = qualifier

    try:
        response = _client.invoke_agent_runtime(**invoke_kwargs)
    except ClientError as e:
        logger.exception("AgentCore invocation failed for agent '%s'", agent_key)
        message = e.response.get("Error", {}).get("Message", str(e))
        return _error(502, f"AgentCore invocation failed: {message}")

    body = _read_body(response.get("response"))

    return {
        "statusCode": 200,
        "agent": agent_key,
        "sessionId": session_id,
        "contentType": response.get("contentType"),
        "response": body,
    }


def _read_body(body_stream):
    """Fully buffer the (potentially streaming) AgentCore response body and
    parse it as JSON when possible, falling back to raw text."""
    if body_stream is None:
        return None

    raw = body_stream.read() if hasattr(body_stream, "read") else body_stream
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")

    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return raw


def _error(status_code, message):
    logger.error(message)
    return {"statusCode": status_code, "error": message}
