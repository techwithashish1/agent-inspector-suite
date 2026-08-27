// Deterministic categorical color assignment for identity badges (agent_id,
// model_name, …). These labels are always shown alongside the color (never
// color alone), so cycling past the first 3 "all-pairs safe" slots is fine
// here per the dataviz palette notes.
const SERIES_COUNT = 8;

export function colorForKey(key: string | undefined | null): string {
  if (!key) return "var(--text-muted)";
  let hash = 0;
  for (let i = 0; i < key.length; i++) {
    hash = (hash * 31 + key.charCodeAt(i)) >>> 0;
  }
  const slot = (hash % SERIES_COUNT) + 1;
  return `var(--series-${slot})`;
}
