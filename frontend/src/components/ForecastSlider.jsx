import { useMemo } from 'react'
import { Clock } from 'lucide-react'
import { addHours, formatDateTime } from '../utils/format'

const MAX_OFFSET_HOURS = 48

export default function ForecastSlider({ value, onChange, routes, activeRouteId, departureTimeIso }) {
  const activeRoute = routes.find((route) => route.id === activeRouteId) || routes[0]

  // For each offset, determine whether the active route's checkpoints all have forecast data.
  const availability = useMemo(() => {
    const checkpoints = activeRoute?.checkpoints || []
    const states = []
    for (let hour = 0; hour <= MAX_OFFSET_HOURS; hour += 1) {
      if (!checkpoints.length) {
        states.push('none')
        continue
      }
      let available = 0
      checkpoints.forEach((cp) => {
        const point = cp.series?.points?.[hour]
        if (point && point.available !== false && point.wind_mph != null) available += 1
      })
      states.push(
        available === 0 ? 'none' : available === checkpoints.length ? 'full' : 'partial',
      )
    }
    return states
  }, [activeRoute])

  const offset = Math.max(0, Math.min(MAX_OFFSET_HOURS, Number(value) || 0))
  const selectedTime = addHours(departureTimeIso, offset)
  const selectedState = availability[offset] || 'none'
  const statusCopy =
    selectedState === 'full'
      ? 'Forecast data available for every checkpoint'
      : selectedState === 'partial'
        ? 'Some checkpoints have no forecast data at this offset'
        : 'No forecast data available at this offset'
  const percent = (offset / MAX_OFFSET_HOURS) * 100

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
            <Clock size={16} />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Forecast timeline</h2>
            <p className="text-xs text-slate-500">
              Weather is evaluated at each checkpoint&apos;s arrival time + offset
            </p>
          </div>
        </div>
        <div className="text-right">
          <p className="text-sm font-semibold text-slate-900">
            +{offset}h{' '}
            <span className="font-normal text-slate-500">· {formatDateTime(selectedTime)}</span>
          </p>
          <p
            className={`text-xs ${
              selectedState === 'full'
                ? 'text-emerald-600'
                : selectedState === 'partial'
                  ? 'text-amber-600'
                  : 'text-slate-400'
            }`}
          >
            {statusCopy}
          </p>
        </div>
      </div>

      <div className="mt-4">
        <input
          type="range"
          min="0"
          max={MAX_OFFSET_HOURS}
          step="1"
          value={offset}
          onChange={(event) => onChange(Number(event.target.value))}
          aria-label="Forecast offset in hours"
          className="forecast-range w-full"
          style={{
            background: `linear-gradient(to right, #4f46e5 0%, #4f46e5 ${percent}%, #e2e8f0 ${percent}%, #e2e8f0 100%)`,
          }}
        />

        {/* Availability strip: indigo = full, amber = partial, slate = unavailable */}
        <div className="mt-3 flex gap-[2px]" role="group" aria-label="Forecast availability by hour">
          {availability.map((state, hour) => (
            <button
              key={hour}
              type="button"
              onClick={() => onChange(hour)}
              title={`+${hour}h — ${
                state === 'full' ? 'forecast available' : state === 'partial' ? 'partially available' : 'unavailable'
              }`}
              aria-label={`Forecast offset +${hour} hours`}
              className={`h-2.5 flex-1 rounded-sm transition ${
                state === 'full' ? 'bg-indigo-500' : state === 'partial' ? 'bg-amber-400' : 'bg-slate-200'
              } ${hour === offset ? 'ring-2 ring-indigo-300 ring-offset-1' : 'hover:opacity-80'}`}
            />
          ))}
        </div>
        <div className="mt-1.5 flex justify-between text-[10px] font-medium text-slate-400">
          <span>Departure</span>
          <span>+12h</span>
          <span>+24h</span>
          <span>+36h</span>
          <span>+48h</span>
        </div>
        <p className="mt-2 text-[11px] text-slate-400">
          Reference time shown is departure + offset. The strip marks hours where forecast data is
          unavailable (grey) or missing for some checkpoints (amber).
        </p>
      </div>
    </section>
  )
}
