import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { HEAT_COLORS } from '../constants/risk'

const RISK_SERIES = [
  { key: 'Low', color: HEAT_COLORS[1] },
  { key: 'Moderate', color: HEAT_COLORS[2] },
  { key: 'High', color: HEAT_COLORS[3] },
  { key: 'Severe', color: HEAT_COLORS[4] },
  { key: 'No Travel', color: HEAT_COLORS[5] },
]

const TOOLTIP_STYLE = {
  borderRadius: 12,
  border: '1px solid #e2e8f0',
  fontSize: 12,
  boxShadow: '0 8px 20px rgba(15,23,42,0.12)',
}

export function RiskDistributionChart({ routes }) {
  const data = routes.map((route) => {
    const analysis = route.analysis || {}
    return {
      name: route.label,
      Low: Number(analysis.low_risk_miles) || 0,
      Moderate: Number(analysis.moderate_risk_miles) || 0,
      High: Number(analysis.high_risk_miles) || 0,
      Severe: Number(analysis.severe_risk_miles) || 0,
      'No Travel': Number(analysis.no_travel_miles) || 0,
    }
  })

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card">
      <h2 className="text-sm font-semibold text-slate-900">Risk distribution by distance</h2>
      <p className="mb-2 text-xs text-slate-500">Miles exposed to each risk level per route</p>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475569' }} axisLine={false} tickLine={false} />
            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} unit=" mi" />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              formatter={(value) => [`${Number(value).toFixed(1)} mi`]}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            {RISK_SERIES.map((series) => (
              <Bar
                key={series.key}
                dataKey={series.key}
                stackId="risk"
                fill={series.color}
                maxBarSize={64}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  )
}

export function TravelTimeChart({ routes }) {
  const data = routes.map((route) => {
    const analysis = route.analysis || {}
    return {
      name: route.label,
      'Travel time (min)': Number(analysis.total_travel_time_minutes) || 0,
      'Distance (mi)': Number(analysis.total_distance_miles) || 0,
    }
  })

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card">
      <h2 className="text-sm font-semibold text-slate-900">Travel time &amp; distance comparison</h2>
      <p className="mb-2 text-xs text-slate-500">Minutes (left axis) and miles (right axis) per route</p>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475569' }} axisLine={false} tickLine={false} />
            <YAxis
              yAxisId="time"
              tick={{ fontSize: 11, fill: '#64748b' }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              yAxisId="distance"
              orientation="right"
              tick={{ fontSize: 11, fill: '#64748b' }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip contentStyle={TOOLTIP_STYLE} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar yAxisId="time" dataKey="Travel time (min)" fill="#4f46e5" radius={[6, 6, 0, 0]} maxBarSize={56} />
            <Bar yAxisId="distance" dataKey="Distance (mi)" fill="#14b8a6" radius={[6, 6, 0, 0]} maxBarSize={56} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  )
}
