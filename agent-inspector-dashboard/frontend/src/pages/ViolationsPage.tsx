import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import type { Violation } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/LoadingState";
import { Pagination } from "../components/Pagination";
import { SeverityBadge } from "../components/StatusBadge";
import { SearchIcon } from "../components/icons";
import { formatTime, localInputToIso, shortId } from "../utils/format";

const RESOLVED_OPTIONS = [
  { value: "", label: "Any" },
  { value: "false", label: "Unresolved" },
  { value: "true", label: "Resolved" },
];

export default function ViolationsPage() {
  const [orgId, setOrgId] = useState("");
  const [teamId, setTeamId] = useState("");
  const [violationType, setViolationType] = useState("");
  const [isResolved, setIsResolved] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");

  const [items, setItems] = useState<Violation[] | null>(null);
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

    const call = teamId.trim()
      ? api.listViolationsByTeam(orgId.trim(), teamId.trim(), { next_token: tokens[pageTokenIndex] })
      : api.listViolations(orgId.trim(), {
          violation_type: violationType || undefined,
          is_resolved: isResolved ? isResolved === "true" : undefined,
          start_time: localInputToIso(startTime),
          end_time: localInputToIso(endTime),
          next_token: tokens[pageTokenIndex],
        });

    call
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
        <h1>Governance violations</h1>
        <p className="page-subtitle">Policy and integrity violations captured across an organization's traces.</p>
      </div>

      <form className="filter-bar" onSubmit={handleSubmit}>
        <div className="filter-field">
          <label>Org id *</label>
          <input value={orgId} onChange={(e) => setOrgId(e.target.value)} placeholder="my-org-id" required />
        </div>
        <div className="filter-field">
          <label>Team id</label>
          <input value={teamId} onChange={(e) => setTeamId(e.target.value)} placeholder="optional" />
        </div>
        <div className="filter-field">
          <label>Violation type</label>
          <input
            value={violationType}
            onChange={(e) => setViolationType(e.target.value)}
            placeholder="optional"
            disabled={Boolean(teamId.trim())}
          />
        </div>
        <div className="filter-field">
          <label>Resolved</label>
          <select value={isResolved} onChange={(e) => setIsResolved(e.target.value)} disabled={Boolean(teamId.trim())}>
            {RESOLVED_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="filter-field">
          <label>Start time</label>
          <input
            type="datetime-local"
            value={startTime}
            onChange={(e) => setStartTime(e.target.value)}
            disabled={Boolean(teamId.trim())}
          />
        </div>
        <div className="filter-field">
          <label>End time</label>
          <input
            type="datetime-local"
            value={endTime}
            onChange={(e) => setEndTime(e.target.value)}
            disabled={Boolean(teamId.trim())}
          />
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
              {items.length} violation{items.length === 1 ? "" : "s"}
            </span>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Severity</th>
                  <th>Team</th>
                  <th>Agent</th>
                  <th>Trace</th>
                  <th>Resolved</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {items.map((v, i) => (
                  <tr key={v.event_id ?? i}>
                    <td>{v.violation_type ?? "—"}</td>
                    <td>
                      <SeverityBadge severity={v.severity} />
                    </td>
                    <td className="mono">{v.team_id ?? "—"}</td>
                    <td className="mono">{shortId(v.agent_id)}</td>
                    <td className="mono">{shortId(v.audit_trace_id, 12)}</td>
                    <td>{v.is_resolved ? "Yes" : "No"}</td>
                    <td>{formatTime(v.violation_time_utc)}</td>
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
