# agent-inspector-sample-agent

This project is a standalone sample agent that consumes `agent-inspector-sdk` the same way a real downstream agent project would.

It is intentionally outside the SDK repository so the integration stays realistic and reusable.

## What It Demonstrates

- a LangGraph workflow with explicit decision points
- SDK attachment at those decision points through `agent_inspector_sdk.decision(...)`
- local mock execution for fast development
- Bedrock-backed routing for AWS-connected runs
- an AgentCore-ready runtime wrapper and container packaging flow

## Project Layout

```text
agent-inspector-sample-agent/
├── pyproject.toml
├── README.md
├── src/
│   └── agent_inspector_sample_agent/
│       ├── __init__.py
│       └── langgraph_bedrock_agent.py
└── tests/
    └── test_langgraph_bedrock_agent.py
```

## Prerequisites

The sample agent depends on two things:

1. the SDK library
2. the LangGraph/LangChain runtime packages
3. Agentcore CDK

For local sibling-repo development, install both projects into the same environment.

If the SDK and sample agent are separate repositories and the SDK is not published yet,
use the SDK wheel handoff flow described below.

## Local SDK Wheel Handoff (Two Repos)

Use this when `agent-inspector-sdk` is in a different repository and you want to test
sample-agent with a real built artifact.

1. Build the SDK wheel in the SDK repo:

```powershell
cd <path-to-agent-inspector-sdk>
python.exe -m pip wheel . --no-deps --wheel-dir .\dist
```

2. Copy the wheel into this repo under `vendor/wheels/`:

```text
agent-inspector-sample-agent/
└── vendor/
  └── wheels/
    └── agent_inspector_sdk-0.1.0-py3-none-any.whl
```

3. Install that wheel in the sample-agent environment:

```powershell
cd <path-to-agent-inspector-sample-agent>
python.exe -m pip install --force-reinstall --no-deps .\vendor\wheels\agent_inspector_sdk-0.1.0-py3-none-any.whl
```

4. Install or update sample-agent dependencies and run tests:

```powershell
python.exe -m pip install -e .[dev]
python.exe -m pytest -q tests\test_langgraph_bedrock_agent.py
```

Tip: bump SDK version on each SDK change (for example `0.1.0` to `0.1.1`) so wheel
updates are explicit and easy to track.

## AgentCore-Friendly Entry Point

The sample exports `handler(event, context)` for Lambda-style integrations and `agentcore_runtime.lambda_handler(event, context)` for AgentCore/container-style deployments.

Example payload:

```json
{
  "user_input": "I was billed twice for the same invoice",
  "use_bedrock": true,
  "dry_run": false,
  "session_id": "session-123",
  "trace_id": "trace-456"
}
```

### If you deploy manually using AgentCore CLI/console with code zip

Required:

- `src/`
- `tests/` (recommended to keep)
- `pyproject.toml`
- `README.md`
- `agentcore/agentcore.json`
- `agentcore/aws-targets.json` (or your target profile equivalent)

Optional (safe to remove):

- `agentcore/cdk/` (only needed for IaC/CDK-based provisioning)
- `deploy/agentcore/` (only needed for container build workflow)
- `Dockerfile` at repo root (only needed for containerized deployment)

## AWS Deployment Steps

Follow these steps to deploy the agent using AgentCore:

### Prerequisites

- AWS credentials/profile configured and available to the CLI
- Node.js and `npm` installed (LTS recommended)
- Python 3.11+ installed

### Deployment Commands

From the repository root (Windows PowerShell):

```powershell
# Step 1: Create virtual environment
python -m venv .venv

# Step 2: Install AgentCore CLI globally
npm install -g @aws/agentcore

# Step 3: Install SDK wheel
pip install --force-reinstall --no-deps .\vendor\wheels\agent_inspector_sdk-0.1.0-py3-none-any.whl

# Step 4: Install project dependencies
pip install -e .[dev]

# Step 5: Build CDK stack
cd agentcore
cd cdk
npm install
npm run build

# Step 6: Navigate back to root
cd .. / ..

# Step 7: Set AWS profile
$env:AWS_PROFILE="your-profile"

# Step 8: Validate configuration
agentcore validate --json

# Step 9: Package the agent
agentcore package -d .

# Step 10: Deploy to AWS
agentcore deploy --target default --yes --verbose

# Step 11: Invoke the agent (optional - for testing)
agentcore invoke --target default --runtime langgraph_support_agent --prompt "I was billed so many time for same transaction" -- json
```

### Troubleshooting

- If `npm run build` fails, run `npm install` and inspect the error output. Common causes: missing dependencies or incorrect Node version.
- Ensure `$env:AWS_PROFILE` is set to a valid AWS profile with appropriate permissions.
- For the invoke step, replace the prompt with your test input as needed.