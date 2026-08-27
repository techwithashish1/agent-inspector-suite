# Agent Inspector Suite — Detailed Architecture & Component Reference

## 1. Overview & Purpose

**Agent Inspector** is a governance and audit platform for AI agents. It answers a simple question that gets hard at scale: *for any decision an AI agent made, what did it see, what did it choose, why, and can I prove the record wasn't tampered with afterward?*

It does this by:

1. Giving engineering teams a **lightweight Python SDK** to drop into any agent (LangChain, Bedrock, LlamaIndex, or a bare LLM loop) that captures each decision point as a structured, hash-chained event and ships it to S3 — with **zero infrastructure** required in the agent's own AWS account beyond an S3 bucket and an IAM replication/write role.
2. Running a **serverless ingestion pipeline** in a central AWS account that validates those events, links them into traces, and projects them into a purpose-built DynamoDB data model.
3. Exposing that data through **two independent read surfaces** — a governed REST API for automation/partner consumers, and a purpose-built dashboard API + React SPA for human investigators (audit, compliance, platform ops).

The platform is deliberately built as **six independent git repositories**, each with its own deployable unit (mostly AWS SAM), so that teams can version, deploy, and reason about each piece separately.

---

## 2. Repository Map

| Repository | Role | Primary tech | Deployable unit | Depends on |
|---|---|---|---|---|
| `agent-inspector-sdk` | Instrumentation library agents import | Python 3.11+, boto3 | PyPI package (`pip install agent-inspector-sdk`) — no infra of its own | An S3 bucket + write credentials (customer-provided) |
| `agent-inspector-sample-agent` | Reference / demo integration, **not part of the platform proper** | Python, LangGraph, Bedrock, AgentCore | Container image + AgentCore/CDK deployment | `agent-inspector-sdk` |
| `agent-inspector-ingestion-pipeline` | S3 → DynamoDB ETL | Python 3.13 Lambdas, Step Functions, EventBridge, SQS | SAM stack (`infra/template-ingestion.yaml`) | `agent-inspector-data-store` (imports table names) |
| `agent-inspector-data-store` | System of record | DynamoDB (on-demand) | SAM stack (`iac/template-dynamodb.yaml`) | none — foundational stack, deploy first |
| `agent-inspector-external-api` | Governed REST API for automation/partner consumers | Python 3.13 Lambda + API Gateway (REST) | SAM stack (`template.yaml`) | `agent-inspector-data-store` (table names as params) |
| `agent-inspector-dashboard` | Human-facing UI + its own read API | FastAPI (Lambda, via Mangum) + React 18/TS/Vite SPA | Two independent SAM/deploy units: `backend/template.yaml` + `frontend/` (S3 static hosting) | `agent-inspector-data-store` directly — **does not** call `agent-inspector-external-api` |

Deployment order that respects the dependency graph:

```
1. agent-inspector-data-store        (DynamoDB tables, exports table names)
2. agent-inspector-ingestion-pipeline (imports data-store table name exports)
3. agent-inspector-external-api       (table names passed as plain parameters)
4. agent-inspector-dashboard/backend  (table names as parameters, deploy for its endpoint+key)
5. agent-inspector-dashboard/frontend (needs backend's endpoint+key in config.json)
```

`agent-inspector-sdk` and `agent-inspector-sample-agent` are independent of this chain — the SDK only needs an S3 bucket to exist.

---

## 3. End-to-End Data Flow

