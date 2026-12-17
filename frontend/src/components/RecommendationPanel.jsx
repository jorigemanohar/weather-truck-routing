import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import { riskMeta } from '../constants/risk'
import { formatDuration, formatMiles } from '../utils/format'

function Metric({ label, value, badge }) {
  return (
    <div className="rounded-xl bg-white/80 px-3 py-2">
      <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-sm font-semibold text-slate-900">
        {badge ? (
          <span
            className="inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold"
            style={{ backgroundColor: badge.bg, color: badge.text }}
          >
            {badge.label}
          </span>
        ) : (
          value
        )}
      </dd>
    </div>
  )
}

export default function RecommendationPanel({ recommendation, forecastOffset }) {
  if (!recommendation) return null
  const comparison = recommendation.comparison || []
  const best = comparison.find((item) => item.route_id === recommendation.recommended_route_id)
  const allUnsafe = Boolean(best?.unsafe_no_travel)

  return (
    <section
      className={`rounded-2xl border p-4 shadow-card ${
        allUnsafe ? 'border-red-200 bg-red-50' : 'border-emerald-200 bg-emerald-50'
      }`}
    >
      <div className="flex flex-wrap items-start gap-3">
        <span
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-white ${
            allUnsafe ? 'bg-red-600' : 'bg-emerald-600'
          }`}
        >
          {allUnsafe ? <AlertTriangle size={18} /> : <CheckCircle2 size={18} />}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className={`text-base font-bold ${allUnsafe ? 'text-red-900' : 'text-emerald-900'}`}>
              {allUnsafe
                ? 'No safe route available'
                : `Recommended: ${recommendation.recommended_route_label}`}
            </h2>
            {forecastOffset > 0 && (
              <span className="rounded-full bg-white/70 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                forecast +{forecastOffset}h
              </span>
            )}
            {allUnsafe && (
              <span className="rounded-full bg-red-600 px-2 py-0.5 text-[11px] font-semibold text-white">
                No Travel conditions present
              </span>
            )}
          </div>
          <p
            className={`mt-1 text-sm leading-relaxed ${
              allUnsafe ? 'text-red-800' : 'text-emerald-900/80'
            }`}
          >
            {recommendation.reason}
          </p>
          {best && (
            <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Metric label="Distance" value={formatMiles(best.distance_miles)} />
              <Metric label="Travel time" value={formatDuration(best.travel_time_minutes)} />
              <Metric
                label="Average risk score"
                value={best.avg_risk_score != null ? Number(best.avg_risk_score).toFixed(2) : 'n/a'}
              />
              <Metric
                label="Maximum risk"
                value={best.max_risk_label || 'n/a'}
                badge={best.max_risk_label ? riskMeta(best.max_risk_level) : null}
              />
            </dl>
          )}
        </div>
      </div>

      {comparison.length > 1 && (
        <div className="mt-4 overflow-x-auto rounded-xl border border-white/60 bg-white/70">
          <table className="w-full min-w-[680px] text-left text-xs">
            <thead className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-2">Rank</th>
                <th className="px-3 py-2">Route</th>
                <th className="px-3 py-2 text-right">Severe mi</th>
                <th className="px-3 py-2 text-right">High mi</th>
                <th className="px-3 py-2 text-right">Avg risk</th>
                <th className="px-3 py-2 text-right">Travel time</th>
                <th className="px-3 py-2 text-right">Distance</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/70">
              {comparison.map((item) => (
                <tr key={item.route_id}>
                  <td className="px-3 py-2 font-semibold text-slate-700">#{item.rank}</td>
                  <td className="px-3 py-2 font-semibold text-slate-900">{item.label}</td>
                  <td className="px-3 py-2 text-right text-slate-700">
                    {Number(item.severe_risk_miles || 0).toFixed(1)}
                  </td>
                  <td className="px-3 py-2 text-right text-slate-700">
                    {Number(item.high_risk_miles || 0).toFixed(1)}
                  </td>
                  <td className="px-3 py-2 text-right text-slate-700">
                    {item.avg_risk_score != null ? Number(item.avg_risk_score).toFixed(2) : 'n/a'}
                  </td>
                  <td className="px-3 py-2 text-right text-slate-700">
                    {formatDuration(item.travel_time_minutes)}
                  </td>
                  <td className="px-3 py-2 text-right text-slate-700">
                    {formatMiles(item.distance_miles)}
                  </td>
                  <td className="px-3 py-2">
                    {item.unsafe_no_travel ? (
                      <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-semibold text-red-700">
                        Unsafe — No Travel
                      </span>
                    ) : item.is_recommended ? (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                        Recommended
                      </span>
                    ) : (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                        Alternative
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
