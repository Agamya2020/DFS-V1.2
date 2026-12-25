// The suite has a single role. Older databases may still hold legacy values
// (examiner / viewer); show those plainly rather than hiding them.
export function roleLabel(role) {
  if (!role || role === 'admin') return 'Administrator'
  return role.charAt(0).toUpperCase() + role.slice(1)
}
