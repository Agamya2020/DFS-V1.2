import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { accountsApi, casesApi, dashboardApi } from '../api/client'
import { useAuth } from '../api/AuthContext'
import Badge from './Badge'
import Banner from './Banner'
import PlanLimitNotice from './PlanLimitNotice'

/* ------------------------------------------------------------------ */
/* Case assignment                                                     */
/* ------------------------------------------------------------------ */
export function CaseAssignment({ cases, onChanged }) {
  const { me } = useAuth()
  const canAssign = !!me?.is_admin
  const [members, setMembers] = useState([])
  const [choice, setChoice] = useState({})
  const [busyId, setBusyId] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!canAssign) return
    accountsApi
      .members()
      .then((r) => setMembers(r.results))
      .catch((e) => setError(e.message))
  }, [canAssign])

  async function assign(c) {
    const userId = choice[c.id]
    if (!userId) return
    setBusyId(c.id)
    setError('')
    setNotice('')
    try {
      await casesApi.assign(c.id, userId)
      const who = members.find((m) => String(m.id) === String(userId))
      setNotice(`${c.case_number} assigned to ${who ? who.full_name : 'the selected user'}.`)
      setChoice((x) => ({ ...x, [c.id]: '' }))
      onChanged?.()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">Case assignment</div>
        <Link className="btn btn-sm" to="/cases">
          All cases
        </Link>
      </div>
      <Banner kind="danger" onClose={() => setError('')}>
        {error}
      </Banner>
      <Banner kind="success" onClose={() => setNotice('')}>
        {notice}
      </Banner>
      {cases.length === 0 ? (
        <p className="muted">No cases to assign yet.</p>
      ) : (
        <div className="table-wrap" role="region" aria-label="Case assignment" tabIndex={0}>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col">Status</th>
                <th scope="col">Assigned to</th>
                {canAssign && <th scope="col">Reassign</th>}
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.id}>
                  <td>
                    <Link to={`/cases/${c.id}`}>{c.name}</Link>
                    <div className="muted">{c.case_number}</div>
                  </td>
                  <td>
                    <Badge kind={c.status} />
                  </td>
                  <td>{c.investigator_name || c.investigator_username}</td>
                  {canAssign && (
                    <td>
                      <div className="assign-row">
                        <select
                          aria-label={`Assign ${c.case_number} to`}
                          value={choice[c.id] || ''}
                          onChange={(e) => setChoice((x) => ({ ...x, [c.id]: e.target.value }))}
                        >
                          <option value="">Select user…</option>
                          {members
                            .filter((m) => m.id !== c.investigator_id)
                            .map((m) => (
                              <option key={m.id} value={m.id}>
                                {m.full_name}
                              </option>
                            ))}
                        </select>
                        <button
                          type="button"
                          className="btn btn-sm"
                          disabled={!choice[c.id] || busyId === c.id}
                          onClick={() => assign(c)}
                        >
                          {busyId === c.id ? 'Assigning…' : 'Assign'}
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {canAssign && members.length <= 1 && (
        <p className="muted" style={{ marginTop: 16 }}>
          Only one account exists. <Link to="/admin/users">Create another account</Link> to assign cases to a colleague.
        </p>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Browser coverage                                                    */
/* ------------------------------------------------------------------ */
export function BrowserCoverage() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    dashboardApi.browserCoverage().then(setData).catch((e) => setError(e.message))
  }, [])

  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">Browser data coverage</div>
        {data && (
          <span className="coverage-count">
            {data.collected_count} of {data.total_known} browser groups collected
          </span>
        )}
      </div>
      <Banner kind="danger">{error}</Banner>
      {!data && !error && <p className="muted">Loading…</p>}
      {data && (
        <>
          <ul className="coverage-list">
            {data.browsers.map((b) => {
              let state = 'Not collected'
              let kind = 'idle'
              if (b.collected) {
                state = 'Collected'
                kind = 'ok'
              } else if (b.installed) {
                state = 'Installed here, not collected'
                kind = 'warn'
              }
              return (
                <li key={b.name} className="coverage-row">
                  <span className="coverage-name">{b.name}</span>
                  <span className="coverage-detail">
                    {b.collected && `${b.files} file${b.files === 1 ? '' : 's'} · ${b.cases} case${b.cases === 1 ? '' : 's'}`}
                    {b.name === 'Other' && !b.collected && !b.installed && 'Unlisted browsers and unidentified Chromium files'}
                    {!b.collected && b.installed && `${b.profiles} profile${b.profiles === 1 ? '' : 's'} found on this computer`}
                  </span>
                  <span className={`chip chip-${kind}`}>{state}</span>
                </li>
              )
            })}
          </ul>
          {data.unidentified_chromium_files > 0 && (
            <p className="muted">
              {data.unidentified_chromium_files} Chromium-format file{data.unidentified_chromium_files === 1 ? '' : 's'} were
              uploaded without a browser name (Chrome, Edge, Brave and Opera share the format), so they are not
              attributed to a specific browser. They appear under Other.
            </p>
          )}
          {data.local_scan_enabled ? (
            data.pending.length > 0 ? (
              <p className="coverage-note coverage-note-warn">
                Still to collect from this computer: <strong>{data.pending.join(', ')}</strong>. Open a case and use
                “Scan this computer” on the upload page.
              </p>
            ) : (
              <p className="coverage-note">Every browser found on this computer has been collected.</p>
            )
          ) : (
            <p className="muted">
              Detecting browsers installed on a computer needs a desktop install with local scanning enabled.
              Otherwise, upload each browser's files manually from a case.
            </p>
          )}
        </>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Deleted-history recovery                                            */
/* ------------------------------------------------------------------ */
export function RecoveryOverview({ children }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    dashboardApi.recoveryOverview().then(setData).catch((e) => setError(e.message))
  }, [])

  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">Recovery overview</div>
        {!children && <Link to="/deleted-recovery">Open recovery</Link>}
      </div>
      <p className="recovery-answer">
        <strong>Can deleted browser history be recovered?</strong> Often partly, yes. A browser keeps history in a
        SQLite database, and deleted rows can stay in the file until they are overwritten. DFS carves them out and labels
        each with where it was found and a confidence level. Nothing is recoverable after a vacuum, once the space is
        reused, or if the browser securely wipes deletions.
      </p>
      <Banner kind="danger">{error}</Banner>
      {data && !data.feature_enabled && (
        <PlanLimitNotice>Deleted-data recovery isn't included on your current plan.</PlanLimitNotice>
      )}
      {data && (
        <>
          {children?.(data)}
          <div className="mini-stats">
            <div>
              <div className="mini-value">{data.total_recovered}</div>
              <div className="mini-label">Recovered records</div>
            </div>
            <div>
              <div className="mini-value">{data.history_recovered}</div>
              <div className="mini-label">Deleted history entries</div>
            </div>
            <div>
              <div className="mini-value">{data.files_not_scanned}</div>
              <div className="mini-label">
                Files not scanned yet{data.eligible_files ? ` (of ${data.eligible_files})` : ''}
              </div>
            </div>
          </div>

          {data.total_recovered > 0 && (
            <p className="muted">
              Confidence — high: {data.by_confidence.high || 0} · medium: {data.by_confidence.medium || 0} · low:{' '}
              {data.by_confidence.low || 0}. Verify low-confidence records before relying on them.
            </p>
          )}

          {data.top_cases.length > 0 && (
            <>
              <div className="subhead">Cases with recovered records</div>
              <ul className="plain-list">
                {data.top_cases.map((c) => (
                  <li key={c.id}>
                    <Link to={`/cases/${c.id}/recovery/deleted`}>{c.name}</Link>
                    <span className="muted"> · {c.case_number} · {c.records} record{c.records === 1 ? '' : 's'}</span>
                  </li>
                ))}
              </ul>
            </>
          )}

          {data.next_to_scan.length > 0 && data.feature_enabled && (
            <>
              <div className="subhead">Ready to scan for deleted data</div>
              <ul className="plain-list">
                {data.next_to_scan.map((e) => (
                  <li key={e.evidence_id}>
                    <Link to={`/cases/${e.case_id}/recovery/deleted`}>{e.filename}</Link>
                    <span className="muted"> · {e.case_number}</span>
                  </li>
                ))}
              </ul>
            </>
          )}

          {data.eligible_files === 0 && (
            <p className="muted">
              Upload a browser History, Cookies or Login database (or Firefox places.sqlite) to a case to run recovery.
            </p>
          )}
        </>
      )}
    </div>
  )
}
