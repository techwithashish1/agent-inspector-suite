# agent-inspector-sdk

`agent-inspector-sdk` is the Python instrumentation library for Agent Inspector. It captures agent decisions as governance events, hashes them into a canonical audit payload, and persists them to S3 through a buffered flush engine.

![alt text](image.png)

This repository currently implements Epic 1 of the platform:

- configuration validation
- canonical event schema and hashing
- asynchronous flush engine
- S3 write path with temporary fallback buffer
- public API with `configure()`, `decision()`, and `flush()`

## What This SDK Does

At runtime the SDK follows this flow:

1. `configure()` validates required identifiers and runtime settings.
2. `decision()` creates a structured `DecisionEvent` and computes a canonical SHA-256 hash.
3. In normal mode, events are queued in memory and written to S3 by the flush engine.
4. In `best_effort` mode, failed S3 writes are buffered to a temp directory for retry.
5. In `strict` mode, unrecoverable write failures raise `InspectorWriteError`.
6. In `dry_run` mode, event creation and connectivity checks run, but events are not enqueued.

## Repository Layout

```text
agent-inspector-sdk/
├── README.md
├── pyproject.toml
├── src/
│   └── agent_inspector_sdk/
│       ├── __init__.py      # public API: configure, decision, flush
│       ├── _config.py       # config model and validation
│       ├── _schema.py       # event schema and canonical hashing
│       ├── _flush.py        # in-memory queue and background flush loop
│       └── _s3.py           # S3 persistence and temp-file retry buffer
└── tests/
    ├── unit/
    └── integration/
```

## Requirements

- Python 3.11+
- AWS credentials available for real S3 writes
- Access to the target audit bucket if `dry_run=False`

Production dependency:

- `boto3`

Optional but recommended for development:

- `pytest`
- `pytest-cov`
- `ruff`
- `mypy`
- `structlog`

## Install

## Build A Wheel For Downstream Repos

If downstream projects (like sample-agent) are in separate repositories and you are not
publishing yet, distribute the SDK as a wheel artifact.

### Build the wheel

```bash
python -m pip wheel . --no-deps --wheel-dir ./dist
```

Or on Windows PowerShell, use the helper script:

```powershell
.\scripts\build-wheel.ps1 -PythonExe python.exe
```

The output wheel is created under `dist/`, for example:

```text
dist/agent_inspector_sdk-0.1.0-py3-none-any.whl
```

### Handoff to a downstream repo

Copy the wheel to the downstream repository (for example `vendor/wheels/`) and install it:

```bash
python -m pip install --force-reinstall --no-deps ./vendor/wheels/agent_inspector_sdk-0.1.0-py3-none-any.whl
```

Versioning tip: increase SDK version whenever behavior changes so downstream updates are
explicit and reproducible.

### Install from source

```bash
pip install -e .
```

### Install with development tools

```bash
pip install -e .[dev]
```

### If your corporate package index does not mirror dev tools

Use PyPI explicitly for local development:

```bash
python -m pip install --index-url https://pypi.org/simple --trusted-host pypi.org -e .[dev]
```

## Quick Start

```python
import agent_inspector_sdk as sdk

sdk.configure(
    s3_bucket="my-audit-bucket",
    org_id="org-acme",
    team_id="risk",
    agent_id="agent-risk-scorer",
    env="dev",
)

span_id = sdk.decision(
    action="select_policy",
    options_considered=["allow", "review", "deny"],
    selected_option="review",
    selection_reason="confidence below policy threshold",
    confidence=0.71,
    metadata={
        "model_name": "gpt-4.1",
        "model_provider": "openai",
        "prompt": "Should this claim be escalated?",
    },
)

sdk.flush()
print(span_id)
```

## Public API

### `configure(...)`

Initializes the SDK singleton and, when not in dry-run mode, starts the flush engine.

Parameters:

- `s3_bucket`: target S3 bucket name
- `org_id`: organization identifier
- `team_id`: team identifier
- `agent_id`: unique agent identifier
- `env`: one of `dev`, `staging`, `prod`
- `session_id`: optional explicit session identifier; if omitted a UUID is generated
- `compliance_mode`: `best_effort` or `strict`
- `flush_interval_s`: flush cadence in seconds, must be in `[1, 60]`
- `s3_key_prefix`: top-level S3 key prefix, defaults to `events`
- `dry_run`: if `True`, validate config and attempt S3 connectivity without enqueueing events

Example:

```python
sdk.configure(
    s3_bucket="agent-inspector-audit",
    org_id="org-finance",
    team_id="underwriting",
    agent_id="quote-evaluator",
    env="prod",
    compliance_mode="best_effort",
    flush_interval_s=5,
    s3_key_prefix="events",
    dry_run=False,
)
```

### `decision(...)`

