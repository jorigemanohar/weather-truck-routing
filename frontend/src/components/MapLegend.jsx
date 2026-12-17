import { HEAT_COLORS, RISK_LEVELS, riskMeta } from '../constants/risk'

export default function MapLegend({ routeLabels = [] }) {
  return (
    <div className="pointer-events-none absolute bottom-4 left-4 z-[700] w-56 rounded-xl border border-slate-200 bg-white/95 p-3 text-xs shadow-lg backdrop-blur">
      <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Risk levels</p>
      <ul className="space-y-1.5">
        {RISK_LEVELS.map((level) => {
          const meta = riskMeta(level)
          return (
            <li key={level} className="flex items-center justify-between gap-2 text-slate-600">
              <span className="flex items-center gap-2">
                <span
                  className="h-3.5 w-3.5 rounded-full ring-2 ring-white"
                  style={{ backgroundColor: HEAT_COLORS[level] }}
                />
                {meta.label}
              </span>
              <span className="text-[10px] text-slate-400">score {level}</span>
            </li>
          )
        })}
      </ul>
      {routeLabels.length > 0 && (
        <div className="mt-3 border-t border-slate-100 pt-2">
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Routes</p>
          <ul className="space-y-1">
            {routeLabels.map((route) => (
              <li key={route.id} className="flex items-center gap-2 text-slate-600">
                <span className="inline-block h-1 w-5 rounded-full" style={{ backgroundColor: route.color }} />
                {route.label}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="mt-2 text-[10px] leading-snug text-slate-400">
        Translucent circles form the weather risk heatmap along the selected route. Click any route line or
        marker for details.
      </p>
    </div>
  )
}
