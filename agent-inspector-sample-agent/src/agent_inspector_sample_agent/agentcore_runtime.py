from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

if __package__ is None or __package__ == "":
    PACKAGE_ROOT = Path(__file__).resolve().parents[1]
    WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
    SDK_SRC = WORKSPACE_ROOT / "agent-inspector-sdk" / "src"
    for candidate in (PACKAGE_ROOT, SDK_SRC):
        if str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))

from dotenv import load_dotenv

# Local dev: .env lives two levels up (agent-inspector-sample-agent/)
# In-container: env vars injected by AgentCore runtime, load_dotenv is a no-op
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_ENV_FILE, override=False)

try:
    from bedrock_agentcore import BedrockAgentCoreApp
    _agentcore_app = BedrockAgentCoreApp()

    @_agentcore_app.entrypoint
    def agentcore_handler(request: dict[str, Any]) -> dict[str, Any]:
        """BedrockAgentCoreApp entrypoint — invoked by the AgentCore Runtime."""
        return invoke(request)

except ImportError:
    _agentcore_app = None  # type: ignore[assignment]


def _load_json_payload(raw_value: Any) -> dict[str, Any]:
    if isinstance(raw_value, dict):
        return raw_value
    if isinstance(raw_value, str) and raw_value.strip():
        loaded = json.loads(raw_value)
        if isinstance(loaded, dict):
            return loaded
    return {}


def normalize_event(event: Any) -> dict[str, Any]:
    if isinstance(event, list):
        # Some runtimes may pass message arrays; use the first object payload when present.
        if event and isinstance(event[0], dict):
            return normalize_event(event[0])
        return {}

    if isinstance(event, dict):
        if "body" in event:
            try:
                body_payload = _load_json_payload(event["body"])
            except json.JSONDecodeError:
                body_payload = {}
            merged = {**event, **body_payload}
            merged.pop("body", None)
            return merged
        return event

    if isinstance(event, str):
        return _load_json_payload(event)

    return {}


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "y", "on"}:
            return True
        if normalized in {"0", "false", "no", "n", "off", ""}:
            return False
    return default


def invoke(event: Any) -> dict[str, Any]:
    # Import agent workflow lazily to keep runtime initialization within AgentCore limits.
    from agent_inspector_sample_agent.langgraph_bedrock_agent import run_agent

    payload = normalize_event(event)
    user_input = str(
        payload.get("user_input")
        or payload.get("input")
        or payload.get("inputText")
        or payload.get("prompt")
        or ""
    ).strip()
    if not user_input:
        return {"statusCode": 400, "body": json.dumps({"error": "user_input is required"})}

    raw_use_bedrock = payload.get("use_bedrock", payload.get("useBedrock"))
    use_bedrock = _coerce_bool(raw_use_bedrock, _env_flag("AGENT_INSPECTOR_USE_BEDROCK", False))

    result = run_agent(
        user_input=user_input,
        use_bedrock=use_bedrock,
        dry_run=payload.get("dry_run"),
        session_id=payload.get("session_id") or payload.get("sessionId"),
        trace_id=payload.get("trace_id") or payload.get("traceId"),
    )
    return {"statusCode": 200, "body": json.dumps(result)}


def lambda_handler(event: Any, context: Any | None = None) -> dict[str, Any]:
    del context
    return invoke(event)


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentCore-ready runtime wrapper for the sample agent")
    parser.add_argument("--input", help="User input to process")
    parser.add_argument("--event-file", help="Read a JSON event payload from file")
    parser.add_argument("--use-bedrock", action="store_true", help="Use Bedrock instead of mock routing")
    parser.add_argument("--dry-run", action="store_true", help="Do not enqueue events to S3")
    args = parser.parse_args()

    if args.event_file:
        payload = json.loads(Path(args.event_file).read_text(encoding="utf-8"))
    elif args.input:
        payload = {"user_input": args.input, "use_bedrock": args.use_bedrock, "dry_run": args.dry_run}
    else:
        payload = json.loads(sys.stdin.read() or "{}")

    response = invoke(payload)
    print(response["body"])


if __name__ == "__main__":
    # When run as a container entrypoint (`python -m agent_inspector_sample_agent.agentcore_runtime`)
    # with no CLI arguments, start the BedrockAgentCoreApp ASGI server on port 8080
    # (the port AgentCore Runtime expects).  Fall back to the CLI main() for local testing.
    if len(sys.argv) == 1:
        if _agentcore_app is None:
            raise RuntimeError(
                "bedrock_agentcore is not installed. Add 'bedrock-agentcore' to project dependencies for CodeZip runtime startup."
            )
        _agentcore_app.run()
    else:
        main()