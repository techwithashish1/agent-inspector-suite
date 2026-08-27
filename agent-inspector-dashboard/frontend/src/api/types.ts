// Mirrors the DynamoDB item shapes described in
// agent-inspector-external-api/docs/dynamodb-ingestion-design.md and
// docs/schema.json. Kept permissive (extra fields allowed) since the
// backend passes DynamoDB items through largely as-is.

export interface AuditTrace {
  org_id?: string;
  audit_trace_id?: string;
  transaction_id?: string;
  trace_status?: "complete" | "incomplete" | "broken_chain" | "orphaned" | string;
  span_count?: number;
  root_span_id?: string;
  start_time_utc?: string;
  last_event_utc?: string;
  agent_ids?: string[];
  session_ids?: string[];
  [key: string]: unknown;
}

export interface InvocationEvent {
  event_id?: string;
  audit_trace_id?: string;
  span_id?: string;
  parent_span_id?: string | null;
  org_id?: string;
  team_id?: string;
  agent_id?: string;
  session_id?: string;
  transaction_id?: string;
  event_time_utc?: string;
  event_time_epoch_ms?: number;
  decision_seq?: number;
  model_name?: string | null;
  model_provider?: string | null;
  selected_option?: string | null;
  confidence?: number | null;
  output?: { result?: string | null };
  event_hash_sha256?: string;
  prev_event_hash_sha256?: string | null;
  s3_key?: string;
  [key: string]: unknown;
}

export interface DecisionEvent {
  audit_trace_id?: string;
  org_id?: string;
  env?: string;
  agent_id?: string;
  span_id?: string;
  event_time_utc?: string;
  action?: string;
  decision_type?: string;
  inputs_hash?: string;
  outputs_hash?: string;
  is_redacted?: boolean;
  confidence?: number | null;
  selected_option?: string | null;
  [key: string]: unknown;
}

export interface Violation {
  org_id?: string;
  violation_type?: string;
  severity?: "critical" | "high" | "medium" | "low" | string;
  team_id?: string;
  agent_id?: string;
  audit_trace_id?: string;
  is_resolved?: boolean;
  violation_time_utc?: string;
  event_id?: string;
  [key: string]: unknown;
}

export interface SpanLink {
  span_id: string;
  parent_span_id?: string | null;
  is_root: boolean;
  parent_missing: boolean;
}

export interface FlowResponse {
  trace: AuditTrace;
  spans: InvocationEvent[];
  decisions: DecisionEvent[];
  violations: Violation[];
  span_links: SpanLink[];
}

export interface PageResponse<T> {
  items: T[];
  next_token?: string | null;
  item_count: number;
}

// The canonical event JSON archived in S3 (docs/dynamodb-ingestion-design.md,
// "Large Payload Strategy") - this is the full event; DynamoDB items only
// project a query-efficient subset of it. Shape confirmed by fetching a live
// archived object. Kept permissive since every nested section carries its
// own additional_fields escape hatch.
export interface RawEvent {
  event_id?: string;
  audit_trace_id?: string;
  span_id?: string;
  parent_span_id?: string | null;
  schema_version?: string;
  event_time_utc?: string;
  event_time_epoch_ms?: number;
  identity?: {
    org_id?: string;
    team_id?: string;
    agent_id?: string;
    session_id?: string;
    caller_type?: string;
    [key: string]: unknown;
  };
  temporal?: { decision_seq?: number; [key: string]: unknown };
  model?: { model_name?: string; model_provider?: string; [key: string]: unknown };
  input?: {
    prompt?: string | null;
    prompt_ref?: string | null;
    prompt_hash_sha256?: string | null;
    conversation_history?: unknown;
    conversation_history_ref?: string | null;
    [key: string]: unknown;
  };
  reasoning?: { summary?: string; [key: string]: unknown };
  tool_calls?: { calls?: unknown[]; [key: string]: unknown };
  decision_points?: {
    decision_seq?: number;
    options_considered?: string[];
    selected_option?: string;
    selection_reason?: string;
    confidence?: number;
    [key: string]: unknown;
  };
  output?: { result?: string; [key: string]: unknown };
  governance?: {
    event_hash_sha256?: string;
    prev_event_hash_sha256?: string | null;
    retention_policy?: string;
    compliance_labels?: string[];
    replayability?: string;
    pii_detected?: boolean;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}
