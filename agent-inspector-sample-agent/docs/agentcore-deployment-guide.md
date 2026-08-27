# AgentCore Deployment Guide (CodeZip + Local SDK Wheel)

This guide captures the exact deployment workflow used in this repository, including the fixes required for local wheel-based dependency resolution.

## 1. Prerequisites

Install and verify these tools:

```powershell
python --version
node --version
npm --version
aws --version
agentcore --version
```

Expected:
- Python 3.11+
- Node.js 18+
- AWS CLI v2
- AgentCore CLI available in PATH

## 2. Open Project and Virtual Environment

From a clean shell:

```powershell
cd C:\my-git\ai-governance-model\agent-inspector-sample-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## 3. Install SDK Wheel and Project Dependencies

Install the local SDK wheel (must use the full path under vendor/wheels):

```powershell
pip install --force-reinstall --no-deps .\vendor\wheels\agent_inspector_sdk-0.1.0-py3-none-any.whl
```

Install the sample agent project dependencies:

```powershell
pip install -e .[dev]
```

Optional checks:

```powershell
Get-ChildItem .\vendor\wheels\
Test-Path .\vendor\wheels\agent_inspector_sdk-0.1.0-py3-none-any.whl
```

## 4. Install AgentCore CDK Dependencies

The AgentCore deploy flow builds the CDK TypeScript app in agentcore/cdk.

```powershell
cd .\agentcore\cdk
npm install
npm run build
cd ..\..
```

## 5. Configure AgentCore Runtime Spec

Update project runtime config in [agentcore/agentcore.json](agentcore/agentcore.json):
- build: CodeZip
- entrypoint: src/agent_inspector_sample_agent/agentcore_runtime.py
- codeLocation: .
- runtimeVersion: PYTHON_3_11
- envVars values for your AWS account

Important: codeLocation must be . for this repo layout.
Using ../ causes synth/package to look for pyproject.toml in the parent folder and fail.

## 6. Configure Local Wheel Source for Build Resolver

Because agent-inspector-sdk is not published to a public registry, add a uv source override in [pyproject.toml](pyproject.toml):

```toml
[tool.uv.sources]
agent-inspector-sdk = { path = "vendor/wheels/agent_inspector_sdk-0.1.0-py3-none-any.whl" }
```

This allows AgentCore/CDK packaging dependency resolution to use the local wheel.

## 7. Configure AWS Credentials

Use one of the following.

### Option A: SSO (recommended)

```powershell
aws configure sso --profile agentcore-default
aws sso login --profile agentcore-default
$env:AWS_PROFILE = "agentcore-default"
```

### Option B: Access Keys

```powershell
$env:AWS_ACCESS_KEY_ID = "<your-access-key-id>"
$env:AWS_SECRET_ACCESS_KEY = "<your-secret-access-key>"
$env:AWS_SESSION_TOKEN = "<your-session-token>"   # only for temp creds
$env:AWS_REGION = "us-east-1"
```

Verify authentication:

```powershell
aws sts get-caller-identity
```

## 8. Configure Deployment Target

Edit [agentcore/aws-targets.json](agentcore/aws-targets.json):
- name: default
- account: your real AWS account ID
- region: your target region (for example us-east-1)

## 9. Validate and Preflight

```powershell
agentcore validate --json
agentcore package -d .
agentcore deploy --target default --dry-run --json
```

## 10. Bootstrap and Deploy

If dry-run returns:
- AWS environment needs bootstrapping. Run with --yes to auto-bootstrap.

Run full deploy with bootstrap confirmation:

```powershell
agentcore deploy --target default --yes --verbose
```

## 11. Verify Deployment

```powershell
agentcore status --target default
agentcore status --target default --runtime langgraph_support_agent
```

## 12. Invoke the Deployed Agent

```powershell
agentcore invoke --target default --runtime langgraph_support_agent --prompt "I was billed twice for the same invoice"
```

JSON output mode:

```powershell
agentcore invoke --target default --runtime langgraph_support_agent --prompt "I was billed twice for the same invoice" --json
```

## 13. Troubleshooting Runbook

### Error: No AWS credentials configured

Fix:
- Run aws login, or
- Configure SSO profile and set AWS_PROFILE, or
- Set AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY

Verify:

```powershell
aws sts get-caller-identity
```

### Error: 'tsc' is not recognized

Fix:

```powershell
cd .\agentcore\cdk
npm install
npm run build
cd ..\..
```

### Error: Required project file not found: ...\pyproject.toml (parent folder)

Cause:
- codeLocation set to ../

Fix:
- Set codeLocation to . in [agentcore/agentcore.json](agentcore/agentcore.json)

### Error: agent-inspector-sdk not found in package registry

Cause:
- dependency resolver cannot find private/local package

Fix:
- Add [tool.uv.sources] mapping in [pyproject.toml](pyproject.toml) to local wheel path

### Error: AWS environment needs bootstrapping

Fix:

```powershell
agentcore deploy --target default --yes --verbose
```

### Error: Runtime initialization time exceeded (30s)

Cause:
- Too much work at module import time can exceed AgentCore initialization limits.

Fix applied in this repo:
- Deferred agent import in runtime wrapper until request handling.
- Deferred LangGraph import until graph build execution.

Changed files:
- src/agent_inspector_sample_agent/agentcore_runtime.py
- src/agent_inspector_sample_agent/langgraph_bedrock_agent.py

After code changes:

```powershell
agentcore deploy --target default --yes --verbose
agentcore status --target default --runtime langgraph_support_agent
agentcore invoke --target default --runtime langgraph_support_agent --prompt "I was billed twice for the same invoice" --json
```

If timeout persists, inspect runtime logs with an authenticated shell:

```powershell
agentcore logs --runtime langgraph_support_agent --since 30m --limit 200
```

## 14. Useful Logs

AgentCore deploy logs are written under:

- agentcore/.cli/logs/deploy/

Example command to view the latest file:

```powershell
Get-ChildItem .\agentcore\.cli\logs\deploy\ | Sort-Object LastWriteTime -Descending | Select-Object -First 1
```

Then inspect it:

```powershell
Get-Content .\agentcore\.cli\logs\deploy\<log-file-name>.log
```
