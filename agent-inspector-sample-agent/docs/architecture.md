# Architecture: SDK Attachment to the Sample Agent Flow

## 1 — Local Dry-Run (no AWS needed)

```mermaid
flowchart TD
    subgraph YourCode["Your Agent Code (agent-inspector-sample-agent)"]
        UI["User Input\n'I need a refund...'"]
        CR["LangGraph Node\nclassify_request"]
        DR["LangGraph Node\ndraft_response"]
        OUT["JSON Response\nroute + response + span IDs"]
    end

    subgraph SDK["agent-inspector-sdk"]
        CFG["sdk.configure()\n  dry_run=True\n  org_id, team_id, agent_id\n  s3_bucket (not used in dry-run)"]
        DEC1["sdk.decision()\n  action='classify_request'\n  options_considered=ROUTES\n  selected_option=route\n  confidence=0.91\n  metadata: prompt, trace_id"]
        DEC2["sdk.decision()\n  action='draft_response'\n  selected_option=route"]
        FLUSH["sdk.flush()\n  (no-op in dry-run)"]
        SCHEMA["_schema.py\n  build DecisionEvent\n  compute SHA-256 hash\n  return span_id"]
    end

    UI --> CFG
    CFG --> CR
    CR --> DEC1
    DEC1 --> SCHEMA
    SCHEMA -->|span_id| CR
    CR --> DR
    DR --> DEC2
    DEC2 --> SCHEMA
    SCHEMA -->|span_id| DR
    DR --> FLUSH
    FLUSH --> OUT

    style SDK fill:#f0f4ff,stroke:#4a6fa5
    style YourCode fill:#f9fff0,stroke:#4a8c5c
```

## 2 — With AWS (Bedrock + S3)

```mermaid
flowchart TD
    subgraph YourCode["Your Agent Code"]
        UI["User Input"]
        CR["classify_request node"]
        DR["draft_response node"]
        OUT["JSON Response"]
    end

    subgraph SDK["agent-inspector-sdk"]
        CFG["sdk.configure()\n  dry_run=False\n  s3_bucket=audit-bucket\n  compliance_mode=best_effort"]
        DEC1["sdk.decision()\n  builds DecisionEvent\n  computes SHA-256 hash"]
        DEC2["sdk.decision()"]
        QUEUE["In-memory queue\n(up to 1000 events)"]
        FLUSH_ENGINE["Background flush thread\nevery 5 seconds"]
        FLUSH["sdk.flush()\n(explicit drain)"]
    end

    subgraph AWS["AWS"]
        BEDROCK["Amazon Bedrock\nChatBedrockConverse\n(classification LLM)"]
        S3["S3 Audit Bucket\nevents/org/env/yyyy/mm/dd/agent_id/event_id.json\nServerSideEncryption=aws:kms"]
        KMS["AWS KMS\norg-scoped CMK"]
        TMP["Local /tmp fallback\n(best_effort mode only)"]
    end

    UI --> CFG
    CFG --> CR
    CR -->|use_bedrock=True| BEDROCK
    BEDROCK -->|route + rationale + confidence| CR
    CR --> DEC1
    DEC1 --> QUEUE
    CR --> DR
    DR --> DEC2
    DEC2 --> QUEUE
    DR --> FLUSH
    QUEUE --> FLUSH_ENGINE
    FLUSH_ENGINE -->|write batch| S3
    FLUSH -->|drain queue| S3
    S3 --> KMS
    FLUSH_ENGINE -->|on S3 failure\nbest_effort| TMP
    TMP -->|retry on next flush| S3
    FLUSH --> OUT

    style SDK fill:#f0f4ff,stroke:#4a6fa5
    style YourCode fill:#f9fff0,stroke:#4a8c5c
    style AWS fill:#fff8f0,stroke:#c47a1a
```

## 3 — AgentCore Full Deployment

```mermaid
flowchart TD
    subgraph CLIENT["API Caller"]
        REQ["HTTP POST\n{user_input, session_id, trace_id}"]
    end

    subgraph AGENTCORE["AWS Bedrock AgentCore (Container)"]
        WRAPPER["agentcore_runtime.lambda_handler()\n  normalize_event()\n  invoke()"]
        GRAPH["LangGraph Graph\n  classify_request\n  draft_response"]
        SDK_INIT["sdk.configure()\n  reads env vars"]
    end

    subgraph SDK["agent-inspector-sdk"]
        DEC["sdk.decision()\n  per LangGraph node"]
        HASH["SHA-256 canonical hash\n  per event"]
        BUF["in-memory queue\n+ /tmp fallback"]
        FL["sdk.flush()"]
    end

    subgraph AWS["AWS"]
        BEDROCK_LLM["Amazon Bedrock\n(LLM routing)"]
        S3_AUDIT["S3 WORM Audit Bucket\n(governance events)"]
        KMS2["KMS CMK\n(at-rest encryption)"]
        SSM["SSM Parameter Store\n(bucket ARN, region)"]
    end

    REQ --> WRAPPER
    WRAPPER --> SDK_INIT
    SDK_INIT -->|reads| SSM
    WRAPPER --> GRAPH
    GRAPH -->|classify node| BEDROCK_LLM
    BEDROCK_LLM -->|route| GRAPH
    GRAPH --> DEC
    DEC --> HASH
    HASH --> BUF
    BUF --> FL
    FL --> S3_AUDIT
    S3_AUDIT --> KMS2
    WRAPPER -->|JSON response| CLIENT

    style SDK fill:#f0f4ff,stroke:#4a6fa5
    style AGENTCORE fill:#f9fff0,stroke:#4a8c5c
    style AWS fill:#fff8f0,stroke:#c47a1a
    style CLIENT fill:#f5f5f5,stroke:#888
```
