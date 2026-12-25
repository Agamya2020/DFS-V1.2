import { useEffect, useState } from 'react'
import { accountsApi } from '../api/client'
import Banner from '../components/Banner'
import { roleLabel } from '../components/roleLabel'
import { fmtDate } from '../utils/format'

const empty = { username: '', email: '', first_name: '', last_name: '', badge_id: '', password1: '', password2: '' }

/** Administrator-only: list the organization's accounts and create new ones. */
export default function Accounts() {
  const [members, setMembers] = useState(null)
  const [form, setForm] = useState(empty)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)

  const mismatch = form.password2.length > 0 && form.password1 !== form.password2

  async function load() {
    try {
      const r = await accountsApi.members()
      setMembers(r.results)
    } catch (err) {
      setError(err.message)
      setMembers([])
    }
  }

  useEffect(() => {
    load()
  }, [])

  function set(field, value) {
    setForm((f) => ({ ...f, [field]: value }))
  }

  async function onSubmit(e) {
    e.preventDefault()
    setError('')
    setNotice('')
    setBusy(true)
    try {
      const created = await accountsApi.createMember(form)
      setNotice(`Account "${created.username}" created. Share the username and password with them securely.`)
      setForm(empty)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <h1>Accounts</h1>
        <p className="page-sub">
          Create accounts for people in your organization. Every account is an Administrator, and only
          administrators can create accounts.
        </p>
      </div>

      <Banner kind="danger" onClose={() => setError('')}>
        {error}
      </Banner>
      <Banner kind="success" onClose={() => setNotice('')}>
        {notice}
      </Banner>

      <div className="accounts-grid">
        <div className="card">
          <div className="card-title">Create account</div>
          <form onSubmit={onSubmit}>
            <div className="field-row">
              <div className="field">
                <label htmlFor="f-username">Username</label>
                <input id="f-username" value={form.username} onChange={(e) => set('username', e.target.value)} autoComplete="off" required />
              </div>
              <div className="field">
                <label htmlFor="f-email">Email</label>
                <input id="f-email" type="email" value={form.email} onChange={(e) => set('email', e.target.value)} required />
              </div>
            </div>
            <div className="field-row">
              <div className="field">
                <label htmlFor="f-first-name">First name</label>
                <input id="f-first-name" value={form.first_name} onChange={(e) => set('first_name', e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="f-last-name">Last name</label>
                <input id="f-last-name" value={form.last_name} onChange={(e) => set('last_name', e.target.value)} />
              </div>
            </div>
            <div className="field">
              <label htmlFor="f-badge-id">Badge / employee ID</label>
              <input id="f-badge-id" value={form.badge_id} onChange={(e) => set('badge_id', e.target.value)} />
            </div>
            <div className="field-row">
              <div className="field">
                <label htmlFor="f-password">Temporary password</label>
                <input id="f-password" type="password" value={form.password1} onChange={(e) => set('password1', e.target.value)} autoComplete="new-password" required />
              </div>
              <div className="field">
                <label htmlFor="f-confirm-password">Confirm password</label>
                <input
                  id="f-confirm-password"
                  type="password"
                  value={form.password2}
                  onChange={(e) => set('password2', e.target.value)}
                  autoComplete="new-password"
                  aria-invalid={mismatch}
                  aria-describedby={mismatch ? 'pw-mismatch' : undefined}
                  required
                />
                {mismatch && (
                  <span id="pw-mismatch" className="field-error" role="alert">
                    ✕ Passwords don't match yet.
                  </span>
                )}
              </div>
            </div>
            <div className="field-hint">Role: Administrator. The new user can change their password from Profile.</div>
            <div className="form-actions">
              <button className="btn btn-primary" type="submit" disabled={busy || mismatch}>
                {busy ? 'Creating…' : 'Create account'}
              </button>
            </div>
          </form>
        </div>

        <div className="card">
          <div className="card-title">Accounts in your organization</div>
          {members === null ? (
            <p className="muted">Loading…</p>
          ) : (
            <div className="table-wrap" role="region" aria-label="Organization accounts" tabIndex={0}>
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Username</th>
                    <th scope="col">Role</th>
                    <th scope="col">Created</th>
                  </tr>
                </thead>
                <tbody>
                  {members.map((m) => (
                    <tr key={m.id}>
                      <td>{m.full_name}</td>
                      <td>{m.username}</td>
                      <td>
                        <span className="role-pill">{roleLabel(m.role)}</span>
                        {m.is_org_owner && <span className="muted"> · owner</span>}
                      </td>
                      <td className="nowrap">{fmtDate(m.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
