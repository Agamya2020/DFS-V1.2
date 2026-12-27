export function roleLabel(role) {
  if (!role || role === 'admin') return 'Administrator'
  return role.charAt(0).toUpperCase() + role.slice(1)
}
