from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any, TypedDict

from dotenv import load_dotenv

if __package__ is None or __package__ == "":
    _PACKAGE_ROOT = Path(__file__).resolve().parents[1]
    _WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
    _SDK_SRC = _WORKSPACE_ROOT / "agent-inspector-sdk" / "src"
    for _candidate in (_PACKAGE_ROOT, _SDK_SRC):
        if str(_candidate) not in sys.path:
            sys.path.insert(0, str(_candidate))

import agent_inspector_sdk as sdk

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_ENV_FILE, override=False)


class AgentState(TypedDict, total=False):
    user_input: str
    trace_id: str
    session_id: str
    use_bedrock: bool
    route: str
    rationale: str
    confidence: float
    response: str
    classify_span_id: str
    respond_span_id: str


ROUTES = ["billing", "technical_support", "general"]

CLASSIFICATION_PROMPT = """You are a support triage agent.
Classify the user request into exactly one route from this list:
- billing
- technical_support
- general

Return strict JSON with keys:
- route
- rationale
- confidence

User request:
{user_input}
"""


def _env_flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _resolve_session_id(session_id: str | None) -> str:
    return session_id or str(uuid.uuid4())


def configure_sdk(*, session_id: str | None = None, dry_run: bool | None = None) -> str:
    resolved_session_id = _resolve_session_id(session_id)
    resolved_dry_run = dry_run if dry_run is not None else _env_flag("AGENT_INSPECTOR_DRY_RUN", True)

    sdk.configure(
        s3_bucket=os.getenv("AGENT_INSPECTOR_S3_BUCKET", "local-audit-bucket"),
        org_id=os.getenv("AGENT_INSPECTOR_ORG_ID", "org-demo"),
        team_id=os.getenv("AGENT_INSPECTOR_TEAM_ID", "platform"),
        agent_id=os.getenv("AGENT_INSPECTOR_AGENT_ID", "langgraph-support-agent"),
        env=os.getenv("AGENT_INSPECTOR_ENV", "dev"),
        session_id=resolved_session_id,
        compliance_mode=os.getenv("AGENT_INSPECTOR_COMPLIANCE_MODE", "best_effort"),
        flush_interval_s=int(os.getenv("AGENT_INSPECTOR_FLUSH_INTERVAL_S", "5")),
        s3_key_prefix=os.getenv("AGENT_INSPECTOR_S3_KEY_PREFIX", "events"),
        dry_run=resolved_dry_run,
    )
    return resolved_session_id


def _mock_route(user_input: str) -> dict[str, Any]:
    lower = user_input.lower()
    if any(token in lower for token in ["refund", "invoice", "bill", "charge", "payment"]):
        return {
            "route": "billing",
            "rationale": "Detected billing-related keywords in the request.",
            "confidence": 0.91,
        }
    if any(token in lower for token in ["bug", "error", "crash", "login", "failed", "exception"]):
        return {
            "route": "technical_support",
            "rationale": "Detected technical issue keywords in the request.",
            "confidence": 0.89,
        }
    return {
        "route": "general",
        "rationale": "No strong billing or technical indicators were present.",
        "confidence": 0.72,
    }


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                chunks.append(str(item.get("text", "")))
            else:
                chunks.append(str(item))
        return "\n".join(chunk for chunk in chunks if chunk)
    return str(content)


