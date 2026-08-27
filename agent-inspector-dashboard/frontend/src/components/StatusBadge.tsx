/**
 * Status is always shown as icon + label + color (never color alone), per
 * the dataviz status-palette rule: on the light surface, warning/serious
 * sit under 3:1 contrast, so color is a reinforcing cue, not the carrier.
 */

const TRACE_STATUS_MAP: Record<string, { cls: string; symbol: string; label: string }> = {
  complete: { cls: "badge-good", symbol: "✓", label: "Complete" },
  incomplete: { cls: "badge-warning", symbol: "●", label: "Incomplete" },
  broken_chain: { cls: "badge-critical", symbol: "✕", label: "Broken chain" },
  orphaned: { cls: "badge-serious", symbol: "▲", label: "Orphaned" },
};

const SEVERITY_MAP: Record<string, { cls: string; symbol: string; label: string }> = {
  critical: { cls: "badge-critical", symbol: "✕", label: "Critical" },
  high: { cls: "badge-serious", symbol: "▲", label: "High" },
  medium: { cls: "badge-warning", symbol: "●", label: "Medium" },
  low: { cls: "badge-neutral", symbol: "○", label: "Low" },
};

function Badge({ cls, symbol, label }: { cls: string; symbol: string; label: string }) {
  return (
    <span className={`badge ${cls}`}>
      <span aria-hidden="true">{symbol}</span>
      {label}
    </span>
  );
}

export function TraceStatusBadge({ status }: { status?: string }) {
  const entry = (status && TRACE_STATUS_MAP[status]) || { cls: "badge-neutral", symbol: "○", label: status || "Unknown" };
  return <Badge {...entry} />;
}

export function SeverityBadge({ severity }: { severity?: string }) {
  const entry = (severity && SEVERITY_MAP[severity]) || { cls: "badge-neutral", symbol: "○", label: severity || "Unknown" };
  return <Badge {...entry} />;
}

export function BooleanBadge({ value, trueLabel, falseLabel }: { value?: boolean; trueLabel: string; falseLabel: string }) {
  return value ? (
    <Badge cls="badge-good" symbol="✓" label={trueLabel} />
  ) : (
    <Badge cls="badge-neutral" symbol="○" label={falseLabel} />
  );
}
