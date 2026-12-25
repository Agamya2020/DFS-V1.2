import { useCallback, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { useAuth } from '../api/AuthContext'
import BackButton from './BackButton'
import Nav from './Nav'

// Home-base screens need no Back control.
const NO_BACK_PATHS = new Set(['/', '/dashboard', '/login', '/signup'])

/** Page chrome: header navigation, contextual Back row, routed content. */
export default function AppShell({ children }) {
  const { me } = useAuth()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)

  const toggleMenu = useCallback(() => setMenuOpen((o) => !o), [])
  const closeMenu = useCallback(() => setMenuOpen(false), [])

  useEffect(() => {
    setMenuOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (!menuOpen) return undefined
    const onKey = (e) => e.key === 'Escape' && setMenuOpen(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [menuOpen])

  const showBack = !NO_BACK_PATHS.has(location.pathname)

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <Nav open={menuOpen} onToggle={toggleMenu} onClose={closeMenu} />
      {showBack && (
        <div className="backbar">
          <BackButton fallback={me?.authenticated ? '/dashboard' : '/login'} />
        </div>
      )}
      <main className="main" id="main-content" tabIndex={-1}>
        {children}
      </main>
    </div>
  )
}
