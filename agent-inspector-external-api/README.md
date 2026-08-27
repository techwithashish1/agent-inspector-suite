# Agent Inspector External API

A read-only, serverless HTTP API for querying **Agent Inspector** data — audit
traces, agent invocation spans, decision events, and governance violations —
out of the platform's DynamoDB store. It is built with AWS SAM and deploys as
a private API Gateway backed by four Lambda functions.

This service is the query layer only. It never writes data; ingestion of raw
agent events into DynamoDB is handled by a separate pipeline (see
[docs/dynamodb-ingestion-design.md](docs/dynamodb-ingestion-design.md)).

## What this is for

Agent Inspector captures every step ("span") an AI agent takes while handling
a request — model calls, decisions, tool calls — and links them into a trace
so a whole run can be reconstructed. This API lets a consumer (dashboard,
internal tool, another service) query that data by the dimensions that
matter operationally: trace, agent, session, transaction, team, or org.

Four resources are exposed:

| Resource | Purpose |
|---|---|
| **Audit Traces** | One summary item per trigger/run (status, span count, root span, time range). The entry point for "show me the full flow for this run." |
| **Agent Invocations** | Span-level events that make up a trace (model used, selected option, confidence, hashes, pointer to the raw S3 event). |
| **Decision Events** | Explicit decision points extracted from invocations, for decision analytics. |
| **Governance Violations** | Policy and integrity violations (e.g. broken hash chains, timeouts) detected during ingestion. |

Large payloads (full prompts, conversation history, raw tool output) are not
stored in DynamoDB. Each item carries an `s3_key` pointer back to the
canonical raw event in S3, which remains the forensic source of truth; the
API only returns the query-efficient projection.

## Architecture

```
Client (SigV4 or API key)
        │
        ▼
API Gateway (private, IAM + API key auth)
        │
        ├── GET /audit-traces...            → AuditTraceFunction     → AuditTraceTable
        ├── GET /invocations/...            → InvocationFunction     → AgentInvocationTable
        ├── GET /decisions/...              → DecisionFunction       → DecisionEventTable
        └── GET /violations...              → ViolationFunction      → GovernanceViolationTable
```

- **Infra as code**: [template.yaml](template.yaml) (AWS SAM / CloudFormation).
- **API contract**: [openapi.yaml](openapi.yaml), imported into API Gateway via
  `Fn::Transform: AWS::Include`, so the OpenAPI file is the single source of
  truth for routes, params, and response schemas.
- **Lambda handlers**: [src/audit_traces](src/audit_traces), [src/invocations](src/invocations),
  [src/decisions](src/decisions), [src/violations](src/violations) — one function
  per resource, each with least-privilege `DynamoDBCrudPolicy` scoped to its
  own table.
- **Shared helpers**: [src/common/dynamodb_helpers.py](src/common/dynamodb_helpers.py) —
  response formatting, pagination (base64-encoded `LastEvaluatedKey`),
  Decimal→JSON serialization, and query/path param parsing.
- **DynamoDB design**: [docs/dynamodb-ingestion-design.md](docs/dynamodb-ingestion-design.md)
  documents the full multi-table model (keys, GSIs, ingestion pipeline) this
  API reads from. [docs/schema.json](docs/schema.json) is the JSON Schema for
  a raw decision event as written by the SDK.

### Data model this API reads (summary)

| Table | Primary key | Notable GSIs |
|---|---|---|
| `AuditTraceTable` | pk=`org_id`, sk=`audit_trace_id` | `TransactionTraceIndex`, `StatusIndex` |
| `AgentInvocationTable` | pk=`org_id#audit_trace_id`, sk=`span_id` | `TraceIndex`, `TransactionIndex`, `AgentTimeIndex`, `SessionIndex`, `OrgTeamIndex` |
| `DecisionEventTable` | pk=`agent_id`, sk=`span_id#decision_seq` | `TraceDecisionIndex`, `OrgEnvDecisionIndex` |
| `GovernanceViolationTable` | pk=`org_id`, sk=`violation_time_utc#event_id` | `ViolationTypeIndex`, `TeamViolationIndex` |

See [docs/dynamodb-ingestion-design.md](docs/dynamodb-ingestion-design.md) for full attribute lists and the end-to-end ingestion flow.

