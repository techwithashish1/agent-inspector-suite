import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { FlowResponse } from "../api/types";
import { FlowTimeline } from "../components/FlowTimeline";
import { EmptyState, ErrorState, LoadingState } from "../components/LoadingState";
import { SeverityBadge, TraceStatusBadge } from "../components/StatusBadge";
import { StatRow, StatTile } from "../components/StatTile";
import { ArrowLeftIcon } from "../components/icons";
import { formatTime } from "../utils/format";

export default function TraceFlowPage() {
  const { orgId, traceId } = useParams<{ orgId: string; traceId: string }>();
  const [flow, setFlow] = useState<FlowResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!orgId || !traceId) return;
    setLoading(true);
    setError(null);
    api
      .getTraceFlow(orgId, traceId)
      .then(setFlow)
      .catch((err: ApiError) => setError(err.status === 404 ? "Trace not found." : err.message))
      .finally(() => setLoading(false));
  }, [orgId, traceId]);

  if (loading) return <LoadingState label="Loading flow…" />;
  if (error) return <ErrorState message={error} />;
  if (!flow) return <EmptyState />;

  const { trace, spans, decisions, violations, span_links } = flow;
  const brokenLinks = span_links.filter((l) => l.parent_missing).length;
  const agentCount = new Set(spans.map((s) => s.agent_id).filter(Boolean)).size;

  return (
    <div>
      <Link to="/" className="link-btn" style={{ marginBottom: 16 }}>
        <ArrowLeftIcon />
        Back to traces
      </Link>

      <div className="flow-header">
        <h1>Trace flow</h1>
        <div className="trace-id mono">{traceId}</div>
        <div className="flow-meta">
          <div className="meta-item">
            <div className="meta-label">Status</div>
            <div className="meta-value">
              <TraceStatusBadge status={trace.trace_status} />
            </div>
          </div>
          <div className="meta-item">
            <div className="meta-label">Org</div>
            <div className="meta-value mono">{orgId}</div>
          </div>
          <div className="meta-item">
            <div className="meta-label">Transaction</div>
            <div className="meta-value mono">{trace.transaction_id ?? "—"}</div>
          </div>
          <div className="meta-item">
            <div className="meta-label">Started</div>
            <div className="meta-value">{formatTime(trace.start_time_utc)}</div>
          </div>
          <div className="meta-item">
            <div className="meta-label">Last event</div>
            <div className="meta-value">{formatTime(trace.last_event_utc)}</div>
          </div>
        </div>
      </div>

      <StatRow>
        <StatTile label="Spans" value={spans.length} />
        <StatTile label="Agents involved" value={agentCount} />
        <StatTile label="Decisions" value={decisions.length} />
        <StatTile label="Chain issues" value={brokenLinks} />
        <StatTile label="Violations" value={violations.length} />
      </StatRow>

      <div className="section-heading">Execution sequence</div>
      <FlowTimeline spans={spans} spanLinks={span_links} decisions={decisions} />

      {violations.length > 0 && (
        <>
          <div className="section-heading">Violations on this trace</div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Severity</th>
                  <th>Time</th>
                  <th>Resolved</th>
                </tr>
              </thead>
              <tbody>
                {violations.map((v, i) => (
                  <tr key={i}>
                    <td>{v.violation_type ?? "—"}</td>
                    <td>
                      <SeverityBadge severity={v.severity} />
                    </td>
                    <td>{formatTime(v.violation_time_utc)}</td>
                    <td>{v.is_resolved ? "Yes" : "No"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
