interface PaginationProps {
  hasNext: boolean;
  onNext: () => void;
  canGoBack: boolean;
  onBack: () => void;
  loading?: boolean;
}

export function Pagination({ hasNext, onNext, canGoBack, onBack, loading }: PaginationProps) {
  if (!hasNext && !canGoBack) return null;
  return (
    <div className="pagination">
      <button className="btn" onClick={onBack} disabled={!canGoBack || loading}>
        ← Previous
      </button>
      <button className="btn" onClick={onNext} disabled={!hasNext || loading}>
        Next →
      </button>
    </div>
  );
}