## API endpoints

All endpoints are `GET` and return JSON. List endpoints return
`{ items: [...], next_token: string|null, item_count: number }`;
`next_token` is opaque — pass it back as the `next_token` query param to
fetch the next page.

| Method | Path | Description |
|---|---|---|
| GET | `/audit-traces?org_id=...` | List audit traces for an org (filter by `trace_status`, `start_time`, `end_time`) |
| GET | `/audit-traces/{trace_id}?org_id=...` | Get one audit trace |
| GET | `/audit-traces/by-transaction/{transaction_id}` | List audit traces for a transaction |
| GET | `/invocations/by-trace/{trace_id}?org_id=...` | All spans for a trace |
| GET | `/invocations/by-agent/{agent_id}` | All spans for an agent (filter by `start_time`/`end_time`) |
| GET | `/invocations/by-session/{session_id}` | All spans for a session |
| GET | `/invocations/by-transaction/{transaction_id}` | All spans for a transaction |
| GET | `/invocations/by-team/{org_id}/{team_id}` | All spans for a team |
| GET | `/decisions/by-trace/{trace_id}` | Decision events for a trace |
| GET | `/decisions/by-org-env/{org_id}/{env}` | Decision events for an org/environment (filter by `decision_type`) |
| GET | `/violations?org_id=...` | List violations for an org (filter by `violation_type`, `is_resolved`) |
| GET | `/violations/by-type/{org_id}/{violation_type}` | Violations by type |
| GET | `/violations/by-team/{org_id}/{team_id}` | Violations by team |

Full request/response schemas, required params, and error shapes are defined
in [openapi.yaml](openapi.yaml).

Every error response has the shape:
```json
{ "error_code": "INVALID_REQUEST", "message": "org_id is required" }
```

## Authentication & access control

The API is deployed **private**: `ApiKeyRequired: true` plus
`DefaultAuthorizer: AWS_IAM`, so every request needs **both**:

1. An `x-api-key` header (an API key + usage plan is provisioned by the
   stack), and
2. A valid AWS SigV4 signature from the IAM role named in the
   `AllowedCallerRoleArn` parameter (`agent-inspector-api-consumer-role` by
   default).

There is no public/anonymous access path. Callers must assume the allowed
IAM role and sign requests (e.g. with `boto3`'s `SigV4Auth`/`requests-aws4auth`,
or the AWS CLI's `--api-key`/SigV4 support).

## Repository layout

```
.
├── template.yaml                  # SAM template: API Gateway, Lambdas, IAM, usage plan
├── openapi.yaml                   # OpenAPI 3.0 contract, imported into API Gateway
├── samconfig.toml                 # `sam deploy` defaults (git-ignored; see below)
├── src/
│   ├── common/dynamodb_helpers.py # shared response/pagination/param helpers
│   ├── audit_traces/app.py        # AuditTraceFunction handler
│   ├── invocations/app.py         # InvocationFunction handler
│   ├── decisions/app.py           # DecisionFunction handler
│   ├── violations/app.py          # ViolationFunction handler
│   └── requirements.txt           # Lambda runtime deps (boto3)
└── docs/
    ├── dynamodb-ingestion-design.md  # full table/GSI design + ingestion pipeline
    ├── schema.json                   # JSON Schema for a raw decision event
    └── template-dynamodb.yaml        # reference DynamoDB table definitions
```

## Prerequisites

- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) (v1.100+)
- Python 3.13
- An AWS account/credentials with permission to deploy CloudFormation stacks,
  API Gateway, Lambda, and IAM resources
- The four DynamoDB tables already provisioned (see
  [docs/dynamodb-ingestion-design.md](docs/dynamodb-ingestion-design.md) /
  [docs/template-dynamodb.yaml](docs/template-dynamodb.yaml)) — this stack
  reads existing tables by name, it does not create them
- An existing IAM role to allow as the caller (or update
  `AllowedCallerRoleArn` after creating one)

