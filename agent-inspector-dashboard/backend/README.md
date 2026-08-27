# Agent Inspector Dashboard API

Independent FastAPI backend for the Agent Inspector dashboard UI. Reads the
existing `agent-inspector-data-store-*` DynamoDB tables directly (same
tables described in `../../agent-inspector-external-api/docs/dynamodb-ingestion-design.md`)
and exposes dashboard-shaped endpoints - in particular a single "full flow"
endpoint that joins trace + spans + decisions + violations in one call, so
the UI doesn't have to make and stitch four separate requests per screen.

This project does **not** depend on, call, or modify
`agent-inspector-external-api`. It is deployed as its own SAM stack with its
own Lambda, API Gateway, and API key.

## Why a separate backend instead of calling the existing API from the browser

`agent-inspector-external-api` requires both an API key and AWS SigV4 (IAM)
authentication, and has no endpoint that returns a joined view of a trace's
full flow. Signing SigV4 requests from a browser would require a Cognito
Identity Pool just to hand out temporary AWS credentials to anonymous
visitors, and the UI would still need to make 3-4 calls and reassemble the
timeline client side. Reading DynamoDB directly from a small Lambda, guarded
by a plain API key like the existing API already uses, avoids both problems.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness check |
| GET | `/orgs/{org_id}/traces` | List audit traces (filter by `trace_status`, time range) |
| GET | `/orgs/{org_id}/traces/{trace_id}` | Get one trace summary |
| GET | `/transactions/{transaction_id}/traces` | Traces for a transaction |
| GET | `/traces/{trace_id}/flow?org_id=...` | **Full flow**: trace + ordered spans + decisions + violations + chain-integrity flags |
| GET | `/agents/{agent_id}/invocations` | Spans by agent (time range) |
| GET | `/sessions/{session_id}/invocations` | Spans by session |
| GET | `/transactions/{transaction_id}/invocations` | Spans by transaction |
| GET | `/orgs/{org_id}/teams/{team_id}/invocations` | Spans by org+team (time range) |
| GET | `/orgs/{org_id}/violations` | Violations by org (filter by type, resolved, time range) |
| GET | `/orgs/{org_id}/teams/{team_id}/violations` | Violations by org+team |
| GET | `/events/raw?s3_key=...` | Deep drilldown: raw canonical event JSON from S3 (only if `RawEventBucketName` is configured) |

All list endpoints return `{ items, next_token, item_count }`; pass
`next_token` back as a query param to get the next page.

## ⚠️ Assumption flagged in code: composite GSI attribute names

`docs/dynamodb-ingestion-design.md` describes several GSI partition/sort
keys conceptually as composites, e.g. `org_id#team_id` or
`trace_status#event_time_utc`, but the actual ingestion Lambdas (not in this
repo) decide what those computed attributes are literally named in each
item. The routers in `src/dashboard_api/routers/` assume names like
`org_id_team_id` and `org_id_violation_type` - each spot is commented
`# assumption`. **Confirm these against the real TraceLinker/TraceAssembler
Lambda code (or a sample item from the table) before relying on those
specific query paths**, and adjust the attribute name in the relevant router
if it differs. Every other endpoint (including the main `/traces/{trace_id}/flow`
endpoint) only relies on plain single-attribute keys and isn't affected.

## Local development

```bash
cd backend
python -m venv .venv && . .venv/Scripts/activate   # or source .venv/bin/activate
pip install -r src/requirements.txt

export AUDIT_TRACE_TABLE_NAME=agent-inspector-data-store-audit-trace
export AGENT_INVOCATION_TABLE_NAME=agent-inspector-data-store-agent-invocation
export DECISION_EVENT_TABLE_NAME=agent-inspector-data-store-decision-event
export GOVERNANCE_VIOLATION_TABLE_NAME=agent-inspector-data-store-governance-violation
# optional:
export RAW_EVENT_BUCKET_NAME=my-raw-event-archive-bucket
export CORS_ALLOWED_ORIGIN=http://localhost:5173

cd src
uvicorn dashboard_api.main:app --reload --port 8000
```

Requires AWS credentials (in the environment or `~/.aws/credentials`) with
read access to the four tables.

## Deploy (AWS SAM)

```powershell
cd backend
sam build
sam deploy `
  --stack-name agent-inspector-dashboard-api `
  --parameter-overrides `
    EnvironmentName=dev `
    AllowedOrigin=https://<your-dashboard-bucket-or-cloudfront-domain> `
    RawEventBucketName=<optional-raw-archive-bucket> `
  --capabilities CAPABILITY_IAM `
  --guided   # first deploy only; then omit and reuse samconfig.toml
```

Table name parameters default to the same names used in
`agent-inspector-external-api/template.yaml`; override them with
`--parameter-overrides` if your tables are named differently per
environment.

After deploy, note the `ApiEndpoint` output and fetch the API key value:

```powershell
aws apigateway get-api-key --api-key <ApiKeyResourceId output> --include-value --query value --output text
```

Both values feed the frontend's runtime `config.json` - see
`../frontend/README.md`.
