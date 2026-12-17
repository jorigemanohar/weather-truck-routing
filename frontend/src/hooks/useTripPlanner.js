import { useCallback, useMemo, useState } from 'react'
import { getApiErrorMessage, planTrip } from '../api/client'
import { analyzeRouteLocal, recommendRoutesLocal } from '../utils/riskEngine'

export function useTripPlanner() {
  const [plan, setPlan] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [activeRouteId, setActiveRouteId] = useState(null)
  const [forecastOffset, setForecastOffset] = useState(0)

  const submitTrip = useCallback(async (payload) => {
    setLoading(true)
    setError(null)
    try {
      const result = await planTrip(payload)
      setPlan(result)
      setForecastOffset(0)
      setActiveRouteId(result.recommendation.recommended_route_id || result.routes[0]?.id || null)
    } catch (err) {
      setError(getApiErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  // Offset 0 uses the server-computed analysis/recommendation. Moving the slider
  // re-evaluates locally from the fetched hourly series (mirrors backend logic).
  const view = useMemo(() => {
    if (!plan) return null
    const offset = Math.max(0, Math.min(48, Math.round(Number(forecastOffset) || 0)))
    let routes = plan.routes
    let recommendation = plan.recommendation
    if (offset > 0) {
      const load = Number(plan.input.truck_load_lb)
      routes = plan.routes.map((route) => {
        const { checkpoints, analysis } = analyzeRouteLocal(route, load, offset)
        return { ...route, checkpoints, analysis }
      })
      recommendation = recommendRoutesLocal(
        routes.map((route) => ({ id: route.id, label: route.label, analysis: route.analysis })),
      )
    }
    const activeRoute =
      routes.find((route) => route.id === activeRouteId) || routes[0] || null
    return { routes, recommendation, activeRoute, offset }
  }, [plan, forecastOffset, activeRouteId])

  return {
    plan,
    view,
    loading,
    error,
    activeRouteId,
    setActiveRouteId,
    forecastOffset,
    setForecastOffset,
    submitTrip,
  }
}
