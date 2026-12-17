import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { HEAT_COLORS, riskMeta, routeColor } from '../constants/risk'
import { formatDuration, formatMiles } from '../utils/format'

const BUCKETS = [
  { key: 'low_risk_miles', label: 'Low', color: HEAT_COLORS[1] },
  { key: 'moderate_risk_miles', label: 'Moderate', color: HEAT_COLORS[2] },
  { key: 'high_risk_miles', label: 'High', color: HEAT_COLORS[3] },
  { key: 'severe_risk_miles', label: 'Severe', color: HEAT_COLORS[4] },
  { key: 'no_travel_miles', label: 'No Travel', color: HEAT_COLORS[5] },
]

export default function RouteComparison({ routes, recommendation, activeRouteId, onSelectRoute }) {
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900">Route comparison</h2>
        <p className="text-xs text-slate-500">
          Priority: severe miles → high miles → average risk → travel time
        </p>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {routes.map((route, index) => {
          const analysis = route.analysis || {}
          const meta = riskMeta(analysis.max_risk_level)
          const recommended = recommendation?.recommended_route_id === route.id
          const active = route.id === activeRouteId
          const covered = BUCKETS.reduce((sum, bucket) => sum + (Number(analysis[bucket.key]) || 0), 0)
          return (
            <div
              key={route.id}
              role="button"
              tabIndex={0}
              onClick={() => onSelectRoute(route.id)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  onSelectRoute(route.id)
                }
              }}
              className={`cursor-pointer rounded-2xl border bg-white p-4 text-left shadow-card transition ${
                active ? 'border-indigo-500 ring-1 ring-indigo-500' : 'border-slate-200 hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <span
                    className="inline-block h-1.5 w-6 rounded-full"
                    style={{ backgroundColor: routeColor(index) }}
                  />
                  {route.label}
                </span>
                <span className="flex flex-wrap items-center justify-end gap-1">
                  {recommended && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                      <CheckCircle2 size={11} /> Recommended
                    </span>
                  )}
                  {analysis.has_no_travel && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-semibold text-red-700">
                      <AlertTriangle size={11} /> Unsafe
                    </span>
                  )}
                </span>
              </div>

              <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                <div>
                  <dt className="text-slate-500">Distance</dt>
                  <dd className="font-semibold text-slate-900">
                    {formatMiles(analysis.total_distance_miles)}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Travel time</dt>
                  <dd className="font-semibold text-slate-900">
                    {formatDuration(analysis.total_travel_time_minutes)}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Average risk</dt>
                  <dd className="font-semibold text-slate-900">
                    {analysis.avg_risk_score != null ? Number(analysis.avg_risk_score).toFixed(2) : 'n/a'}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Max risk</dt>
                  <dd>
                    <span
                      className="rounded-full px-2 py-0.5 text-[10px] font-semibold"
                      style={{ backgroundColor: meta.bg, color: meta.text }}
                    >
                      {analysis.max_risk_label || 'Unavailable'}
                    </span>
                  </dd>
                </div>
              </dl>

              <div className="mt-3">
                <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                  {BUCKETS.map((bucket) => {
                    const miles = Number(analysis[bucket.key]) || 0
                    if (miles <= 0 || covered <= 0) return null
                    return (
                      <div
                        key={bucket.key}
                        title={`${bucket.label}: ${miles.toFixed(1)} mi`}
                        style={{ width: `${(miles / covered) * 100}%`, backgroundColor: bucket.color }}
                      />
                    )
                  })}
                </div>
                <ul className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-slate-600">
                  {BUCKETS.map((bucket) => (
                    <li key={bucket.key} className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5">
                        <span
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: bucket.color }}
                        />
                        {bucket.label}
                      </span>
                      <span className="font-medium text-slate-800">
                        {Number(analysis[bucket.key] || 0).toFixed(1)} mi
                      </span>
                    </li>
                  ))}
                </ul>
                {Number(analysis.unavailable_miles) > 0 && (
                  <p className="mt-2 rounded-lg bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-500">
                    {Number(analysis.unavailable_miles).toFixed(1)} mi without forecast data
                  </p>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </section>
  )
}