```
 AI Engineering Team's own AWS account                         Central "Agent Inspector" AWS account
┌──────────────────────────────────┐
│ Agent process (any runtime)      │
│  + agent-inspector-sdk            │   S3 PutObject (TLS 1.2+)   ┌───────────────────────────────────────────┐
│                                    │ ───────────────────────────▶│ S3 raw-event bucket (events/ prefix)       │
│  sdk.configure(...)                │                              └───────────────────┬─────────────────────┘
│  sdk.decision(...) × N             │                                                  │ S3 "Object Created"
│  sdk.flush() / auto-flush every 5s │                                                  ▼
└──────────────────────────────────┘                              EventBridge rule ─▶ SQS queue (+DLQ) ─▶ EventBridge
                                                                    Pipe ─▶ Step Functions STANDARD workflow
                                                                              │
                                                                              ▼
                                                    7 Lambdas: ReadAndValidate → (per record, Map state)
                                                    RouteRecord → WriteAgentInvocation → UpsertAuditTrace
                                                    → [WriteDecisionEvent] → [WriteGovernanceViolation]
                                                    → FinalizeFile (moves object to processed/ or failed/)
                                                                              │
                                                                              ▼
                                              DynamoDB: AgentInvocationTable, AuditTraceTable,
                                              DecisionEventTable, GovernanceViolationTable, PendingParentTable
                                                                 │                         │
                                                     ┌───────────┘                         └───────────┐
                                                     ▼                                                  ▼
                                    agent-inspector-external-api                         agent-inspector-dashboard
                                    (API Gateway, IAM + API key,                         (API Gateway, API key only,
                                    4 read Lambdas, CRUD-scoped IAM)                      1 FastAPI Lambda, read-only IAM)
                                                     │                                                  │
                                                     ▼                                                  ▼
                                    External / partner automation systems           React SPA → Audit & Compliance,
                                    (cross-account IAM role consumers)               Platform Ops (human investigators)
```

**Step-by-step:**

