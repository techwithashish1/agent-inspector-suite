export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return <div className="state-message">{label}</div>;
}

export function EmptyState({ label = "No results found." }: { label?: string }) {
  return <div className="state-message">{label}</div>;
}

export function ErrorState({ message }: { message: string }) {
  return <div className="state-message error">{message}</div>;
}
