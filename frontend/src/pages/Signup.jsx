
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { accountsApi } from '../api/client'
import { useAuth } from '../api/AuthContext'
import Banner from '../components/Banner'
import agamyaLogo from '../assets/agamya-logo.jpg'

const initialForm = {
  username: '',
  email: '',
  first_name: '',
  last_name: '',
  organization: '',
  badge_id: '',
  password1: '',
  password2: '',
}

export default function Signup() {
  const navigate = useNavigate()
  const { refresh } = useAuth()

  const [form, setForm] = useState(initialForm)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const mismatch =
    form.password2.length > 0 &&
    form.password1 !== form.password2

  function set(field, value) {
    setForm((f) => ({ ...f, [field]: value }))
  }

  async function onSubmit(e) {
    e.preventDefault()

    if (mismatch) {
      setError('Passwords do not match.')
      return
    }

    setError('')
    setBusy(true)

    try {
      await accountsApi.signup(form)
      await refresh()
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page page-auth">
      <div className="page-head">
        <h1>First-time setup</h1>

        <p className="page-sub">
          Create the first administrator for this installation.
          Once an account exists, sign-up closes and administrators
          add everyone else from the Accounts page.
        </p>
      </div>

      <div className="auth-card">
        <img
          src={agamyaLogo}
          alt="Agamya Cyber Tech"
          className="auth-logo"
        />

        <Banner
          kind="danger"
          onClose={() => setError('')}
        >
          {error}
        </Banner>

        <form onSubmit={onSubmit}>
          <div className="field-row">
            <div className="field">
              <label htmlFor="f-username">Username</label>
              <input
                id="f-username"
                value={form.username}
                onChange={(e) => set('username', e.target.value)}
                autoComplete="username"
                required
              />
            </div>

            <div className="field">
              <label htmlFor="f-email">Email</label>
              <input
                id="f-email"
                type="email"
                value={form.email}
                onChange={(e) => set('email', e.target.value)}
                autoComplete="email"
                required
              />
            </div>
          </div>

          <div className="field-row">
            <div className="field">
              <label htmlFor="f-first-name">First name</label>
              <input
                id="f-first-name"
                value={form.first_name}
                onChange={(e) => set('first_name', e.target.value)}
                autoComplete="given-name"
              />
            </div>

            <div className="field">
              <label htmlFor="f-last-name">Last name</label>
              <input
                id="f-last-name"
                value={form.last_name}
                onChange={(e) => set('last_name', e.target.value)}
                autoComplete="family-name"
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="f-organization-company-name">
              Organization / company name
            </label>
            <input
              id="f-organization-company-name"
              value={form.organization}
              onChange={(e) => set('organization', e.target.value)}
              required
            />
          </div>

          <div className="field-row">
            <div className="field">
              <label htmlFor="f-examiner-badge-id">
                Examiner / Badge ID
              </label>
              <input
                id="f-examiner-badge-id"
                value={form.badge_id}
                onChange={(e) => set('badge_id', e.target.value)}
              />
            </div>
          </div>

          <div className="field-row">
            <div className="field">
              <label htmlFor="f-password">Password</label>
              <input
                id="f-password"
                type="password"
                value={form.password1}
                onChange={(e) => set('password1', e.target.value)}
                autoComplete="new-password"
                required
              />
            </div>

            <div className="field">
              <label htmlFor="f-confirm-password">
                Confirm password
              </label>
              <input
                id="f-confirm-password"
                type="password"
                value={form.password2}
                onChange={(e) => set('password2', e.target.value)}
                autoComplete="new-password"
                aria-invalid={mismatch}
                aria-describedby={
                  mismatch ? 'pw-mismatch' : undefined
                }
                required
              />

              {mismatch && (
                <span
                  id="pw-mismatch"
                  className="field-error"
                  role="alert"
                >
                  ✕ Passwords don't match yet.
                </span>
              )}
            </div>
          </div>

          {/* Compact, centered administrator button */}
          <div
            style={{
              display: 'flex',
              justifyContent: 'center',
              marginTop: '16px',
            }}
          >
            <button
              className="btn btn-primary btn-sm"
              disabled={busy || mismatch}
              type="submit"
            >
              {busy
                ? 'Creating administrator…'
                : 'Create administrator'}
            </button>
          </div>
        </form>

        <div className="auth-foot">
          Already have an account?{' '}
          <Link to="/login">Log in</Link>
        </div>
      </div>
    </div>
  )
}
