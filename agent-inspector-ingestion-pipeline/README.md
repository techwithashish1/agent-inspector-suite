# agent-inspector-ingestion-pipeline

S3-driven ingestion pipeline that processes agent event files and projects data into agent-inspector-store(multiple DynamoDB tables) using Lambda and Step Functions.


![alt text](image.png)

## Current Repository Layout

- infra/
  - template-ingestion.yaml
- src/lambdas/
  - read_and_validate/
  - route_record/
  - write_agent_invocation/
  - upsert_audit_trace/
  - write_decision_event/
  - write_governance_violation/
  - finalize_file/
- statemachine/
  - ingestion.asl.json
- docs/
  - s3-to-dynamodb-sam-implementation.md

## Ingestion Flow - Loading Process (End-To-End)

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

## Deployment Model

Deploy in this order:

Ingestion stack: EventBridge, SQS, Pipe, Step Functions, Lambda
Note: The DynamoDB table should be present, as the name will be provided

## Build

Run from repository root:

```bash
sam build -t infra/template-ingestion.yaml
```

## Deploy Data Stack

## Deploy Ingestion Stack

```bash
sam deploy \
  --template-file .aws-sam/build/template-ingestion.yaml \
  --stack-name agent-inspector-ingestion-pipeline \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    DataStackName=agent-inspector-data-store \
    SourceBucketName=<your-source-bucket> \
    InboundPrefix=inbound/ \
    ProcessedPrefix=processed/ \
    FailedPrefix=failed/
```
or

```bash
sam deploy --guided
```

## Notes

- Ingestion template uses relative paths to code outside infra:
  - Lambda CodeUri paths: ../src/lambdas/...
  - State machine DefinitionUri: ../statemachine/ingestion.asl.json
- DynamoDB table names are imported from the data stack via CloudFormation exports.

## Next Enhancements

- Add full schema and governance validation rules.
- Add explicit failure branch in state machine and failed/ move handling.
- Add PendingParentTable reconciliation logic for out-of-order spans.
- Add CloudWatch alarms for queue DLQ, state machine failures, and Lambda errors.
