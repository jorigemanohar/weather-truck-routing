// Shared risk palette. Risk levels are numeric for comparison: Low=1 .. No Travel=5.
export const RISK_META = {
  1: { label: 'Low', color: '#16a34a', bg: '#dcfce7', text: '#166534' },
  2: { label: 'Moderate', color: '#eab308', bg: '#fef9c3', text: '#854d0e' },
  3: { label: 'High', color: '#f97316', bg: '#ffedd5', text: '#9a3412' },
  4: { label: 'Severe', color: '#dc2626', bg: '#fee2e2', text: '#991b1b' },
  5: { label: 'No Travel', color: '#7f1d1d', bg: '#fecaca', text: '#7f1d1d' },
  0: { label: 'Unavailable', color: '#94a3b8', bg: '#e2e8f0', text: '#475569' },
}

export const RISK_LEVELS = [1, 2, 3, 4, 5]

// Slightly brighter variants used for the translucent heatmap circles.
export const HEAT_COLORS = {
  1: '#22c55e',
  2: '#facc15',
  3: '#f97316',
  4: '#ef4444',
  5: '#7f1d1d',
}

export function riskMeta(level) {
  return RISK_META[level] || RISK_META[0]
}

export const DRIVER_LABELS = {
  wind: 'Wind',
  rain: 'Rain',
  snow: 'Snow',
  load: 'Load rule',
}

export const ROUTE_COLORS = ['#2563eb', '#9333ea', '#0d9488']

export function routeColor(index) {
  return ROUTE_COLORS[index % ROUTE_COLORS.length]
}
