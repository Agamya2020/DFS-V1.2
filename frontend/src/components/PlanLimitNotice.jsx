import { Link } from 'react-router-dom'
import Icon from './Icon'

export default function PlanLimitNotice({ children }) {
  if (!children) return null
  return (
    <div className="locked-note">
      <Icon name="lock" size={16} className="locked-note-icon" />
      <span className="locked-note-text">{children}</span>
      <Link to="/pricing">Upgrade plan →</Link>
    </div>
  )
}
