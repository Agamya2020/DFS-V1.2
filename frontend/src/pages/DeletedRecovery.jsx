import { Link } from 'react-router-dom'
import { RecoveryOverview } from '../components/DashboardPanels'
import { fmtTime } from './recovery/common'

function recentFiles(data) {
  if (!data.feature_enabled) return <Link to="/billing">View plans with recovery</Link>
  if (!data.recent_files.length) return <Link to="/cases">Open cases to add evidence</Link>

  return (
    <section>
      <h2>Recent evidence</h2>
      <p className="muted">
        Showing the latest {data.recent_files.length} eligible uploads. Open a file to put it first in its case
        and review activity from the last 7 days. Scans check the whole file.
      </p>
      <div className="table-wrap" role="region" aria-label="Recent evidence" tabIndex={0}>
        <table className="table">
          <thead>
            <tr><th>File</th><th>Case</th><th>Uploaded</th><th>Recovery</th></tr>
          </thead>
          <tbody>
            {data.recent_files.map((file) => (
              <tr key={file.id}>
                <td className="wrap">{file.filename} (#{file.id})</td>
                <td>{file.case_number} ? {file.case_name}</td>
                <td>{fmtTime(file.uploaded_at)}</td>
                <td>
                  <Link className="btn btn-primary btn-sm"
                    to={`/cases/${file.case_id}/recovery/deleted?file=${file.id}&days=7`}>
                    {file.scanned ? 'Review scan' : 'Open recovery'}
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p><Link to="/cases">Browse all cases</Link></p>
    </section>
  )
}

export default function DeletedRecovery() {
  return (
    <div className="page">
      <div className="page-head"><h1>Deleted Data Recovery</h1></div>
      <RecoveryOverview>{recentFiles}</RecoveryOverview>
    </div>
  )
}
