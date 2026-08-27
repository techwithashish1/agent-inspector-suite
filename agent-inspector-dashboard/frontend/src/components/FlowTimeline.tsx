import { useState, type ReactNode } from "react";
import type { DecisionEvent, InvocationEvent, SpanLink } from "../api/types";
import { colorForKey } from "../utils/color";
import { formatDuration, formatTime, msBetween, shortId } from "../utils/format";
import { EventDetailDrawer } from "./EventDetailDrawer";
import { InfoIcon } from "./icons";

interface FlowTimelineProps {
  spans: InvocationEvent[];
  spanLinks: SpanLink[];
  decisions: DecisionEvent[];
}

/**
 * Renders the execution sequence for one trace: spans in event_time_utc
 * order (already sorted server-side), each annotated with its position in
 * the chain (root vs. child, and whether its declared parent is actually
 * present - "broken chain" traces surface here, not just as a status pill).
 */
export function FlowTimeline({ spans, spanLinks, decisions }: FlowTimelineProps) {
  const [openDetailKey, setOpenDetailKey] = useState<string | null>(null);
  const linkBySpanId = new Map(spanLinks.map((l) => [l.span_id, l]));
  const decisionsBySpanId = new Map<string, DecisionEvent[]>();
  for (const d of decisions) {
    if (!d.span_id) continue;
    const list = decisionsBySpanId.get(d.span_id) ?? [];
    list.push(d);
    decisionsBySpanId.set(d.span_id, list);
  }

  if (spans.length === 0) {
    return <div className="state-message">No spans recorded for this trace.</div>;
  }

  return (
    <div className="timeline">
      {spans.map((span, index) => {
        const link = span.span_id ? linkBySpanId.get(span.span_id) : undefined;
        const parentMissing = Boolean(link?.parent_missing);
        const prevTime = index > 0 ? spans[index - 1].event_time_utc : null;
        const delta = formatDuration(msBetween(prevTime, span.event_time_utc));
        const spanDecisions = span.span_id ? decisionsBySpanId.get(span.span_id) ?? [] : [];
        const color = colorForKey(span.agent_id);

        return (
          <div className="timeline-item" key={span.span_id ?? index}>
            <span className="timeline-node" style={{ background: color }} />
            <div className={`timeline-card${parentMissing ? " parent-missing" : ""}`}>
              <div className="timeline-card-header">
                <span className="timeline-seq">#{span.decision_seq ?? index + 1}</span>
                <span className="timeline-agent" style={{ color }}>
                  {span.agent_id ?? "unknown agent"}
                </span>
                {link?.is_root && <span className="badge badge-neutral">root</span>}
                {parentMissing && <span className="badge badge-critical">✕ parent missing</span>}
                <span className="timeline-time">
                  {formatTime(span.event_time_utc)} {delta && <span className="mono">{delta}</span>}
                </span>
              </div>

              <div className="timeline-body">
                <Field label="Session">
                  <span className="mono">{shortId(span.session_id)}</span>
                </Field>
                <Field label="Span id">
                  <span className="mono">{shortId(span.span_id)}</span>
                </Field>
                <Field label="Decision seq">{span.decision_seq ?? "—"}</Field>
              </div>
              <div className="timeline-note">
                Model, selected option, confidence and the full prompt aren't indexed in DynamoDB — open{" "}
                <strong>More info</strong> to pull them from the archive.
              </div>

              {span.parent_span_id && (
                <div className="timeline-parent-link">
                  parent span: <span className="mono">{shortId(span.parent_span_id)}</span>
                  {parentMissing && " (not found in this trace - possible out-of-order or dropped event)"}
                </div>
              )}

              {spanDecisions.map((d, i) => (
                <div className="timeline-parent-link" key={i}>
                  decision: <strong>{d.decision_type ?? d.action ?? "decision"}</strong>
                  {d.selected_option ? ` → ${d.selected_option}` : ""}
                  {d.is_redacted ? " (redacted)" : ""}
                </div>
              ))}

              {span.s3_key && (
                <div className="timeline-actions">
                  <button className="btn btn-secondary btn-sm" onClick={() => setOpenDetailKey(span.s3_key!)}>
                    <InfoIcon />
                    More info
                  </button>
                </div>
              )}
            </div>
          </div>
        );
      })}

      {openDetailKey && <EventDetailDrawer s3Key={openDetailKey} onClose={() => setOpenDetailKey(null)} />}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="timeline-field">
      <div className="field-label">{label}</div>
      <div className="field-value">{children}</div>
    </div>
  );
}
