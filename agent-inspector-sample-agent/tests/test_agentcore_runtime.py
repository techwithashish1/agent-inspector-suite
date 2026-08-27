from __future__ import annotations

import json
import os
from unittest.mock import patch

from agent_inspector_sample_agent.agentcore_runtime import invoke, normalize_event


def test_normalize_event_merges_body_payload() -> None:
    event = {
        "headers": {"x-test": "1"},
        "body": json.dumps({"user_input": "Need a refund", "dry_run": True, "sessionId": "abc"}),
    }

    normalized = normalize_event(event)

    assert normalized["user_input"] == "Need a refund"
    assert normalized["dry_run"] is True
    assert normalized["sessionId"] == "abc"


def test_invoke_returns_bad_request_when_no_user_input() -> None:
    response = invoke({})

    assert response["statusCode"] == 400
    body = json.loads(response["body"])
    assert body["error"] == "user_input is required"


def test_invoke_uses_bedrock_when_env_flag_is_enabled() -> None:
    with patch.dict(os.environ, {"AGENT_INSPECTOR_USE_BEDROCK": "true"}, clear=False):
        with patch("agent_inspector_sample_agent.langgraph_bedrock_agent.run_agent", return_value={"route": "billing", "response": "ok"}) as mock_run:
            response = invoke({"user_input": "Need a refund"})

    assert response["statusCode"] == 200
    assert mock_run.call_args.kwargs["use_bedrock"] is True