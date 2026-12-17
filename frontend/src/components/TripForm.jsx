import { useMemo, useState } from 'react'
import {
  AlertCircle,
  CalendarDays,
  Clock,
  Loader2,
  MapPin,
  Navigation,
  Package,
  Route as RouteIcon,
} from 'lucide-react'

function defaultDeparture() {
  const pad = (n) => String(n).padStart(2, '0')
  const nextHour = new Date(Date.now() + 60 * 60 * 1000)
  return {
    date: `${nextHour.getFullYear()}-${pad(nextHour.getMonth() + 1)}-${pad(nextHour.getDate())}`,
    time: `${pad(nextHour.getHours())}:00`,
  }
}

const inputClass =
  'w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'
const labelClass = 'mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500'

function FieldError({ message }) {
  if (!message) return null
  return (
    <p className="mt-1 flex items-center gap-1 text-xs font-medium text-red-600">
      <AlertCircle size={12} /> {message}
    </p>
  )
}

export default function TripForm({ onSubmit, loading }) {
  const defaults = useMemo(defaultDeparture, [])
  const [origin, setOrigin] = useState('')
  const [destination, setDestination] = useState('')
  const [departureDate, setDepartureDate] = useState(defaults.date)
  const [departureTime, setDepartureTime] = useState(defaults.time)
  const [truckLoadLb, setTruckLoadLb] = useState('40000')
  const [intervalMiles, setIntervalMiles] = useState('25')
  const [errors, setErrors] = useState({})

  function validate() {
    const next = {}
    if (origin.trim().length < 2) {
      next.origin = 'Enter a starting city, address, or lat,lon.'
    }
    if (destination.trim().length < 2) {
      next.destination = 'Enter a destination city, address, or lat,lon.'
    } else if (origin.trim() && origin.trim().toLowerCase() === destination.trim().toLowerCase()) {
      next.destination = 'Destination must differ from the origin.'
    }
    const weight = Number(truckLoadLb)
    if (truckLoadLb === '' || !Number.isFinite(weight) || weight <= 0) {
      next.truckLoadLb = 'Enter a valid load weight in pounds.'
    } else if (weight > 200000) {
      next.truckLoadLb = 'Load weight cannot exceed 200,000 lb.'
    }
    if (!departureDate) {
      next.departureTime = 'Select a departure date.'
    } else if (!departureTime) {
      next.departureTime = 'Select a departure time.'
    } else {
      const departure = new Date(`${departureDate}T${departureTime}`)
      if (Number.isNaN(departure.getTime())) {
        next.departureTime = 'Enter a valid departure date and time.'
      } else if (departure.getTime() < Date.now() - 5 * 60 * 1000) {
        next.departureTime = 'Departure must be in the future — forecasts are not available for past times.'
      } else if (departure.getTime() > Date.now() + 15 * 24 * 3600 * 1000) {
        next.departureTime = 'Forecasts are only available up to 16 days ahead.'
      }
    }
    return next
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (loading) return
    const nextErrors = validate()
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return
    const departure = new Date(`${departureDate}T${departureTime}`)
    await onSubmit({
      origin: origin.trim(),
      destination: destination.trim(),
      departure_datetime: departure.toISOString(),
      truck_load_lb: Number(truckLoadLb),
      checkpoint_interval_miles: Number(intervalMiles),
    })
  }

  return (
    <section id="planner" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
      <div className="mb-4">
        <h2 className="text-base font-bold text-slate-900">Plan a trip</h2>
        <p className="text-xs text-slate-500">Compare three routes by weather risk and truck load.</p>
      </div>

      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <div>
          <label htmlFor="origin" className={labelClass}>
            <MapPin size={13} /> Origin
          </label>
          <input
            id="origin"
            type="text"
            value={origin}
            onChange={(event) => setOrigin(event.target.value)}
            placeholder="e.g. Chicago, IL or 41.8781,-87.6298"
            className={inputClass}
            autoComplete="off"
          />
          <FieldError message={errors.origin} />
        </div>

        <div>
          <label htmlFor="destination" className={labelClass}>
            <Navigation size={13} /> Destination
          </label>
          <input
            id="destination"
            type="text"
            value={destination}
            onChange={(event) => setDestination(event.target.value)}
            placeholder="e.g. Denver, CO"
            className={inputClass}
            autoComplete="off"
          />
          <FieldError message={errors.destination} />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="departure-date" className={labelClass}>
              <CalendarDays size={13} /> Departure date
            </label>
            <input
              id="departure-date"
              type="date"
              value={departureDate}
              onChange={(event) => setDepartureDate(event.target.value)}
              className={inputClass}
            />
          </div>
          <div>
            <label htmlFor="departure-time" className={labelClass}>
              <Clock size={13} /> Departure time
            </label>
            <input
              id="departure-time"
              type="time"
              value={departureTime}
              onChange={(event) => setDepartureTime(event.target.value)}
              className={inputClass}
            />
          </div>
        </div>
        <FieldError message={errors.departureTime} />

        <div>
          <label htmlFor="truck-load" className={labelClass}>
            <Package size={13} /> Truck load weight (lb)
          </label>
          <input
            id="truck-load"
            type="number"
            min="1"
            max="200000"
            step="500"
            value={truckLoadLb}
            onChange={(event) => setTruckLoadLb(event.target.value)}
            className={inputClass}
          />
          <FieldError message={errors.truckLoadLb} />
          <p className="mt-1 text-[11px] leading-snug text-slate-400">
            Load rules: wind 45–54 mph + load &gt; 30,000 lb → No Travel; wind 35–44 mph + load &gt; 40,000 lb
            → Severe.
          </p>
        </div>

        <div>
          <span className={labelClass}>
            <RouteIcon size={13} /> Weather checkpoint interval
          </span>
          <div className="grid grid-cols-3 gap-2" role="group" aria-label="Checkpoint interval">
            {[10, 25, 50].map((miles) => {
              const selected = String(miles) === intervalMiles
              return (
                <button
                  key={miles}
                  type="button"
                  onClick={() => setIntervalMiles(String(miles))}
                  aria-pressed={selected}
                  className={`rounded-xl border px-3 py-2 text-sm font-semibold transition ${
                    selected
                      ? 'border-indigo-600 bg-indigo-50 text-indigo-700 ring-1 ring-indigo-600'
                      : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  {miles} miles
                </button>
              )
            })}
          </div>
        </div>

        <button
          type="submit"
          disabled={loading}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-300 disabled:cursor-not-allowed disabled:opacity-70"
        >
          {loading ? (
            <>
              <Loader2 size={16} className="animate-spin" /> Planning trip…
            </>
          ) : (
            <>Analyze routes</>
          )}
        </button>
      </form>
    </section>
  )
}
