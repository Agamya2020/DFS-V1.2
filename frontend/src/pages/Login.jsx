import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { accountsApi } from '../api/client'
import { useAuth } from '../api/AuthContext'
import Banner from '../components/Banner'
import agamyaLogo from '../assets/agamya-logo.jpg'

/**
 * Landing page for signed-out visitors: product summary + compact sign-in,
 * with a support section underneath (how to sign in, getting an account,
 * contacting an administrator).
 */
export default function Login() {
  const navigate = useNavigate()
  const { refresh } = useAuth()
  const [params] = useSearchParams()
  const next = params.get('next') || '/dashboard'

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function onSubmit(e) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await accountsApi.login(username, password)
      await refresh()
      navigate(next, { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page landing">
      <section className="landing-hero">
        <div className="landing-intro">
          <img src={agamyaLogo} alt="Agamya Cyber Tech" className="landing-logo" />
          <h1>DFS — Digital Forensics Suite</h1>
          <p className="page-sub">
            Case management and browser forensics for investigators: collect browser history, saved logins, cookies
            and downloads, recover deleted records, review DNS data, and keep a full audit trail for every case.
          </p>
          <ul className="landing-points">
            <li>Evidence is hashed, type-detected and parsed on upload</li>
            <li>Deleted-history recovery with a confidence level on every record</li>
            <li>Chain-of-custody PDF reports and a complete audit log</li>
          </ul>
        </div>

        <div className="auth-card landing-login">
          <h2>Sign in</h2>
          <Banner kind="danger" onClose={() => setError('')}>
            {error}
          </Banner>
          <form onSubmit={onSubmit}>
            <div className="field">
              <label htmlFor="f-username">Username</label>
              <input
                id="f-username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoFocus
                required
              />
            </div>
            <div className="field">
              <label htmlFor="f-password">Password</label>
              <input
                id="f-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
              />
            </div>
            <button className="btn btn-primary" disabled={busy} type="submit">
              {busy ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
          <p className="auth-foot">
            Accounts are created by an administrator. Need access? See <a href="#support">Support</a> below.
          </p>
        </div>
      </section>

      <section id="support" className="support" aria-labelledby="support-title">
        <h2 id="support-title">Support</h2>
        <div className="support-grid">
          <div className="support-block">
            <h3>How to sign in</h3>
            <ol>
              <li>Enter the username and password your administrator gave you.</li>
              <li>Select <strong>Sign in</strong>. You will land on your dashboard.</li>
              <li>After your first sign-in, change your password from <strong>Profile</strong>.</li>
            </ol>
          </div>
          <div className="support-block">
            <h3>Need an account?</h3>
            <p>
              Public sign-up is closed. Only an administrator can create accounts, from <strong>Accounts</strong> after
              signing in. Ask the administrator of your organization to set one up for you.
            </p>
          </div>
          <div className="support-block">
            <h3>Contact your administrator</h3>
            <p>
              For a forgotten password, a locked-out account or access to a case, contact the administrator of your
              organization — the person who set up your DFS workspace.
            </p>
          </div>
          <div className="support-block">
            <h3>Setting up a new installation?</h3>
            <p>
              On a fresh install with no accounts yet, <Link to="/signup">create the first administrator</Link>. This
              option closes as soon as an account exists.
            </p>
          </div>
        </div>
      </section>
    </div>
  )
}
