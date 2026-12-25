export default function Pagination({ count, pageSize = 15, page, onChange }) {
  const totalPages = Math.max(1, Math.ceil(count / pageSize))
  if (totalPages <= 1) return null

  const pages = []
  const start = Math.max(1, page - 2)
  const end = Math.min(totalPages, start + 4)
  for (let p = start; p <= end; p++) pages.push(p)

  const from = (page - 1) * pageSize + 1
  const to = Math.min(count, page * pageSize)

  return (
    <nav className="pagination" aria-label="Pagination">
      <span className="pagination-summary">
        {from}–{to} of {count}
      </span>
      <div className="pagination-pages">
        <button type="button" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Previous page">
          ‹
        </button>
        {start > 1 && (
          <button type="button" onClick={() => onChange(1)} aria-label="Page 1">
            1
          </button>
        )}
        {start > 2 && <span aria-hidden="true">…</span>}
        {pages.map((p) => (
          <button
            type="button"
            key={p}
            className={p === page ? 'active' : ''}
            aria-current={p === page ? 'page' : undefined}
            aria-label={`Page ${p}`}
            onClick={() => onChange(p)}
          >
            {p}
          </button>
        ))}
        {end < totalPages - 1 && <span aria-hidden="true">…</span>}
        {end < totalPages && (
          <button type="button" onClick={() => onChange(totalPages)} aria-label={`Page ${totalPages}`}>
            {totalPages}
          </button>
        )}
        <button type="button" disabled={page >= totalPages} onClick={() => onChange(page + 1)} aria-label="Next page">
          ›
        </button>
      </div>
    </nav>
  )
}
