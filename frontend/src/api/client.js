import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 60000,
  headers: { 'Content-Type': 'application/json' },
})

export function getApiErrorMessage(error) {
  const data = error?.response?.data
  if (data) {
    if (typeof data.detail === 'string') return data.detail
    if (typeof data === 'object') {
      const key = Object.keys(data)[0]
      if (key) {
        const value = data[key]
        const text = Array.isArray(value) ? value[0] : value
        return `${key}: ${typeof text === 'object' ? JSON.stringify(text) : text}`
      }
    }
  }
  if (error?.code === 'ECONNABORTED') {
    return 'The upstream request timed out. Please try again.'
  }
  if (!error?.response && error?.message) {
    return `Could not reach the API server (${error.message}).`
  }
  return 'Something went wrong while planning the trip. Please try again.'
}

/**
 * Runs the four backend stages sequentially (no duplicated calls):
 * generate routes -> attach checkpoint weather -> analyze risk -> recommend route.
 */
export async function planTrip(input) {
  const tripPayload = {
    origin: input.origin.trim(),
    destination: input.destination.trim(),
    departure_datetime: input.departure_datetime,
    truck_load_lb: Number(input.truck_load_lb),
    checkpoint_interval_miles: Number(input.checkpoint_interval_miles),
  }

  const { data: routeData } = await api.post('/routes/generate/', tripPayload)

  const { data: weatherData } = await api.post(
    '/weather/checkpoints/',
    {
      routes: routeData.routes.map((route) => ({ id: route.id, checkpoints: route.checkpoints })),
      window_hours: 48,
    },
    { timeout: 120000 },
  )
  const checkpointsByRoute = Object.fromEntries(
    weatherData.routes.map((route) => [route.id, route.checkpoints]),
  )
  const weatherMerged = routeData.routes.map((route) => ({
    ...route,
    checkpoints: checkpointsByRoute[route.id] || route.checkpoints,
  }))

  const { data: riskData } = await api.post('/risk/analyze/', {
    routes: weatherMerged,
    truck_load_lb: tripPayload.truck_load_lb,
    forecast_offset_hours: 0,
  })
  const riskByRoute = Object.fromEntries(riskData.routes.map((route) => [route.id, route]))
  const analyzedRoutes = weatherMerged.map((route) => {
    const riskRoute = riskByRoute[route.id]
    return {
      ...route,
      checkpoints: riskRoute?.checkpoints ?? route.checkpoints,
      analysis: riskRoute?.analysis,
    }
  })

  const { data: recommendation } = await api.post('/routes/recommend/', {
    routes: analyzedRoutes.map((route) => ({
      id: route.id,
      label: route.label,
      distance_miles: route.distance_miles,
      duration_seconds: route.duration_seconds,
      analysis: route.analysis,
    })),
  })

  return {
    origin: routeData.origin,
    destination: routeData.destination,
    profileUsed: routeData.profile_used,
    departureTimeIso: routeData.departure_time_iso,
    checkpointIntervalMiles: routeData.checkpoint_interval_miles,
    routes: analyzedRoutes,
    recommendation,
    input: tripPayload,
  }
}

export async function fetchForecast({ latitude, longitude, startDate, endDate }) {
  const { data } = await api.get('/forecast/', {
    params: { latitude, longitude, start_date: startDate, end_date: endDate },
  })
  return data
}

export default api
