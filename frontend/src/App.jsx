import { useMemo } from 'react'
import { AlertCircle, Loader2, MapPinned } from 'lucide-react'
import Header from './components/Header'
import TripForm from './components/TripForm'
import RouteSelector from './components/RouteSelector'
import RouteMap from './components/RouteMap'
import MapLegend from './components/MapLegend'
import ForecastSlider from './components/ForecastSlider'
import RecommendationPanel from './components/RecommendationPanel'
import RouteComparison from './components/RouteComparison'
import { RiskDistributionChart, TravelTimeChart } from './components/RiskCharts'
import CheckpointTable from './components/CheckpointTable'
import { ROUTE_COLORS } from './constants/risk'
import { useTripPlanner } from './hooks/useTripPlanner'

function deriveWeatherStatus(view) {
  if (!view) return { label: 'No trip planned', tone: 'neutral' }
  const recommendation = view.recommendation
  const best = recommendation?.comparison?.find(
    (item) => item.route_id === recommendation.recommended_route_id,
  )
  if (!best) return { label: 'Weather data ready', tone: 'neutral' }
  const level = best.max_risk_level
  if (best.unsafe_no_travel || level === 5) return { label: 'No Travel conditions on route', tone: 'danger' }
  if (level === 4) return { label: 'Severe weather risk on route', tone: 'danger' }
  if (level === 3) return { label: 'High weather risk on route', tone: 'warn' }
  if (level === 2) return { label: 'Moderate weather risk on route', tone: 'warn' }
  if (level === 1) return { label: 'All clear on recommended route', tone: 'good' }
  return { label: 'Forecast unavailable', tone: 'neutral' }
}

function EmptyState() {
  return (
    <div className="flex min-h-[420px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center shadow-card">
      <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
        <MapPinned size={26} />
      </span>
      <h2 className="mt-4 text-lg font-bold text-slate-900">Plan a weather-aware trip</h2>
      <p className="mt-1 max-w-md text-sm text-slate-500">
        Enter an origin, destination, departure time and truck load weight. We generate three routes and
        score weather risk along each one at arrival-time checkpoints.
      </p>
    </div>
  )
}

export default function App() {
  const planner = useTripPlanner()
  const { plan, view, loading, error, activeRouteId, forecastOffset } = planner
  const weatherStatus = useMemo(() => deriveWeatherStatus(view), [view])

  const routeLabels = useMemo(
    () =>
      (view?.routes || []).map((route, index) => ({
        id: route.id,
        label: route.label,
        color: ROUTE_COLORS[index % ROUTE_COLORS.length],
      })),
    [view],
  )

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Header status={weatherStatus} />

      <main className="mx-auto max-w-[1600px] px-4 py-6 lg:px-6">
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
          <aside className="space-y-4">
            <TripForm onSubmit={planner.submitTrip} loading={loading} />
            {view && (
              <RouteSelector
                routes={view.routes}
                activeRouteId={activeRouteId}
                onSelect={planner.setActiveRouteId}
                recommendation={view.recommendation}
              />
            )}
          </aside>

          <section className="min-w-0 space-y-6">
            {error && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
              >
                <AlertCircle size={18} className="mt-0.5 shrink-0" />
                <div>
                  <p className="font-semibold">Could not complete the request</p>
                  <p className="mt-0.5">{error}</p>
                </div>
              </div>
            )}

            {loading && (
              <div className="flex items-center gap-3 rounded-2xl border border-indigo-200 bg-indigo-50 p-4 text-sm font-medium text-indigo-800">
                <Loader2 size={18} className="animate-spin" />
                Generating alternative routes, fetching arrival-time forecasts and scoring risk…
              </div>
            )}

            {!plan && !loading && <EmptyState />}

            {plan && view && (
              <>
                <RecommendationPanel
                  recommendation={view.recommendation}
                  forecastOffset={view.offset}
                />

                <div className="relative overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
                  <RouteMap
                    routes={view.routes}
                    activeRouteId={activeRouteId}
                    onSelectRoute={planner.setActiveRouteId}
                    origin={plan.origin}
                    destination={plan.destination}
                  />
                  <MapLegend routeLabels={routeLabels} />
                </div>

                <ForecastSlider
                  value={forecastOffset}
                  onChange={planner.setForecastOffset}
                  routes={view.routes}
                  activeRouteId={activeRouteId}
                  departureTimeIso={plan.departureTimeIso}
                />

                <RouteComparison
                  routes={view.routes}
                  recommendation={view.recommendation}
                  activeRouteId={activeRouteId}
                  onSelectRoute={planner.setActiveRouteId}
                />

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <RiskDistributionChart routes={view.routes} />
                  <TravelTimeChart routes={view.routes} />
                </div>

                <CheckpointTable route={view.activeRoute} forecastOffset={view.offset} />
              </>
            )}
          </section>
        </div>
      </main>
    </div>
  )
}
