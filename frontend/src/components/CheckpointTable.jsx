import { DRIVER_LABELS, riskMeta } from '../constants/risk'
import { formatDateTime, formatInchesPerHour, formatMiles, formatSpeed } from '../utils/format'

export default function CheckpointTable({ route, forecastOffset }) {
  if (!route) return null
  const checkpoints = route.checkpoints || []

  return (
    <section id="checkpoints" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card">
      <div className="mb-3">
        <h2 className="text-sm font-semibold text-slate-900">Weather checkpoints — {route.label}</h2>
        <p className="text-xs text-slate-500">
          Forecast evaluated at arrival time{forecastOffset > 0 ? ` + ${forecastOffset}h offset` : ''} ·{' '}
          {checkpoints.length} checkpoints
        </p>
      </div>
      <div className="max-h-[420px] overflow-auto rounded-xl border border-slate-100">
        <table className="w-full min-w-[760px] text-left text-xs">
          <thead className="sticky top-0 z-10 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-3 py-2">#</th>
              <th className="px-3 py-2">Distance</th>
              <th className="px-3 py-2">Est. arrival</th>
              <th className="px-3 py-2">Wind</th>
              <th className="px-3 py-2">Rain</th>
              <th className="px-3 py-2">Snow</th>
              <th className="px-3 py-2">Risk</th>
              <th className="px-3 py-2">Driven by</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {checkpoints.map((cp) => {
              const meta = riskMeta(cp.final_risk)
              const available = Boolean(cp.weather_available)
              return (
                <tr key={cp.index} className="hover:bg-slate-50/70">
                  <td className="px-3 py-2 font-medium text-slate-500">{cp.index}</td>
                  <td className="px-3 py-2 font-medium text-slate-800">
                    {formatMiles(cp.distance_from_origin_miles)}
                  </td>
                  <td className="px-3 py-2 text-slate-600">{formatDateTime(cp.eta_iso)}</td>
                  <td className="px-3 py-2 text-slate-700">
                    {available ? formatSpeed(cp.weather.wind_mph) : '—'}
                  </td>
                  <td className="px-3 py-2 text-slate-700">
                    {available ? formatInchesPerHour(cp.weather.rain_in_hr) : '—'}
                  </td>
                  <td className="px-3 py-2 text-slate-700">
                    {available ? formatInchesPerHour(cp.weather.snow_in_hr) : '—'}
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className="inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-[10px] font-semibold"
                      style={{ backgroundColor: meta.bg, color: meta.text }}
                    >
                      {cp.final_label || meta.label}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-slate-500">
                    {cp.drivers?.length
                      ? cp.drivers.map((driver) => DRIVER_LABELS[driver] || driver).join(', ')
                      : available
                        ? '—'
                        : 'No forecast data'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
