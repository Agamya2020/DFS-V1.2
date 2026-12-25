export default function Badge({ kind }) {
  if (!kind) return null
  return (
    <span className={`badge badge-${kind}`}>
      <span className="badge-dot" aria-hidden="true" />
      {kind}
    </span>
  )
}
