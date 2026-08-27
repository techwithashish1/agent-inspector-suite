# Agent Inspector Dashboard

A UI for exploring Agent Inspector data: search by org / team / trace /
session / timestamp, and drill into a single trace to see the full
end-to-end flow — the ordered sequence of spans across every file that one
agent trigger produced, plus the decisions and violations tied to it.

**Independent project.** This folder is deliberately separate from
`../agent-inspector-external-api` and doesn't import, call, or modify
anything in it. The two share only a convention: the DynamoDB table design
documented in `../agent-inspector-external-api/docs/dynamodb-ingestion-design.md`.

## Architecture

```
S3 (static hosting, bucket created upfront)     API Gateway + Lambda (SAM)         DynamoDB
┌────────────────────────────┐   HTTPS + x-api-key   ┌───────────────────┐   boto3   ┌──────────────────────────┐
│  React SPA (Vite, TS)      │ ─────────────────────▶ │  FastAPI (Mangum) │ ────────▶ │ AuditTraceTable           │
│  frontend/                 │                        │  backend/         │           │ AgentInvocationTable      │
│  fetches /config.json for  │ ◀───────────────────── │                   │ ◀──────── │ DecisionEventTable        │
│  API endpoint + key        │        JSON            │                   │           │ GovernanceViolationTable  │
└────────────────────────────┘                        └───────────────────┘           └──────────────────────────┘
                                                                  │
                                                                  │ optional, only if
                                                                  │ RawEventBucketName set
                                                                  ▼
                                                          S3 raw event archive
                                                          (deep drilldown / raw JSON)
```

Why a new backend instead of pointing the browser at
`agent-inspector-external-api` directly: that API requires AWS SigV4 (IAM)
auth on top of its API key, which a plain browser SPA can't do without
standing up a Cognito Identity Pool, and it has no single endpoint that
returns a joined "trace + spans + decisions + violations" view — the UI
would need several calls stitched together client-side. See
`backend/README.md` for the full reasoning.

## Layout

- `backend/` — independent FastAPI app packaged as one Lambda (via Mangum),
  deployed with its own `template.yaml` (AWS SAM). Reads the four DynamoDB
  tables directly. See `backend/README.md`.
- `frontend/` — React + TypeScript (Vite) SPA. Reads its API endpoint/key
  from a runtime `config.json` so the same build deploys to any environment.
  See `frontend/README.md`.
- `deploy/` — a convenience script that runs both deploys in sequence.

## Deploying

Deploy order: backend first (to get the API endpoint + key), then frontend
(which needs those values in its `config.json`).

```powershell
# 1. Backend
cd backend
sam build
sam deploy --guided --parameter-overrides EnvironmentName=dev AllowedOrigin=https://<your-bucket-or-cloudfront-domain>

# note the ApiEndpoint output, then:
aws apigateway get-api-key --api-key <ApiKeyResourceId output> --include-value --query value --output text

# 2. Frontend
cd ../frontend
cp public/config.sample.json config.dev.json   # fill in apiBaseUrl + apiKey from step 1
./scripts/deploy.ps1 -BucketName <your-existing-bucket> -ConfigJsonPath ./config.dev.json
```

Or run `deploy/deploy-all.ps1` to do both steps together — see that script
for the parameters it takes.

No S3 buckets are created by either template; the frontend bucket is
expected to already exist and is only ever written to via `aws s3 sync`.

## What "full flow" means here

Per `../agent-inspector-external-api/docs/dynamodb-ingestion-design.md`: one
agent trigger can produce multiple raw event files in S3, each landing as
its own span item in `AgentInvocationTable`, all sharing one
`audit_trace_id`. Clicking a trace in this dashboard calls
`GET /traces/{trace_id}/flow`, which:

1. loads the trace summary (`AuditTraceTable`),
2. loads every span for that trace ordered by `event_time_utc`
   (`AgentInvocationTable` via `TraceIndex`),
3. loads the explicit decision points (`DecisionEventTable` via
   `TraceDecisionIndex`),
4. loads any violations tied to the trace (`GovernanceViolationTable`),
5. flags each span as root / has-parent / **parent-missing** so broken or
   out-of-order chains are visible directly in the sequence view, not just
   as a status pill.

The timeline UI renders that as one ordered, connected sequence — the "clear
picture of end-to-end flow" from the original ask.