Creates a single decision event and returns a generated `span_id`.

Parameters:

- `action`: required action/result label for the span
- `options_considered`: optional list of evaluated options
- `selected_option`: optional selected option
- `selection_reason`: optional textual reasoning summary
- `confidence`: optional float confidence score
- `metadata`: optional dict carrying prompt, model, tool calls, additional fields, and trace metadata

Example:

```python
span_id = sdk.decision(
    action="route_to_manual_review",
    options_considered=["approve", "manual_review", "decline"],
    selected_option="manual_review",
    selection_reason="income proof was ambiguous",
    confidence=0.63,
    metadata={
        "audit_trace_id": "trace-123",
        "caller_type": "agent",
        "prompt": "Classify this submission",
        "conversation_history": "user: ...\nassistant: ...",
        "tool_calls": [
            {"tool_name": "policy_lookup", "status": "ok", "latency_ms": 28}
        ],
        "identity_additional_fields": {
            "customer.case_id": "case-44"
        },
    },
)
```

### `flush()`

Synchronously flushes any currently buffered events.

Use this before process shutdown in short-lived scripts and tests.

```python
sdk.flush()
```

## Event Schema

Every call to `decision()` creates a `DecisionEvent` with these top-level fields:

- `event_id`
- `audit_trace_id`
- `span_id`
- `parent_span_id`
- `schema_version`
- `event_time_utc`
- `event_time_epoch_ms`
- `identity`
- `temporal`
- `model`
- `context`
- `input`
- `reasoning`
- `tool_calls`
- `decision_points`
- `output`
- `governance`

### Canonical hash algorithm

The SDK computes the event hash exactly as follows:

```python
import hashlib
import json

def compute_event_hash(event_dict: dict) -> str:
    payload = {k: v for k, v in event_dict.items() if k != "governance"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

This is the critical cross-service contract. The same algorithm must remain byte-identical anywhere hashes are revalidated.

### Inline vs pointer behavior

Large text fields are stored inline only up to `4096` bytes.

- small values remain inline
- oversized `prompt` becomes `prompt_ref` plus `prompt_hash_sha256`
- oversized `conversation_history` becomes `conversation_history_ref` plus `conversation_history_hash_sha256`

## Additional Fields Contract

Section-specific `additional_fields` must be namespaced.

Valid:

```python
{"customer.case_id": "123"}
```

Invalid:

```python
{"case_id": "123"}
```

Reserved prefixes are rejected:

- `system`
- `governance`
- `agent_inspector`

## S3 Persistence Model

S3 object keys follow this structure:

```text
{s3_key_prefix}/{org_id}/{env}/{yyyy}/{mm}/{dd}/{agent_id}/{event_id}.json
```

Example:

```text
events/org-acme/prod/2026/05/13/agent-risk-scorer/7c5d....json
```

Objects are written with:

- `ContentType=application/json`
- `ServerSideEncryption=aws:kms`

## Buffering and Failure Handling

### In-memory queue

- queue capacity: `1000` events
- non-blocking enqueue
- when full, the oldest queued event is dropped to make room for the newest event

### Retry behavior

Retryable S3 error codes:

- `RequestTimeout`
- `ServiceUnavailable`
- `ThrottlingException`
- `SlowDown`
- `InternalError`

Backoff sequence:

- `0.1s`
- `0.2s`
- `0.4s`

### Temp-file fallback

In `best_effort` mode, failed events are written to:

```text
{tempdir}/agent_inspector/{org_id}/{agent_id}/
```

This buffer:

- is capped at `100` events
- evicts the oldest temp file when full
- is retried before new queue events are flushed

### Compliance modes

`best_effort`:

- write failures are buffered locally
- the process continues

`strict`:

- unrecoverable S3 failures raise `InspectorWriteError`
- the flush loop stops on strict write failures

## Dry Run Mode

`dry_run=True` is intended for validation and local smoke checks.

Behavior:

- configuration is validated
- session ID is generated if omitted
- S3 connectivity is attempted if a client can be created
- decision events are built but not enqueued
- `decision()` still returns a `span_id`

Example:

```python
sdk.configure(
    s3_bucket="my-audit-bucket",
    org_id="org-acme",
    team_id="risk",
    agent_id="agent-risk-scorer",
    env="dev",
    dry_run=True,
)

