import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { AuditTrace } from "../api/types";
import { TraceStatusBadge } from "../components/StatusBadge";
import { LoadingState, EmptyState, ErrorState } from "../components/LoadingState";
import { Pagination } from "../components/Pagination";
import { SearchIcon } from "../components/icons";
import { formatTime, localInputToIso, shortId } from "../utils/format";

const TRACE_STATUSES = ["", "complete", "incomplete", "broken_chain", "orphaned"];

export default function TracesPage() {
  const navigate = useNavigate();
  const [orgId, setOrgId] = useState("");
  const [traceStatus, setTraceStatus] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");

  const [items, setItems] = useState<AuditTrace[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tokenStack, setTokenStack] = useState<(string | undefined)[]>([undefined]);
  const [pageIndex, setPageIndex] = useState(0);
  const [nextToken, setNextToken] = useState<string | undefined>(undefined);

  function search(pageTokenIndex = 0, tokens = tokenStack) {
    if (!orgId.trim()) {
      setError("Organization id is required.");
      return;
    }
    setLoading(true);
    setError(null);
    api
      .listTraces(orgId.trim(), {
        trace_status: traceStatus || undefined,
        start_time: localInputToIso(startTime),
        end_time: localInputToIso(endTime),
        next_token: tokens[pageTokenIndex],
      })
      .then((res) => {
        setItems(res.items);
        setNextToken(res.next_token ?? undefined);
        setPageIndex(pageTokenIndex);
      })
      .catch((err: ApiError) => setError(err.message))
      .finally(() => setLoading(false));
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setTokenStack([undefined]);
    search(0, [undefined]);
  }

  function handleNext() {
    if (!nextToken) return;
    const newStack = [...tokenStack.slice(0, pageIndex + 1), nextToken];
    setTokenStack(newStack);
    search(pageIndex + 1, newStack);
  }

  function handleBack() {
    if (pageIndex === 0) return;
    search(pageIndex - 1, tokenStack);
  }

  return (
    <div>
      <div className="page-header">
        <h1>Audit traces</h1>
        <p className="page-subtitle">Search by organization, then open a trace to see its full end-to-end flow.</p>
      </div>

      <form className="filter-bar" onSubmit={handleSubmit}>
        <div className="filter-field">
          <label>Org id *</label>
          <input value={orgId} onChange={(e) => setOrgId(e.target.value)} placeholder="my-org-id" required />
        </div>
        <div className="filter-field">
          <label>Status</label>
          <select value={traceStatus} onChange={(e) => setTraceStatus(e.target.value)}>
            {TRACE_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s || "Any"}
              </option>
            ))}
          </select>
        </div>
        <div className="filter-field">
          <label>Start time</label>
          <input type="datetime-local" value={startTime} onChange={(e) => setStartTime(e.target.value)} />
        </div>
        <div className="filter-field">
          <label>End time</label>
          <input type="datetime-local" value={endTime} onChange={(e) => setEndTime(e.target.value)} />
        </div>
        <div className="filter-actions">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            <SearchIcon />
            Search
          </button>
        </div>
      </form>

      {loading && <LoadingState />}
      {error && <ErrorState message={error} />}
      {!loading && !error && items && items.length === 0 && <EmptyState />}

      {!loading && !error && items && items.length > 0 && (
        <>
          <div className="results-bar">
            <span className="results-count">
              {items.length} trace{items.length === 1 ? "" : "s"}
            </span>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Trace id</th>
                  <th>Status</th>
                  <th>Spans</th>
                  <th>Start</th>
                  <th>Last event</th>
                  <th>Transaction</th>
                </tr>
              </thead>
              <tbody>
                {items.map((trace) => (
                  <tr
                    key={trace.audit_trace_id}
                    onClick={() => navigate(`/traces/${encodeURIComponent(orgId.trim())}/${encodeURIComponent(trace.audit_trace_id!)}`)}
                  >
                    <td className="mono">{shortId(trace.audit_trace_id, 16)}</td>
                    <td>
                      <TraceStatusBadge status={trace.trace_status} />
                    </td>
                    <td>{trace.span_count ?? "—"}</td>
                    <td>{formatTime(trace.start_time_utc)}</td>
                    <td>{formatTime(trace.last_event_utc)}</td>
                    <td className="mono">{shortId(trace.transaction_id, 12)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination hasNext={Boolean(nextToken)} onNext={handleNext} canGoBack={pageIndex > 0} onBack={handleBack} loading={loading} />
        </>
      )}
    </div>
  );
}
