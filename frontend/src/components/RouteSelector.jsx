import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { routeColor } from '../constants/risk'
import { formatDuration, formatMiles } from '../utils/format'

export default function RouteSelector({ routes, activeRouteId, onSelect, recommendation }) {
  return (
    <section id="routes" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card">
      <h2 className="text-sm font-semibold text-slate-900">Route options</h2>
      <p className="mb-3 text-xs text-slate-500">
        Select a route to focus the map, heatmap and checkpoint table
      </p>
      <div className="space-y-2">
        {routes.map((route, index) => {
          const active = route.id === activeRouteId
          const recommended = recommendation?.recommended_route_id === route.id
          const unsafe = route.analysis?.has_no_travel
          const avg = route.analysis?.avg_risk_score
          return (
            <div
              key={route.id}
              role="button"
              tabIndex={0}
              onClick={() => onSelect(route.id)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  onSelect(route.id)
                }
              }}
              className={`cursor-pointer rounded-xl border p-3 transition ${
                active
                  ? 'border-indigo-500 bg-indigo-50/60 ring-1 ring-indigo-500'
                  : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <span
                    className="inline-block h-1.5 w-5 rounded-full"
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
                  {unsafe && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-semibold text-red-700">
                      <AlertTriangle size={11} /> Unsafe
                    </span>
                  )}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {formatMiles(route.distance_miles)} · {formatDuration(route.duration_minutes)} · avg risk{' '}
                {avg != null ? Number(avg).toFixed(2) : 'n/a'}
              </p>
            </div>
          )
        })}
      </div>
    </section>
  )
}
