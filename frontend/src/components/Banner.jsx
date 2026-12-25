import Icon from './Icon'

const ICONS = { danger: 'danger', success: 'success', info: 'info', warning: 'warning' }
const TITLES = { danger: 'Error', success: 'Success', info: 'Notice', warning: 'Warning' }

// Icon + visually-hidden label so the severity is never conveyed by colour alone.
export default function Banner({ kind = 'info', children, onClose }) {
  if (!children) return null
  return (
    <div className={`banner banner-${kind}`} role={kind === 'danger' ? 'alert' : 'status'}>
      <Icon name={ICONS[kind] || 'info'} size={18} className="banner-icon" />
      <span className="banner-text">
        <span className="sr-only">{TITLES[kind] || 'Notice'}: </span>
        {children}
      </span>
      {onClose && (
        <button type="button" className="banner-close" onClick={onClose} aria-label="Dismiss">
          <Icon name="close" size={16} />
        </button>
      )}
    </div>
  )
}