def _parse_bedrock_json(text: str, fallback: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        return {
            "route": fallback,
            "rationale": f"Model output was not valid JSON. Raw output: {cleaned}",
            "confidence": 0.5,
        }

    route = str(payload.get("route", fallback))
    if route not in ROUTES:
        route = fallback

    _CONFIDENCE_MAP = {"high": 0.9, "medium": 0.6, "low": 0.3}
    raw_conf = payload.get("confidence", 0.5)
    if isinstance(raw_conf, str):
        confidence = _CONFIDENCE_MAP.get(raw_conf.lower().strip(), 0.5)
    else:
        try:
            confidence = float(raw_conf)
        except (TypeError, ValueError):
            confidence = 0.5

    return {
        "route": route,
        "rationale": str(payload.get("rationale", "No rationale supplied by model.")),
        "confidence": max(0.0, min(confidence, 1.0)),
    }


def _bedrock_route(user_input: str) -> dict[str, Any]:
    from langchain_aws import ChatBedrockConverse

    model_id = os.getenv("BEDROCK_MODEL_ID")
    if not model_id:
        raise ValueError("BEDROCK_MODEL_ID must be set when use_bedrock=True")

    region_name = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "us-east-1"
    model = ChatBedrockConverse(model=model_id, region_name=region_name, temperature=0)
    response = model.invoke(CLASSIFICATION_PROMPT.format(user_input=user_input))
    return _parse_bedrock_json(_message_text(response.content), fallback="general")


def _generate_response(route: str, user_input: str) -> str:
    del user_input
    if route == "billing":
        return (
            "I have routed this to billing support. Include invoice IDs, charge dates, and the last "
            "four digits of the payment method when you create the ticket."
        )
    if route == "technical_support":
        return (
            "I have routed this to technical support. Include reproduction steps, timestamps, and any "
            "error message you saw so the team can investigate quickly."
        )
    return (
        "I have classified this as a general request. Start with a concise description of the request "
        "and the outcome you want."
    )


def _classify_request(state: AgentState) -> AgentState:
    user_input = state["user_input"]
    use_bedrock = state.get("use_bedrock", False)
    outcome = _bedrock_route(user_input) if use_bedrock else _mock_route(user_input)

    span_id = sdk.decision(
        action="classify_request",
        options_considered=ROUTES,
        selected_option=outcome["route"],
        selection_reason=outcome["rationale"],
        confidence=outcome["confidence"],
        metadata={
            "audit_trace_id": state["trace_id"],
            "prompt": CLASSIFICATION_PROMPT.format(user_input=user_input),
            "model_name": os.getenv("BEDROCK_MODEL_ID", "mock-router") if use_bedrock else "mock-router",
            "model_provider": "aws_bedrock" if use_bedrock else "mock",
            "context_additional_fields": {"sample.workflow": "support_triage"},
        },
    )

    state.update(
        {
            "route": outcome["route"],
            "rationale": outcome["rationale"],
            "confidence": outcome["confidence"],
            "classify_span_id": span_id,
        }
    )
    return state


def _draft_response(state: AgentState) -> AgentState:
    response = _generate_response(state["route"], state["user_input"])
    span_id = sdk.decision(
        action="draft_response",
        options_considered=ROUTES,
        selected_option=state["route"],
        selection_reason="Generated response template based on classified route.",
        confidence=state.get("confidence", 0.5),
        parent_span_id=state.get("classify_span_id"),
        metadata={
            "audit_trace_id": state["trace_id"],
            "prompt": f"Generate a support response for route={state['route']} and input={state['user_input']}",
            "model_name": "template-responder",
            "model_provider": "local",
        },
    )
    state.update({"response": response, "respond_span_id": span_id})
    return state


def build_graph():
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(AgentState)
    graph.add_node("classify_request", _classify_request)
    graph.add_node("draft_response", _draft_response)
    graph.add_edge(START, "classify_request")
    graph.add_edge("classify_request", "draft_response")
    graph.add_edge("draft_response", END)
    return graph.compile()


def run_agent(
    user_input: str,
    *,
    use_bedrock: bool = False,
    dry_run: bool | None = None,
    session_id: str | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    resolved_trace_id = trace_id or str(uuid.uuid4())
    resolved_session_id = configure_sdk(session_id=session_id, dry_run=dry_run)
    app = build_graph()

    result = app.invoke(
        {
            "user_input": user_input,
            "trace_id": resolved_trace_id,
            "session_id": resolved_session_id,
            "use_bedrock": use_bedrock,
        }
    )
    flush_warning: str | None = None
    try:
        sdk.flush()
    except Exception as exc:
        # Keep user-facing invocation successful even if governance event flush fails.
        flush_warning = str(exc)

    response = {
        "trace_id": resolved_trace_id,
        "session_id": resolved_session_id,
        "route": result["route"],
        "rationale": result["rationale"],
        "confidence": result["confidence"],
        "response": result["response"],
        "classify_span_id": result["classify_span_id"],
        "respond_span_id": result["respond_span_id"],
    }
    if flush_warning:
        response["flush_warning"] = flush_warning
    return response


def handler(event: Any, context: Any | None = None) -> dict[str, Any]:
    del context
    if isinstance(event, list):
        event = event[0] if event and isinstance(event[0], dict) else {}
    if not isinstance(event, dict):
        event = {}
    user_input = str(event.get("user_input") or event.get("input") or event.get("inputText") or event.get("prompt") or "").strip()
    if not user_input:
        return {"statusCode": 400, "body": json.dumps({"error": "user_input is required"})}

    result = run_agent(
        user_input=user_input,
        use_bedrock=bool(event.get("use_bedrock", False)),
        dry_run=event.get("dry_run"),
        session_id=event.get("session_id"),
        trace_id=event.get("trace_id"),
    )
    return {"statusCode": 200, "body": json.dumps(result)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the sample LangGraph + Agent Inspector agent")
    parser.add_argument("--input", required=True, help="User request to process")
    parser.add_argument("--use-bedrock", action="store_true", help="Use Bedrock instead of mock routing")
    parser.add_argument("--dry-run", action="store_true", help="Do not enqueue events to S3")
    args = parser.parse_args()

    result = run_agent(args.input, use_bedrock=args.use_bedrock, dry_run=args.dry_run or None)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()