## Local setup

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r src/requirements.txt
```

### Run/test a handler locally

```bash
sam build
sam local invoke AuditTraceFunction --event events/list-audit-traces.json
# or start a local API on http://127.0.0.1:3000
sam local start-api
```

(There's no `events/` fixture directory checked in yet — create sample API
Gateway proxy-integration event JSON as needed, or invoke via
`sam local start-api` and `curl`.)

## Deploy

### 1. Build

```bash
sam build
```

This compiles the SAM template and stages each function (with the shared
`src/common` module and `boto3` dependency) under `.aws-sam/build/`.

### 2. Deploy

Guided, first-time deploy (writes a `samconfig.toml`):

```bash
sam deploy --guided
```

You'll be prompted for the stack name, region, and template parameters:

| Parameter | Default | Notes |
|---|---|---|
| `EnvironmentName` | `dev` | Used as the API Gateway stage name |
| `ApiName` | `agent-inspector-external-api` | |
| `LambdaRuntime` | `python3.13` | |
| `AuditTraceTableName` | `agent-inspector-data-store-audit-trace` | Must already exist |
| `AgentInvocationTableName` | `agent-inspector-data-store-agent-invocation` | Must already exist |
| `DecisionEventTableName` | `agent-inspector-data-store-decision-event` | Must already exist |
| `GovernanceViolationTableName` | `agent-inspector-data-store-governance-violation` | Must already exist |
| `AllowedCallerRoleArn` | *(placeholder)* | ARN of the IAM role permitted to call the API |

Subsequent deploys (after `samconfig.toml` exists):

```bash
sam deploy
```

Or non-interactively with explicit overrides, e.g. for a prod deploy:

```bash
sam deploy \
  --stack-name agent-inspector-ext-api-stack \
  --resolve-s3 \
  --capabilities CAPABILITY_IAM \
  --region us-east-1 \
  --parameter-overrides \
      EnvironmentName=prod \
      ApiName=agent-inspector-external-api \
      LambdaRuntime=python3.13 \
      AuditTraceTableName=agent-inspector-data-store-audit-trace \
      AgentInvocationTableName=agent-inspector-data-store-agent-invocation \
      DecisionEventTableName=agent-inspector-data-store-decision-event \
      GovernanceViolationTableName=agent-inspector-data-store-governance-violation \
      AllowedCallerRoleArn=arn:aws:iam::<account-id>:role/agent-inspector-api-consumer-role
```

> `samconfig.toml` is git-ignored in this repo (it can carry an
> account-specific role ARN), so each environment/operator maintains their
> own copy or passes overrides on the command line as above.

### 3. Get the endpoint

After deploy, the API endpoint and function names are printed as stack
outputs:

```bash
aws cloudformation describe-stacks \
  --stack-name agent-inspector-ext-api-stack \
  --query "Stacks[0].Outputs"
```

`ApiEndpoint` looks like:
`https://<api-id>.execute-api.<region>.amazonaws.com/<EnvironmentName>`

### 4. Retrieve the API key

```bash
aws apigateway get-api-keys --name-query agent-inspector-external-api-key --include-values \
  --query "items[0].value" --output text
```

### 5. Call it

Requests need SigV4 signing from the allowed role **and** the `x-api-key`
header. Example with `awscurl`:

```bash
awscurl --service execute-api --region us-east-1 \
  -H "x-api-key: <api-key>" \
  "https://<api-id>.execute-api.us-east-1.amazonaws.com/prod/audit-traces?org_id=my-org-id"
```

## Updating the API contract

Routes, parameters, and schemas live in [openapi.yaml](openapi.yaml) and are
pulled into the API Gateway resource via `Fn::Transform` in
[template.yaml](template.yaml). To add or change an endpoint:

1. Add/update the path in `openapi.yaml`, including its
   `x-amazon-apigateway-integration` block pointing at the right Lambda ARN.
2. Add the matching `Events` entry (path + method) under the corresponding
   function in `template.yaml` so the Lambda gets an `AWS::Serverless::Api`
   permission for that route.
3. Implement/extend the handler in the relevant `src/<resource>/app.py`,
   branching on `event["resource"]`.
4. `sam build && sam deploy`.

## Cleanup

```bash
sam delete --stack-name agent-inspector-ext-api-stack
```

This removes the API Gateway, Lambda functions, API key, and usage plan. It
does **not** touch the DynamoDB tables, which are owned by the ingestion
stack.