span_id = sdk.decision(action="smoke_test")
print(span_id)
```

## Local Development

### Create and activate a virtual environment

#### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

#### macOS / Linux

```bash
python -m venv .venv
source .venv/bin/activate
```

### Install the package

```bash
pip install -e .[dev]
```

### Run the tests

```bash
python -m pytest -q
python -m pytest tests/unit -v
python -m pytest tests/integration -v
```

## Sample Agent Integration

There is now a working sample agent in the sibling project `../agent-inspector-sample-agent` that shows how to attach this SDK to a LangGraph workflow.

Files:

- `../agent-inspector-sample-agent/src/agent_inspector_sample_agent/langgraph_bedrock_agent.py`
- `../agent-inspector-sample-agent/tests/test_langgraph_bedrock_agent.py`
- `../agent-inspector-sample-agent/README.md`

Local mock run:

```bash
python ../agent-inspector-sample-agent/src/agent_inspector_sample_agent/langgraph_bedrock_agent.py --input "I need a refund for a duplicate charge" --dry-run
```

Bedrock run:

```bash
BEDROCK_MODEL_ID=amazon.nova-lite-v1:0
AWS_REGION=us-east-1
AGENT_INSPECTOR_S3_BUCKET=your-audit-bucket
python ../agent-inspector-sample-agent/src/agent_inspector_sample_agent/langgraph_bedrock_agent.py --input "The app crashes after login" --use-bedrock
```

The sample exposes a `handler(event, context)` function so you can adapt it into the runtime contract you use for AWS deployment.

### Run code quality checks

```bash
ruff check src tests
mypy src
```

## Verified Test Status

The current implementation was validated locally with:

```bash
python -m pytest -q
```

Result at the time of writing:

```text
35 passed
```

## Minimal Smoke Script

Create a file such as `smoke_test.py`:

```python
import agent_inspector_sdk as sdk

sdk.configure(
    s3_bucket="example-bucket",
    org_id="org-demo",
    team_id="platform",
    agent_id="demo-agent",
    env="dev",
    dry_run=True,
)

span_id = sdk.decision(
    action="evaluate_request",
    options_considered=["approve", "review"],
    selected_option="review",
    selection_reason="confidence below threshold",
    confidence=0.74,
    metadata={"prompt": "Should the request be approved?"},
)

sdk.flush()
print(f"Span created: {span_id}")
```

Run it with:

```bash
python smoke_test.py
```

## How To Integrate This Into Another Agent

Typical integration pattern:

1. Configure the SDK once during service startup.
2. Call `decision()` wherever the agent makes a material decision.
3. Include trace metadata, prompts, tool calls, and namespaced extra fields in `metadata`.
4. Call `flush()` before shutdown for short-lived jobs.
5. Use `strict` mode only where loss of audit events must fail the workload.

Example wrapper:

```python
import agent_inspector_sdk as sdk


def bootstrap_inspector() -> None:
    sdk.configure(
        s3_bucket="agent-inspector-audit",
        org_id="org-acme",
        team_id="fraud",
        agent_id="claim-agent",
        env="prod",
        compliance_mode="best_effort",
        flush_interval_s=5,
    )


def choose_outcome(case_id: str, prompt: str) -> str:
    option = "manual_review"
    sdk.decision(
        action="claim_triage",
        options_considered=["approve", "manual_review", "deny"],
        selected_option=option,
        selection_reason="risk score exceeded auto-approve threshold",
        confidence=0.81,
        metadata={
            "prompt": prompt,
            "identity_additional_fields": {"claim.case_id": case_id},
        },
    )
    return option
```

## How To Reuse The Same Design In Another SDK

If you want to implement this same pattern in another language or package, keep these contracts stable:

1. Validate config eagerly and fail fast on missing identifiers.
2. Generate one immutable event object per decision.
3. Use a canonical JSON serialization with sorted keys and compact separators.
4. Exclude the `governance` block from the hash input.
5. Separate public API, schema, buffering, and persistence into distinct modules.
6. Use non-blocking enqueue so business logic is not slowed by network writes.
7. Add a local fallback buffer for transient storage failures.
8. Distinguish `best_effort` and `strict` compliance behavior explicitly.
9. Add tests for hash stability, flush behavior, buffering, and public API round trips.

## Troubleshooting

### `No module named pytest`

Install dev dependencies:

```bash
python -m pip install --index-url https://pypi.org/simple --trusted-host pypi.org -e .[dev]
```

### AWS profile lookup fails during dry run

The SDK treats client initialization failures as non-fatal in `dry_run=True`, but real writes still need valid AWS credentials.

### `ConfigError: [env] must be one of: dev, staging, prod`

Use only:

- `dev`
- `staging`
- `prod`

### `InspectorWriteError`

This means strict compliance mode encountered an unrecoverable write failure. Switch to `best_effort` if local buffering is acceptable.

## Current Limitations

- The public Epic 1 API currently exposes only `configure()`, `decision()`, and `flush()`.
- Tool-call auto-instrumentation is not part of this repository yet.
- Distributed trace propagation is not part of this repository yet.
- Publishing to PyPI is not configured in this README yet.

## License

Internal project repository. Add the appropriate license policy before external distribution.
