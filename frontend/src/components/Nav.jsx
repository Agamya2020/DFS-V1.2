import { NavLink, Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../api/AuthContext'
import { accountsApi } from '../api/client'
import agamyaLogo from '../assets/agamya-logo.jpg'
import ThemeToggle from './ThemeToggle'
import { roleLabel } from './roleLabel'

/**
 * Top header navigation. Same links and visibility rules as before:
 * authenticated-only items, Accounts for administrators, Manage Plans for
 * superusers, and a compact Sign in for anonymous visitors.
 * `open` / `onClose` drive the collapsible menu on small screens.
 */
export default function Nav({ open, onToggle, onClose }) {
  const { me, loading, refresh } = useAuth()
  const navigate = useNavigate()
  const authed = !!me?.authenticated

  async function onLogout() {
    try {
      await accountsApi.logout()
    } finally {
      await refresh()
      onClose()
      navigate('/login')
    }
  }

  const link = (to, label, end = false) => (
    <NavLink to={to} end={end} className="nav-link" onClick={onClose}>
      {label}
    </NavLink>
  )

  return (
    <header className="site-header">
      <div className="site-header-inner">
        <Link to={authed ? '/dashboard' : '/login'} className="brand" onClick={onClose}>
          <span className="brand-logo-wrap">
            <img src={agamyaLogo} alt="Agamya Cyber Tech" className="brand-logo" />
          </span>
          <span className="brand-text">
            <span className="brand-mark">Digital Forensics Suite</span>
            <span className="brand-name">Agamya Cyber Tech</span>
          </span>
        </Link>
        <span className="header-divider" aria-hidden="true" />

        <button
          type="button"
          className="menu-toggle"
          onClick={onToggle}
          aria-expanded={open}
          aria-controls="site-menu"
        >
          {open ? 'Close' : 'Menu'}
        </button>

        <div id="site-menu" className={`site-menu ${open ? 'is-open' : ''}`}>
          <nav className="site-nav" aria-label="Main navigation">
            {authed && link('/dashboard', 'Dashboard', true)}
            {authed && link('/cases', 'Cases')}
            {authed && link('/deleted-recovery', 'Deleted Data Recovery')}
            {authed && link('/audit', 'Audit Log')}
            {/* {!authed && link('/pricing', 'Pricing') } */}
            {authed && link('/billing', 'My Subscription')}
            {authed && link('/profile', 'Profile')}
            {authed && me?.is_admin && link('/admin/users', 'Accounts')}
            {me?.is_superuser && link('/admin/plans', 'Manage Plans')}
          </nav>

          <div className="header-account">
            <ThemeToggle />
            {loading ? (
              <span className="muted">Loading…</span>
            ) : authed ? (
              <>
                {me.organization?.plan && (
                  <Link
                    to="/billing"
                    className="plan-chip"
                    onClick={onClose}
                    title="View subscription"
                  >
                    <span className="plan-chip-label">Plan</span>
                    <span className="plan-chip-name">{me.organization.plan.name}</span>
                  </Link>
                )}
                <span className="user-chip">
                  <span className="user-name">{me.username}</span>
                  {me.role && <span className="role-pill">{roleLabel(me.role)}</span>}
                </span>
                <button type="button" className="btn btn-sm" onClick={onLogout}>
                  Log out
                </button>
              </>
            ) : (
              <NavLink className="btn btn-primary btn-sm" to="/login" onClick={onClose}>
                Sign in
              </NavLink>
            )}
          </div>
        </div>
      </div>
    </header>
  )
}
