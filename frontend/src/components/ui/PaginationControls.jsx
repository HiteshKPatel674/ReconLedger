export default function PaginationControls({ page, count, pageSize = 20, hasPrevious, hasNext, loading = false, onPrevious, onNext }) {
  const start = count === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = Math.min(page * pageSize, count);
  return (
    <nav className="pagination-bar" aria-label="Pagination">
      <span className="text-xs text-[#8f9ec0] tabular-nums">
        {count ? `${start}–${end} of ${count}` : '0 results'} · page {page}
      </span>
      <div className="flex gap-2">
        <button className="button-secondary" disabled={!hasPrevious || loading} onClick={onPrevious}>Previous</button>
        <button className="button-secondary" disabled={!hasNext || loading} onClick={onNext}>Next</button>
      </div>
    </nav>
  );
}
