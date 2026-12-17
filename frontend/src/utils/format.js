export function formatDuration(minutes) {
  const total = Math.round(Number(minutes) || 0)
  const hours = Math.floor(total / 60)
  const mins = total % 60
  return hours > 0 ? `${hours}h ${String(mins).padStart(2, '0')}m` : `${mins}m`
}

export function formatMiles(miles) {
  const value = Number(miles)
  if (!Number.isFinite(value)) return '—'
  return `${value.toFixed(1)} mi`
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatSpeed(value) {
  if (value == null) return '—'
  return `${Number(value).toFixed(1)} mph`
}

export function formatInchesPerHour(value) {
  if (value == null) return '—'
  return `${Number(value).toFixed(3)} in/hr`
}

export function addHours(iso, hours) {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return new Date(date.getTime() + Number(hours || 0) * 3600 * 1000)
}