1. **Instrument.** An engineering team adds `agent-inspector-sdk` to their agent and calls `sdk.configure(...)` once, then `sdk.decision(...)` at each meaningful decision point (tool call, routing choice, retrieval selection, final answer, etc.).
2. **Capture & hash.** Each call builds a canonical `DecisionEvent`, computes a SHA-256 hash over it (chained to the previous event's hash within the process), and enqueues it in an in-memory queue.
3. **Buffer & ship.** A background thread flushes the queue to S3 every `flush_interval_s` seconds (default 5s), or immediately on `sdk.flush()` / process exit. Writes go to a per-org/env/day/agent partitioned S3 key.
4. **Detect.** The central account's S3 bucket emits an `Object Created` event; an EventBridge rule filtered to the `events/` prefix routes it to an SQS queue.
5. **Fan out via Pipe.** An EventBridge Pipe (batch size 1, fire-and-forget) starts one Step Functions execution per SQS message.
6. **Validate, link, project.** The state machine reads the S3 object, validates it, and — per record — writes an operational span, upserts the trace summary, and conditionally writes decision/violation records.
7. **Finalize.** The Lambda moves the source object to a `processed/` or `failed/` prefix in the same bucket (audit trail of what was ingested).
8. **Serve.** Two independent, purpose-built read paths sit on top of the same DynamoDB tables — one governed REST API for machine/partner consumers, one dashboard-specific API + SPA for human investigators.

---

## 4. Component Details

### 4.1 `agent-inspector-sdk`

**What it is:** the only component that runs inside a customer's own agent process. Ships as a PyPI package (current version `0.1.0`). Its only production dependency is `boto3`.

**Public API** (`src/agent_inspector_sdk/__init__.py`):

| Function | Signature | Behavior |
|---|---|---|
| `configure(...)` | `s3_bucket, org_id, team_id, agent_id, env, session_id=None, compliance_mode="best_effort", flush_interval_s=5, s3_key_prefix="events", dry_run=False` | Validates and stores an `AgentConfig`, resets the per-process decision sequence and hash chain, initializes the boto3 S3 client, and starts the background flush engine (skipped in `dry_run`). |
| `decision(action, *, options_considered=None, selected_option=None, selection_reason=None, confidence=None, metadata=None, parent_span_id=None)` | returns `span_id: str` | Builds a `DecisionEvent`, computes its canonical hash chained to the previous event, and enqueues it for flush (or just logs it in `dry_run`). Raises `RuntimeError` if called before `configure()`. |
| `flush()` | — | Forces an immediate drain of the queue (and any temp-buffered events) to S3. |

**Config validation** (`_config.py`, `AgentConfig`, frozen dataclass):
- `env` must be one of `dev`, `staging`, `prod`.
- `compliance_mode` must be one of `best_effort`, `strict`.
- `flush_interval_s` must be an int in `[1, 60]`.
- `s3_bucket`, `org_id`, `team_id`, `agent_id`, `env`, `session_id` must all be non-empty strings — violations raise `ConfigError`.

**Event schema** (`_schema.py`, `DecisionEvent` — see §5 for the full field table). Highlights:
- `event_id` (uuid4), `audit_trace_id` (uuid4 unless passed via `metadata["audit_trace_id"]`), `span_id` (uuid4), `parent_span_id` (optional, for building span trees).
- Ten sub-sections: `identity`, `temporal`, `model`, `context`, `input`, `reasoning`, `tool_calls`, `decision_points`, `output`, `governance` — every section carries a free-form `additional_fields: dict` that **must** be namespaced (`"prefix.key"`) and **cannot** use the reserved prefixes `system`, `governance`, `agent_inspector` (enforced by `validate_additional_fields`, raises `SchemaValidationError` otherwise).
- **Hash chaining:** `governance.event_hash_sha256` = SHA-256 of the canonical JSON (sorted keys, compact separators) of every field *except* `governance` itself. `governance.prev_event_hash_sha256` links to the previous event's hash within the same SDK process (an in-process hash chain, not yet a cross-process/global chain).
- **Large-payload handling:** `prompt` and `conversation_history` are inlined if ≤ 4096 bytes; above that threshold the SDK stores `None` for the field and instead emits a `{label}://{uuid4}` pointer plus a SHA-256 hash of the original content (`_inline_or_pointer`). Note: **the SDK does not itself persist the large payload to the pointer location** — this mechanism reserves the schema shape for a future large-object store; today, content above the threshold is simply not carried in the event.
- `signing_key_id` / `kms_signature` fields exist in the `governance` section's shape but are not populated by this SDK version (reserved for a future KMS-signing feature).

**Flush engine** (`_flush.py`):
- In-memory `queue.Queue(maxsize=1000)`; a daemon thread (`ai-inspector-flush`) sleeps `flush_interval_s` seconds, then flushes.
- If the queue is full, `enqueue()` **drops the oldest item** to make room for the newest (bounded, non-blocking; a warning is logged with `events_dropped=1`).
- `atexit.register(flush)` is registered once per process so buffered events are flushed on normal interpreter exit.
- In `strict` compliance mode, an `InspectorWriteError` from S3 stops the flush loop entirely (`_engine_running = False`) rather than silently dropping data.

**S3 persistence** (`_s3.py`):
- Key pattern: `{s3_key_prefix}/{org_id}/{env}/{yyyy}/{mm}/{dd}/{agent_id}/{event_id}.json`.
- Retries on `RequestTimeout`, `ServiceUnavailable`, `ThrottlingException`, `SlowDown`, `InternalError` with backoff `(0.1s, 0.2s, 0.4s)`.
- `best_effort` mode: failed writes fall back to a local temp-file buffer (capped, `_TMP_BUFFER_LIMIT = 100`) and are retried on the next flush cycle.
- `strict` mode: an unrecoverable write raises `InspectorWriteError`, which the flush loop treats as fatal (see above).
- `dry_run` mode: `validate_connectivity()` performs a `head_bucket` check only; no events are ever queued or written.

### 4.2 `agent-inspector-sample-agent`

**Not part of the platform's deployed footprint** — a standalone reference project showing how a real downstream team would wire the SDK into an agent, kept in its own repo "so the integration stays realistic and reusable."

- A LangGraph workflow (`langgraph_bedrock_agent.py`) with two explicit decision nodes (`classify_request`, `draft_response`), each wrapped with `agent_inspector_sdk.decision(...)`.
- Two run modes: local mock execution (fast dev loop, no AWS) and Bedrock-backed (`ChatBedrockConverse`) for AWS-connected runs.
- An AgentCore-ready runtime wrapper (`agentcore_runtime.py`) plus container packaging (`Dockerfile`) and CDK deployment assets (`agentcore/cdk/`) for deploying the sample agent itself to Bedrock AgentCore — this is packaging for the *demo agent*, not for the Agent Inspector platform.

### 4.3 `agent-inspector-ingestion-pipeline`

**SAM stack:** `infra/template-ingestion.yaml`. Lambda `Globals`: Python 3.13, 60s timeout, 256MB memory, X-Ray tracing active.

**Trigger chain:**

| Resource | Config |
|---|---|
| `S3ObjectCreatedRule` (EventBridge) | Pattern `source: aws.s3`, `detail-type: Object Created`, filtered to the source bucket + `events/` prefix (parameterized as `InboundPrefix`). |
| `IngestionQueue` (SQS) | `VisibilityTimeout=300s`; redrive to `IngestionDlq` after `maxReceiveCount=5`. |
| `IngestionDlq` (SQS) | `MessageRetentionPeriod=1209600s` (14 days) — never auto-purged; serves as forensic record of failed ingests. |
| `IngestionPipe` (EventBridge Pipes) | Source = `IngestionQueue` (`BatchSize=1`); Target = the state machine, `InvocationType=FIRE_AND_FORGET`; input template wraps the SQS body as `{"event": <$.body>}`. |

**State machine** (`statemachine/ingestion.asl.json`, `STANDARD` workflow, `IngestionStateMachine`):

```
WrapInput (Pass)
  → ReadAndValidate (Task)                          [S3ReadPolicy on source bucket]
      produces { records: [...], meta: {...} }
  → ForEachRecord (Map, MaxConcurrency=10)  — per record:
        RouteRecord (Task)
          → WriteAgentInvocation (Task)              [DynamoDBCrudPolicy → AgentInvocationTable]
              → UpsertAuditTrace (Task)               [DynamoDBCrudPolicy → AuditTraceTable]
                  → HasDecision (Choice on route.should_write_decision)
                       true  → WriteDecisionEvent (Task)   [DynamoDBCrudPolicy → DecisionEventTable]
                       ↓ (either branch)
                     HasViolation (Choice on route.should_write_violation)
                       true  → WriteGovernanceViolation (Task) [DynamoDBCrudPolicy → GovernanceViolationTable]
                       ↓ (either branch)
                     RecordDone (Succeed)
  → FinalizeFile (Task)                              [S3CrudPolicy on source bucket]
      moves the object to the processed/ or failed/ prefix; End.
```

- **`RouteRecordFunction`** is a lightweight router: it inspects one record and returns `should_write_decision = bool(record.get("decision_points"))` and `should_write_violation = bool(record.get("violations"))` — it does **not** currently perform the parent-span linking / out-of-order buffering that the design docs describe (see below).
- Every write Lambda has a scoped `DynamoDBCrudPolicy` on exactly one table — least-privilege per function, but note this is CRUD (read+write+delete), not write-only.

**Design intent vs. current code — one gap worth flagging:** the repo's own design docs (`docs/s3-to-dynamodb-sam-implementation.md`, and the shared `dynamodb-ingestion-design.md`) describe a "TraceLinker" step that writes to `PendingParentTable` when a child span's parent hasn't arrived yet, and resolves it when the parent shows up later. **`PendingParentTable` exists in `agent-inspector-data-store`, but no Lambda in the current ingestion pipeline has an IAM policy granting it access** — the out-of-order-arrival handling is provisioned in the data layer but not yet wired into the pipeline code. See [§9](#9-known-gaps--limitations--roadmap).

### 4.4 `agent-inspector-data-store`

**SAM stack:** `iac/template-dynamodb.yaml`. All tables `PAY_PER_REQUEST` (on-demand billing); four of five have Point-in-Time Recovery enabled. No compute — this stack owns storage only, and exports each table name via CloudFormation `Export` for the ingestion pipeline to import.

| Table | Purpose | PK / SK | GSIs | PITR |
|---|---|---|---|---|
| **AgentInvocationTable** | One item per span/event — primary operational store | `pk = org_id#audit_trace_id`, `sk = span_id` | `TraceIndex` (audit_trace_id / event_time_utc) · `TransactionIndex` (transaction_id / event_time_utc) · `AgentTimeIndex` (agent_id / event_time_utc) · `SessionIndex` (session_id / event_time_utc) · `OrgTeamIndex` (org_id#team_id / event_time_utc) | ✅ |
| **AuditTraceTable** | One trace-level summary per trigger/run — entry point for "single-click full flow" | `pk = org_id`, `sk = audit_trace_id` | `TransactionTraceIndex` (transaction_id / audit_trace_id) · `StatusIndex` (org_id / trace_status#event_time_utc) | ✅ |
| **DecisionEventTable** | Explicit decision points, for decision analytics | `pk = agent_id`, `sk = span_id#decision_seq` | `TraceDecisionIndex` (audit_trace_id / event_time_utc) · `OrgEnvDecisionIndex` (org_id#env / decision_type#event_time_utc) | ✅ |
| **GovernanceViolationTable** | Policy and integrity violations (timeouts, broken chains, schema breaks) | `pk`, `sk` (`org_violation_type`, `violation_time_utc` attributes drive GSIs) | `ViolationTypeIndex` (org_violation_type / violation_time_utc) · `TeamViolationIndex` (org_team_id / violation_time_utc) | ✅ |
| **PendingParentTable** | Out-of-order span arrival buffer (parent not yet seen) | `pk`, `sk` | none | ❌ (has a `ttl` TTL attribute instead; auto-expires) — **provisioned but not yet referenced by any pipeline Lambda** |

**Representative attributes on `AgentInvocationTable`** (from the shared design doc): `event_id`, `audit_trace_id`, `span_id`, `parent_span_id`, `org_id`, `team_id`, `agent_id`, `session_id`, `event_time_utc`, `event_time_epoch_ms`, `decision_seq`, `model_name`, `model_provider`, `selected_option`, `confidence`, `output.result`, `event_hash_sha256`, `prev_event_hash_sha256`, `s3_key` (pointer back to the canonical raw event in S3).

**`AuditTraceTable.trace_status`** enum: `complete | incomplete | broken_chain | orphaned` — set by the trace-assembly logic based on span completeness and timeouts.

### 4.5 `agent-inspector-external-api`

**SAM stack:** `template.yaml`. Purpose: a **governed REST API for automation and partner systems** that need programmatic, cross-account access to the audit data.

- `AgentInspectorApi` (`AWS::Serverless::Api`, REST, `OpenApiVersion: 3.0.1`, spec at `openapi.yaml`): `DefaultAuthorizer: AWS_IAM` **plus** `ApiKeyRequired: true` — callers need both a valid SigV4-signed request *and* an API key. Backed by a `UsagePlan` + `ApiKey` pair.
- Cross-account access model: an `AllowedCallerRoleArn` parameter names the IAM role external/partner consumers assume to sign requests.
- Four Lambda functions (Python 3.13), each with a `DynamoDBCrudPolicy` scoped to exactly one table:

| Function | Table | Routes |
|---|---|---|
| `AuditTraceFunction` | AuditTraceTable | `GET /audit-traces`, `GET /audit-traces/{trace_id}`, `GET /audit-traces/by-transaction/{transaction_id}` |
| `InvocationFunction` | AgentInvocationTable | `GET /invocations/by-trace/{trace_id}`, `.../by-agent/{agent_id}`, `.../by-session/{session_id}`, `.../by-transaction/{transaction_id}`, `.../by-team/{org_id}/{team_id}` |
| `DecisionFunction` | DecisionEventTable | `GET /decisions/by-trace/{trace_id}`, `GET /decisions/by-org-env/{org_id}/{env}` |
| `ViolationFunction` | GovernanceViolationTable | `GET /violations`, `.../by-type/{org_id}/{violation_type}`, `.../by-team/{org_id}/{team_id}` |

All routes are `GET`-only in practice, even though the IAM policy grants full CRUD — worth a future tightening pass to `DynamoDBReadPolicy` (the dashboard backend, built later, already does this correctly — see below).

### 4.6 `agent-inspector-dashboard`

Two genuinely **independent** deployable units that intentionally do not import from, call, or depend on `agent-inspector-external-api` — the two share nothing but a convention (the DynamoDB schema documented in `dynamodb-ingestion-design.md`).

**Why a separate backend instead of pointing the browser at `agent-inspector-external-api`:** that API requires AWS SigV4 (IAM) auth on top of its API key, which a plain browser SPA can't produce without standing up a Cognito Identity Pool — and it has no single endpoint that returns a joined "trace + spans + decisions + violations" view, so the UI would need several calls stitched together client-side.

**`backend/` — `AWS::Serverless::Api` stack (`backend/template.yaml`):**
- `AgentInspectorDashboardApi`: `ApiKeyRequired: true` **only** (no IAM auth — simpler for a browser SPA), CORS configured for `GET, OPTIONS` from a parameterized `AllowedOrigin`.
- `DashboardApiFunction`: a single Lambda running the whole FastAPI app via **Mangum**, handling `ANY /` and `ANY /{proxy+}` — i.e., the entire REST surface is one Lambda, not one-per-resource like `external-api`.
- IAM: `DynamoDBReadPolicy` (read-only, not CRUD) on all four tables — a stricter policy than `external-api` uses for the same tables.
- **Optional deep-drilldown:** if `RawEventBucketName` is supplied at deploy time (`HasRawEventBucket` condition), the function also gets `S3ReadPolicy` on that bucket, enabling a `/events/raw`-style endpoint that fetches the full canonical event JSON directly from S3 for payloads too large or detailed for the DynamoDB projection.
- Config is entirely environment-variable driven (`dashboard_api/config.py`): `AUDIT_TRACE_TABLE_NAME`, `AGENT_INVOCATION_TABLE_NAME`, `DECISION_EVENT_TABLE_NAME`, `GOVERNANCE_VIOLATION_TABLE_NAME`, `RAW_EVENT_BUCKET_NAME` (optional), `CORS_ALLOWED_ORIGIN`.

**`frontend/` — React 18 + TypeScript, built with Vite:**
- Deployed as a static site to an **existing** S3 bucket (neither template creates one) via `aws s3 sync`.
- Reads its API base URL and API key from a runtime `config.json` fetched at page load — the same build artifact can be deployed to dev/staging/prod without rebuilding, just by swapping `config.json`.
- Deploy order is backend-then-frontend: the frontend's `config.json` needs the backend's `ApiEndpoint` output and the API key value (`aws apigateway get-api-key ... --include-value`).
- A convenience script (`deploy/deploy-all.ps1`) runs both deploys in sequence.

**What "full flow" means in the UI:** one agent trigger can produce multiple raw event files in S3, each landing as its own span item in `AgentInvocationTable`, all sharing one `audit_trace_id`. Clicking a trace in the dashboard is designed to pull every span sharing that `audit_trace_id` (via `AgentInvocationTable`'s `TraceIndex` GSI) plus the trace summary (`AuditTraceTable`) plus any linked decisions/violations, and render them as one ordered timeline.

---

## 5. `DecisionEvent` Schema Reference

Every event the SDK emits is a `DecisionEvent` (`agent_inspector_sdk/_schema.py`). Field groups:

| Section | Key fields |
|---|---|
| **Envelope** | `event_id`, `audit_trace_id`, `span_id`, `parent_span_id`, `schema_version` (currently `"1.0"`), `event_time_utc` (ISO-8601, ms precision), `event_time_epoch_ms` |
| **identity** | `org_id`, `team_id`, `agent_id`, `session_id`, `caller_type` (default `"agent"`) |
| **temporal** | `decision_seq` (monotonic per-process counter, thread-safe) |
| **model** | `model_name`, `model_provider` |
| **context** | `metadata` (the raw metadata dict passed to `decision()`) |
| **input** | `prompt` / `prompt_ref` / `prompt_hash_sha256`, `conversation_history` / `..._ref` / `..._hash_sha256` (inline-or-pointer split at 4096 bytes) |
| **reasoning** | `summary` (mirrors `selection_reason`) |
| **tool_calls** | `calls: list[dict]` |
| **decision_points** | `decision_seq`, `options_considered`, `selected_option`, `selection_reason`, `confidence` |
| **output** | `result` (mirrors the `action` argument) |
| **governance** | `event_hash_sha256`, `prev_event_hash_sha256`, `kms_signature` (reserved, unset), `signing_key_id` (reserved, unset), `retention_policy` (default `"365d"`), `compliance_labels`, `replayability` (default `"allowed"`), `pii_detected` (default `False`) |

Every section also carries an `additional_fields: dict[str, Any]` for extension — keys must be `"prefix.key"`-namespaced and cannot start with `system`, `governance`, or `agent_inspector` (validated at event-creation time, not at read time).

---

## 6. Security, Governance & Compliance

- **Tamper evidence, not tamper prevention:** each event's `event_hash_sha256` is a canonical SHA-256 over the full event (minus `governance`), and `prev_event_hash_sha256` chains it to the previous event *within the same SDK process*. This lets a verifier detect if an event was altered after the fact or if a link in the chain is missing — but the chain is per-process (per agent runtime instance), not a single global ledger, and there's no KMS signing yet (`kms_signature`/`signing_key_id` are reserved, unpopulated fields).
- **Compliance modes** are a per-deployment choice at `configure()` time: `best_effort` (buffer-and-retry on S3 failure, never blocks the agent) vs. `strict` (an unrecoverable write raises `InspectorWriteError` and halts the flush engine — appropriate where "silently dropped audit event" is unacceptable).
- **Transport security:** all SDK→S3 writes are boto3 default HTTPS (TLS 1.2+).
- **Auth model differs by consumer, by design:**
  - `external-api`: AWS_IAM (SigV4) **and** API key — built for cross-account, machine-to-machine automation.
  - `dashboard` backend: API key **only** — built for a browser SPA that can't do SigV4 without extra infrastructure (Cognito).
- **Least privilege varies today:** the ingestion pipeline and `external-api` Lambdas use `DynamoDBCrudPolicy` (broader than needed for read-only endpoints); the dashboard backend correctly uses `DynamoDBReadPolicy`. Worth reconciling — see §9.
- **PITR:** enabled on all data tables except `PendingParentTable` (which self-expires via TTL instead — it's a transient buffer, not a system of record).
- **Forensic retention:** the ingestion `IngestionDlq` retains failed messages for 14 days and is never auto-purged; `FinalizeFileFunction` preserves every processed and failed raw event under `processed/`/`failed/` prefixes in the same S3 bucket rather than deleting anything.

---

## 7. Known Gaps / Limitations / Roadmap

These are read directly off the current code and templates, not aspirational — useful as a backlog seed:

1. **Out-of-order span linking is provisioned but not wired.** `PendingParentTable` exists in `agent-inspector-data-store`, but no Lambda in `agent-inspector-ingestion-pipeline` currently has IAM access to it or logic to use it. `RouteRecordFunction` is presently a two-flag router (`should_write_decision`, `should_write_violation`) rather than the parent-linking "TraceLinker" the design docs describe.
2. **IAM policies are broader than needed** on the ingestion pipeline and `external-api` (`DynamoDBCrudPolicy` where the actual operations are effectively write-only or read-only respectively). The dashboard backend already does this correctly (`DynamoDBReadPolicy`).
3. **No global/cross-process hash chain or KMS signing yet.** `governance.prev_event_hash_sha256` only chains events emitted by the same SDK process; `kms_signature`/`signing_key_id` are reserved but unimplemented.
4. **Large-payload pointers aren't backed by real storage yet.** The SDK's inline-or-pointer mechanism for prompts/conversation history >4KB emits a placeholder pointer + hash but does not persist the actual oversized content anywhere retrievable.
5. **Dashboard and external-api are schema-coupled but code-independent by design** — a change to the DynamoDB item shape (`dynamodb-ingestion-design.md`) has to be manually kept in sync across `agent-inspector-ingestion-pipeline`, `agent-inspector-external-api`, and `agent-inspector-dashboard/backend`; nothing enforces this today beyond the shared doc.
6. **The architecture diagram predates the discovery that the dashboard has its own SAM stack** and drew it as "no SAM template yet." It should be updated to show `dashboard/backend/template.yaml` as a real, independent API Gateway + Lambda stack alongside `external-api`, both reading from `agent-inspector-data-store`.

---

## 8. Glossary

| Term | Meaning |
|---|---|
| **Decision event** | One structured, hashed record of an agent making a choice — the SDK's unit of capture. |
| **Span** | One decision event as stored operationally in `AgentInvocationTable`; a trace is a tree of spans. |
| **Audit trace** | The full set of spans produced by one agent trigger, identified by a shared `audit_trace_id`. |
| **Trace status** | `complete | incomplete | broken_chain | orphaned` — health classification of a trace, computed during ingestion. |
| **Best-effort vs. strict** | SDK-level policy for what happens when an S3 write fails: buffer-and-retry vs. raise and halt. |
| **Governance violation** | A recorded policy or integrity breach (e.g., timeout, broken hash chain, schema violation) surfaced for review. |
