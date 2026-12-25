export default function UsageBar({ label, usage }) {
  if (!usage) return null
  const pct = Math.min(100, (usage.used / Math.max(usage.limit, 1)) * 100)
  const level = pct >= 100 ? 'full' : pct >= 80 ? 'high' : 'ok'
  return (
    <div className="usage-bar">
      <div className="usage-label">
        <span>{label}</span>
        <span className="usage-figure">
          {usage.used} {usage.unlimited ? '· Unlimited' : `/ ${usage.limit}`}
        </span>
      </div>
      {!usage.unlimited && (
        <div
          className="usage-track"
          role="progressbar"
          aria-label={label}
          aria-valuemin={0}
          aria-valuemax={usage.limit}
          aria-valuenow={usage.used}
        >
          <div className={`usage-fill usage-${level}`} style={{ width: `${pct}%` }} />
        </div>
      )}
      {!usage.unlimited && level !== 'ok' && (
        <div className={`usage-note usage-note-${level}`}>{level === 'full' ? 'Limit reached' : 'Nearing limit'}</div>
      )}
    </div>
  )
}
