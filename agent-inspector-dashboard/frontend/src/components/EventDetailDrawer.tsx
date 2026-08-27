import { useEffect, useState, type ReactNode } from "react";
import { api, ApiError } from "../api/client";
import type { RawEvent } from "../api/types";
import { colorForKey } from "../utils/color";
import { formatTime } from "../utils/format";
import { BooleanBadge } from "./StatusBadge";
import { CheckIcon, ChevronDownIcon, CloseIcon, CopyIcon } from "./icons";

/**
 * The full-detail view for one event: DynamoDB only projects a
 * query-efficient subset of fields (see backend/src/dashboard_api/normalize.py),
 * so anything not shown inline on a card - Model, Selected option, Confidence,
 * the prompt, the reasoning, the governance hash chain - lives only in the S3
 * archive. This fetches that canonical JSON on open and renders it as
 * structured sections, with the raw payload still available (collapsed) for
 * anyone who wants it verbatim.
 */
export function EventDetailDrawer({ s3Key, onClose }: { s3Key: string; onClose: () => void }) {
  const [data, setData] = useState<RawEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    setData(null);
    api
      .getRawEvent(s3Key)
      .then(setData)
      .catch((err: ApiError) =>
        setError(
          err.status === 503
            ? "Raw event archive lookup isn't configured on this deployment (no RawEventBucketName)."
            : err.status === 404
              ? "This event's raw JSON was not found in the archive bucket."
              : err.message
        )
      )
      .finally(() => setLoading(false));
  }, [s3Key]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const identity = data?.identity;
  const model = data?.model;
  const decision = data?.decision_points;
  const input = data?.input;
  const reasoning = data?.reasoning;
  const output = data?.output;
  const governance = data?.governance;
  const toolCalls = data?.tool_calls?.calls ?? [];
  const agentColor = colorForKey(identity?.agent_id);

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Event details">
        <div className="drawer-header">
          <div>
            <div className="drawer-title">Event details</div>
            {data?.event_id && (
              <div className="drawer-subtitle mono">
                {data.event_id}
                <CopyButton value={data.event_id} />
              </div>
            )}
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <CloseIcon />
          </button>
        </div>

        {loading && <div className="state-message">Loading event…</div>}
        {error && <div className="state-message error">{error}</div>}

        {data && !loading && !error && (
          <div className="drawer-body">
            <div className="drawer-summary">
              <span className="drawer-agent" style={{ color: agentColor }}>
                <span className="dot" style={{ background: agentColor }} />
                {identity?.agent_id ?? "unknown agent"}
              </span>
              <span className="drawer-time">{formatTime(data.event_time_utc)}</span>
              {identity?.caller_type && <span className="badge badge-neutral">{identity.caller_type}</span>}
              {governance?.pii_detected && <span className="badge badge-critical">⚠ PII detected</span>}
            </div>

            <Section title="Overview">
              <FieldGrid>
                <Field label="Organization">{identity?.org_id ?? "—"}</Field>
                <Field label="Team">{identity?.team_id ?? "—"}</Field>
                <Field label="Session">
                  <span className="mono">{identity?.session_id ?? "—"}</span>
                </Field>
                <Field label="Span id">
                  <span className="mono">{data.span_id ?? "—"}</span>
                </Field>
                <Field label="Parent span id">
                  <span className="mono">{data.parent_span_id ?? "—"}</span>
                </Field>
                <Field label="Decision seq">{data.temporal?.decision_seq ?? "—"}</Field>
              </FieldGrid>
            </Section>

            <Section title="Model & decision">
              <FieldGrid>
                <Field label="Model">
                  {model?.model_name ?? "—"}
                  {model?.model_provider ? <span className="text-muted"> ({model.model_provider})</span> : null}
                </Field>
                <Field label="Selected option">{decision?.selected_option ?? "—"}</Field>
                <Field label="Confidence">
                  {typeof decision?.confidence === "number" ? (
                    <ConfidenceMeter value={decision.confidence} />
                  ) : (
                    "—"
                  )}
                </Field>
              </FieldGrid>
              {decision?.options_considered && decision.options_considered.length > 0 && (
                <div className="chip-row">
                  {decision.options_considered.map((o) => (
                    <span key={o} className={`chip${o === decision.selected_option ? " chip-selected" : ""}`}>
                      {o}
                    </span>
                  ))}
                </div>
              )}
              {decision?.selection_reason && <p className="drawer-text">{decision.selection_reason}</p>}
            </Section>

            {reasoning?.summary && (
              <Section title="Reasoning">
                <p className="drawer-text">{reasoning.summary}</p>
              </Section>
            )}

            {input?.prompt && (
              <Section title="Prompt">
                <pre className="drawer-pre">{input.prompt}</pre>
              </Section>
            )}

            {output?.result && (
              <Section title="Output">
                <p className="drawer-text">{output.result}</p>
              </Section>
            )}

            {toolCalls.length > 0 && (
              <Section title={`Tool calls (${toolCalls.length})`}>
                <pre className="drawer-pre">{JSON.stringify(toolCalls, null, 2)}</pre>
              </Section>
            )}

            {governance && (
              <Section title="Governance & integrity">
                <FieldGrid>
                  <Field label="Event hash">
                    <span className="mono">{shortHash(governance.event_hash_sha256)}</span>
                    <CopyButton value={governance.event_hash_sha256} />
                  </Field>
                  <Field label="Previous hash">
                    <span className="mono">{shortHash(governance.prev_event_hash_sha256)}</span>
                    {governance.prev_event_hash_sha256 && <CopyButton value={governance.prev_event_hash_sha256} />}
                  </Field>
                  <Field label="Retention policy">{governance.retention_policy ?? "—"}</Field>
                  <Field label="Replayability">{governance.replayability ?? "—"}</Field>
                  <Field label="PII detected">
                    <BooleanBadge value={governance.pii_detected} trueLabel="Yes" falseLabel="No" />
                  </Field>
                </FieldGrid>
                {governance.compliance_labels && governance.compliance_labels.length > 0 && (
                  <div className="chip-row">
                    {governance.compliance_labels.map((c) => (
                      <span key={c} className="chip">
                        {c}
                      </span>
                    ))}
                  </div>
                )}
              </Section>
            )}

            <div className="drawer-raw-toggle">
              <button className="link-btn" onClick={() => setShowRaw((v) => !v)}>
                <ChevronDownIcon style={{ transform: showRaw ? "rotate(180deg)" : undefined, transition: "transform 150ms" }} />
                {showRaw ? "Hide raw JSON" : "Show raw JSON"}
              </button>
              {showRaw && <CopyButton value={JSON.stringify(data, null, 2)} label="Copy JSON" />}
            </div>
            {showRaw && <pre className="drawer-pre">{JSON.stringify(data, null, 2)}</pre>}

            <div className="drawer-footer mono">{s3Key}</div>
          </div>
        )}
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="drawer-section">
      <div className="drawer-section-title">{title}</div>
      {children}
    </div>
  );
}

function FieldGrid({ children }: { children: ReactNode }) {
  return <div className="timeline-body">{children}</div>;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="timeline-field">
      <div className="field-label">{label}</div>
      <div className="field-value">{children}</div>
    </div>
  );
}

function ConfidenceMeter({ value }: { value: number }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return (
    <span className="confidence-meter">
      <span className="confidence-track">
        <span className="confidence-fill" style={{ width: `${pct}%` }} />
      </span>
      <span className="mono">{pct.toFixed(0)}%</span>
    </span>
  );
}

function CopyButton({ value, label }: { value?: string | null; label?: string }) {
  const [copied, setCopied] = useState(false);
  if (!value) return null;
  return (
    <button
      className="copy-btn"
      title="Copy to clipboard"
      onClick={async (e) => {
        e.stopPropagation();
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          // clipboard unavailable - silently ignore, the value is still selectable text
        }
      }}
    >
      {copied ? <CheckIcon /> : <CopyIcon />}
      {label && <span>{copied ? "Copied" : label}</span>}
    </button>
  );
}

function shortHash(hash?: string | null): string {
  if (!hash) return "—";
  return hash.length > 20 ? `${hash.slice(0, 10)}…${hash.slice(-6)}` : hash;
}
