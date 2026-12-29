import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { recoveryApi } from '../api/client'
import './BrowserRecovery.css'

const labels = ['Deleted candidates', 'Other history', 'Logs', 'Cache', 'Missing files']
const date = value => value ? new Date(value).toLocaleString() : '-'

function saveInventory({ profile, scanned, files, case: caseId }) {
  const blob = new Blob([JSON.stringify({ profile, scanned, files, case: caseId })], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = 'DFS-case-' + caseId + '-' + Date.now() + '.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 30000)
}

function Results({ report }) {
  const [tab, setTab] = useState(0)
  const [page, setPage] = useState(0)
  const [query, setQuery] = useState('')
  const [prior, setPrior] = useState(null)
  const [error, setError] = useState('')
  const current = new Set(report.files.map(f => f.name))
  const groups = [
    report.history.filter(r => r.status === 'deleted'),
    report.history.filter(r => r.status !== 'deleted'),
    report.files.filter(f => f.kind === 'Log'),
    report.files.filter(f => f.kind === 'Cache'),
    prior ? prior.files.filter(f => !current.has(f.name)) : [],
  ]
  const list = groups[tab].filter(r => [r.url, r.title, r.name, r.source, r.status].join(' ').toLowerCase().includes(query.toLowerCase()))
  const records = list.slice(page * 50, page * 50 + 50)
  function select(index) {
    setTab(index)
    setPage(0)
    setQuery('')
  }
  async function compare(event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    setError('')
    try {
      if (file.size > 8000000) throw Error()
      const old = JSON.parse(await file.text())
      if (old.case !== report.case || old.profile !== report.profile ||
          !(Date.parse(old.scanned) < Date.parse(report.scanned)) ||
          !Array.isArray(old.files) || old.files.length > 20000 ||
          !old.files.every(f => typeof f.name === 'string' && ['Log', 'Cache'].includes(f.kind)
            && Number.isFinite(f.size) && typeof f.modified === 'string')) throw Error()
      setPrior(old)
      select(4)
    } catch {
      setError('Choose an earlier DFS inventory from this case and profile on the same computer.')
    }
  }
  return <section className="card">
    <h2>{report.profile}</h2>
    <p className="page-sub">Scanned {date(report.scanned)}. Results stay on this page until you leave or rescan.</p>
    {report.warnings.map((w, i) => <p className="br-warning" key={i}>{w}</p>)}
    <div className="br-actions">
      <button className="btn btn-sm" onClick={() => saveInventory(report)}>Save file inventory</button>
      <label>Compare earlier inventory <input type="file" accept=".json" onChange={compare} /></label>
    </div>
    <p className="page-hint">The inventory saves file names, sizes and timestamps only. Compare it after another scan to find missing files.</p>
    {error && <p role="alert">{error}</p>}
    <div className="br-actions">
      {labels.map((label, i) => <button key={label} aria-pressed={tab === i}
        className={'btn btn-sm' + (tab === i ? ' btn-primary' : '')}
        onClick={() => select(i)}>{label} ({groups[i].length})</button>)}
    </div>
    <p className="page-sub">{[
      'Possible deleted visits from History and its transaction log. Check source and confidence before drawing conclusions.',
      'Older versions and log-only rows are distinct from deleted visits.',
      'These log files still exist. Recovered history from the transaction log appears in the history tabs.',
      'These cache files still exist. The scan does not open cached pages or extract their contents.',
      prior ? 'Present on ' + date(prior.scanned) + ' but absent from this scan. Rotation, eviction or an incomplete scan can also explain a missing file.' : 'Load an earlier inventory to compare.',
    ][tab]}</p>
    <div className="toolbar">
      <input type="search" aria-label="Search results" placeholder="Filter results" value={query}
        onChange={e => { setQuery(e.target.value); setPage(0) }} />
      <span>{list.length.toLocaleString()} results</span>
    </div>
    {records.length > 0 && <div className="table-wrap"><table className="table">
      <thead><tr>{(tab < 2 ? ['Visit time', 'Page', 'Source', 'Status', 'Confidence'] : ['Modified', 'File', 'Type', 'Bytes'])
        .map(h => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{records.map((r, i) => <tr key={i}>{tab < 2 ? <>
        <td>{date(r.time)}</td><td className="br-value">{r.title}<div>{r.url}</div></td>
        <td>{r.source}</td><td>{r.status.replaceAll('_', ' ')}</td><td>{r.confidence}</td>
      </> : <>
        <td>{date(r.modified)}</td><td className="br-value">{r.name}</td>
        <td>{r.kind}</td><td>{r.size.toLocaleString()}</td>
      </>}</tr>)}</tbody>
    </table></div>}
    {list.length > 50 && <div className="br-actions">
      <button className="btn btn-sm" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
      Page {page + 1} of {Math.ceil(list.length / 50)}
      <button className="btn btn-sm" disabled={(page + 1) * 50 >= list.length} onClick={() => setPage(page + 1)}>Next</button>
    </div>}
  </section>
}

export default function BrowserRecovery() {
  const { id } = useParams()
  return <Scan key={id} id={id} />
}

function Scan({ id }) {
  const [profiles, setProfiles] = useState(null)
  const [profile, setProfile] = useState('')
  const [preserve, setPreserve] = useState(false)
  const [authorized, setAuthorized] = useState(false)
  const [busy, setBusy] = useState('')
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  async function run(action) {
    setBusy(action)
    setError('')
    setReport(null)
    try {
      const data = await recoveryApi.browser(id, { action, profile, authorized, preserve })
      if (action === 'profiles') {
        setProfiles(data.profiles)
        setProfile('')
        setAuthorized(false)
      } else setReport(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }
  return <div className="page br-page">
    <Link to={'/cases/' + id}>Back to case {id}</Link>
    <div className="page-head">
      <h1>Browser recovery</h1>
      <p className="page-sub">Scan a local Google Chrome or Microsoft Edge profile on this computer.</p>
    </div>
    <section className="card">
      <h2>Connect a profile</h2>
      <p className="page-sub">DFS examines a temporary copy of History and its transaction log, plus log and cache file metadata. It cannot restore overwritten data or deleted file contents.</p>
      <div className="br-actions">
        <button className="btn" disabled={!!busy} onClick={() => run('profiles')}>{profiles ? 'Refresh profiles' : 'Find local profiles'}</button>
        {!!profiles?.length && <select aria-label="Browser profile" disabled={!!busy} value={profile}
          onChange={e => { setProfile(e.target.value); setPreserve(false); setAuthorized(false); setReport(null); setError('') }}>
          <option value="">Select a browser profile</option>
          {profiles.map(p => <option key={p}>{p}</option>)}
        </select>}
      </div>
      {profiles?.length === 0 && <p>No Chrome or Edge profiles found in the default locations.</p>}
      {profile && <div className="br-actions">
        <label><input type="checkbox" disabled={!!busy} checked={preserve} onChange={e => setPreserve(e.target.checked)} /> Save a separate History copy and its recovery results as case evidence</label>
        <label><input type="checkbox" checked={authorized} disabled={!!busy} onChange={e => setAuthorized(e.target.checked)} /> I have permission to examine this profile.</label>
        <button className="btn btn-primary" disabled={!authorized || !!busy} onClick={() => run('scan')}>Scan profile</button>
      </div>}
      {busy && <p role="status">{busy === 'scan' ? 'Scanning history, logs and cache files...' : 'Finding profiles...'}</p>}
      {error && <p role="alert">{error}</p>}
    </section>
    {report && <Results report={report} />}
  </div>
}
