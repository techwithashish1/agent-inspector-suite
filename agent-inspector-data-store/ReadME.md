# DynamoDB Loading Design For agent-inspector-data-store

## Goal

Define the complete DynamoDB design and loading process using the existing platform tables.

Business requirement:

- one agent trigger can create multiple raw event files in S3
- clicking one event should show the full flow for that trigger
- if payload is large, load full JSON from S3 at runtime

This document uses the existing multi-table model from the architecture and does not introduce any additional table model.

![alt text](image.png)

## DynamoDB Tables

### 1) AgentInvocationTable

Purpose:

- primary operational store for span-level events
- one item per span/event

Primary key:

- pk (S): org_id#audit_trace_id
- sk (S): span_id

GSIs:

- GSI-1 TraceIndex
	- pk: audit_trace_id
	- sk: event_time_utc
- GSI-2 TransactionIndex
	- pk: transaction_id
	- sk: event_time_utc
- GSI-3 AgentTimeIndex
	- pk: agent_id
	- sk: event_time_utc
- GSI-4 SessionIndex
	- pk: session_id
	- sk: event_time_utc
- GSI-5 OrgTeamIndex
	- pk: org_id#team_id
	- sk: event_time_utc

Key attributes (representative):

- event_id, audit_trace_id, span_id, parent_span_id
- org_id, team_id, agent_id, session_id
- event_time_utc, event_time_epoch_ms
- decision_seq, model_name, model_provider
- selected_option, confidence, output.result
- event_hash_sha256, prev_event_hash_sha256
- s3_key (pointer to canonical raw event)

### 2) AuditTraceTable

Purpose:

- one trace-level summary item per trigger/run
- main entry point for "single-click full flow" behavior

Primary key:

- pk (S): org_id
- sk (S): audit_trace_id

GSIs:

- GSI-1 TransactionTraceIndex
	- pk: transaction_id
	- sk: audit_trace_id
- GSI-2 StatusIndex
	- pk: org_id
	- sk: trace_status#event_time_utc

Key attributes (representative):

- trace_status: complete | incomplete | broken_chain | orphaned
- span_count
- root_span_id
- start_time_utc
- last_event_utc
- agent_ids (optional set)
- session_ids (optional set)

### 3) DecisionEventTable

Purpose:

- stores explicit decision points for decision analytics

Primary key:

- pk (S): agent_id
- sk (S): span_id#decision_seq

GSIs:

- GSI-1 TraceDecisionIndex
	- pk: audit_trace_id
	- sk: event_time_utc
- GSI-2 OrgEnvDecisionIndex
	- pk: org_id#env
	- sk: decision_type#event_time_utc

Key attributes (representative):

- audit_trace_id, org_id, env
- action, decision_type
- inputs_hash, outputs_hash
- is_redacted
- confidence, selected_option

### 4) GovernanceViolationTable

Purpose:

- captures policy and integrity violations

Primary key:

- pk (S): org_id
- sk (S): violation_time_utc#event_id

GSIs:

- GSI-1 ViolationTypeIndex
	- pk: org_id#violation_type
	- sk: violation_time_utc
- GSI-2 TeamViolationIndex
	- pk: org_id#team_id
	- sk: violation_time_utc

Key attributes (representative):

- violation_type
- severity
- team_id, agent_id, audit_trace_id
- is_resolved

### 5) PendingParentTable

Purpose:

- buffers out-of-order spans when parent span has not arrived yet

Primary key:

- pk (S): org_id#audit_trace_id
- sk (S): span_id

Key attributes:

- raw_event_json
- ttl (N)
- receive_time_epoch_ms

## How Initial Requirement Is Satisfied

Requirement interpreted with existing model:

- one trigger == one audit_trace_id
- the run-level record is AuditTraceTable item (pk=org_id, sk=audit_trace_id)
- all event records for that trigger are in AgentInvocationTable under pk=org_id#audit_trace_id

So when one trigger creates two S3 files:

- AgentInvocationTable has two span items
- AuditTraceTable has one summary trace item with span_count=2
- UI/API can open full flow by reading all spans for that trace

## Loading Process (End-To-End)

### Step 1: Raw event in S3 archive

- SDK writes canonical event JSON to S3 with hash-based naming.

### Step 2: Validation Lambda

- validate schema
- validate org/agent registration constraints
- validate hash-chain prerequisites
- route invalid payloads to quarantine

### Step 3: TraceLinker Lambda

- write span item to AgentInvocationTable (idempotent conditional write)
- if parent span missing, put event in PendingParentTable
- if parent arrives later, resolve and remove pending entry

### Step 4: Trace Assembler Lambda

- update AuditTraceTable summary:
	- span_count
	- root span
	- start and last event timestamps
	- trace_status
- generate GovernanceViolationTable records when timeouts or integrity violations happen

### Step 5: Decision projection

- for explicit decision events, write DecisionEventTable items

## Query Pattern For One-Click Full Flow

When user clicks an event:

1. Read audit_trace_id from selected event.
2. Read trace summary from AuditTraceTable (pk=org_id, sk=audit_trace_id).
3. Query AgentInvocationTable GSI-1 TraceIndex by audit_trace_id ordered by event_time_utc.
4. Build DAG in UI using span_id and parent_span_id.
5. Load raw event JSON from S3 pointer only for deep drilldown.

This gives one run summary plus complete flow from all related spans.

## Large Payload Strategy

- DynamoDB stores query-efficient attributes only.
- Full raw payload remains in S3 archive (source of truth).
- For detailed view, API reads S3 object on demand and verifies hash if required.

This avoids DynamoDB item-size pressure and keeps forensic immutability intact.

## Example Using Provided Sample

For audit_trace_id 39e616e8-a845-49f7-a6b8-ad0d0c234e37:

- two events exist:
	- decision_seq=1 (mock-router)
	- decision_seq=2 (template-responder)
- both share same trace and session
- second event parent_span_id points to first event span_id

Expected table representation:

- AgentInvocationTable: 2 items under pk=my-org-id#39e616e8-a845-49f7-a6b8-ad0d0c234e37
- AuditTraceTable: 1 item for (pk=my-org-id, sk=39e616e8-a845-49f7-a6b8-ad0d0c234e37), span_count=2
- DecisionEventTable: 2 items if both are marked explicit decisions in pipeline rules
- GovernanceViolationTable: 0 items for this sample unless policy checks fail
- PendingParentTable: transient usage only if out-of-order arrival occurs

## Operational Controls

- capacity mode: PAY_PER_REQUEST for all tables
- encryption: KMS org-scoped key
- recovery: PITR enabled on persistent tables
- idempotency: conditional writes on event_id/span keys
- observability:
	- ingest latency
	- trace assembly lag
	- pending-parent backlog
	- violation counts by type

## Notes

- S3 archive remains forensic source of truth.
- DynamoDB remains optimized projection for operational query paths.
- The one-record-per-trigger view is represented by AuditTraceTable item keyed by audit_trace_id.

