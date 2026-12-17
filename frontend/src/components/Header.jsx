import { Truck } from 'lucide-react'

const TONES = {
  neutral: { pill: 'border-slate-200 bg-slate-50 text-slate-600', dot: 'bg-slate-400' },
  good: { pill: 'border-emerald-200 bg-emerald-50 text-emerald-700', dot: 'bg-emerald-500' },
  warn: { pill: 'border-amber-200 bg-amber-50 text-amber-700', dot: 'bg-amber-500' },
  danger: { pill: 'border-red-200 bg-red-50 text-red-700', dot: 'bg-red-500' },
}

export default function Header({ status }) {
  const tone = TONES[status?.tone] || TONES.neutral
  return (
    <header className="sticky top-0 z-[1200] border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-[1600px] items-center justify-between gap-4 px-4 py-3 lg:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
            <Truck size={22} />
          </div>
          <div className="leading-tight">
            <p className="text-base font-bold text-slate-900">WeatherRoute</p>
            <p className="text-xs text-slate-500">Weather-aware truck routing</p>
          </div>
        </div>

        <nav className="hidden items-center gap-1 text-sm font-medium text-slate-600 md:flex">
          <a href="#planner" className="rounded-lg px-3 py-1.5 transition hover:bg-slate-100 hover:text-slate-900">
            Trip Planner
          </a>
          <a href="#routes" className="rounded-lg px-3 py-1.5 transition hover:bg-slate-100 hover:text-slate-900">
            Route Options
          </a>
          <a href="#checkpoints" className="rounded-lg px-3 py-1.5 transition hover:bg-slate-100 hover:text-slate-900">
            Checkpoints
          </a>
        </nav>

        <div
          className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold ${tone.pill}`}
          role="status"
          aria-live="polite"
        >
          <span className={`h-2 w-2 rounded-full ${tone.dot}`} />
          <span className="max-w-[200px] truncate sm:max-w-none">{status?.label || 'No trip planned'}</span>
        </div>
      </div>
    </header>
  )
}
