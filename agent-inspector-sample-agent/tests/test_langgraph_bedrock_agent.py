from __future__ import annotations

import json

from agent_inspector_sample_agent.langgraph_bedrock_agent import handler, run_agent


def test_run_agent_mock_mode_billing_route() -> None:
    result = run_agent(
        "I need a refund for an invoice that was charged twice.",
        use_bedrock=False,
        dry_run=True,
        session_id="session-test-1",
        trace_id="trace-test-1",
    )

    assert result["route"] == "billing"
    assert result["session_id"] == "session-test-1"
    assert result["trace_id"] == "trace-test-1"
    assert result["classify_span_id"]
    assert result["respond_span_id"]


def test_handler_returns_json_payload() -> None:
    response = handler(
        {
            "user_input": "The application crashes during login.",
            "use_bedrock": False,
            "dry_run": True,
            "session_id": "session-test-2",
            "trace_id": "trace-test-2",
        }
    )

    assert response["statusCode"] == 200
    payload = json.loads(response["body"])
    assert payload["route"] == "technical_support"
    assert payload["session_id"] == "session-test-2"