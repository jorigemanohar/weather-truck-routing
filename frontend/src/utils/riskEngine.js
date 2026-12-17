// Client-side mirror of backend/routing/services/risk_engine.py and route_analyzer.py.
// It lets the 0-48h forecast slider re-evaluate checkpoints, routes and the recommendation
// instantly. Thresholds, load rules and the lexicographic priority MUST stay in sync with
// the backend (which is the source of truth for the initial response).

export const RISK_LABELS = { 1: 'Low', 2: 'Moderate', 3: 'High', 4: 'Severe', 5: 'No Travel' }

export function classifyWind(windMph) {
  const w = Number(windMph)
  if (w < 25) return 1
  if (w < 35) return 2
  if (w < 45) return 3
  if (w < 55) return 4
  return 5
}

export function classifyRain(rainInHr) {
  const r = Number(rainInHr)
  if (r < 0.1) return 1
  if (r <= 0.25) return 2
  if (r <= 0.5) return 3
  if (r <= 1.0) return 4
  return 5
}

export function classifySnow(snowInHr) {
  const s = Number(snowInHr)
  if (s < 0.5) return 1
  if (s <= 1.0) return 2
  if (s <= 2.0) return 3
  if (s <= 3.0) return 4
  return 5
}

export function loadRuleRisk(windMph, truckLoadLb) {
  const wind = Number(windMph)
  const load = Number(truckLoadLb)
  if (wind >= 55) return 5
  if (wind >= 45 && wind < 55 && load > 30000) return 5
  if (wind >= 35 && wind < 45 && load > 40000) return 4
  return 1
}

export function evaluateCheckpoint(windMph, rainInHr, snowInHr, truckLoadLb) {
  const windRisk = classifyWind(windMph)
  const rainRisk = classifyRain(rainInHr)
  const snowRisk = classifySnow(snowInHr)
  const loadRisk = loadRuleRisk(windMph, truckLoadLb)
  const finalRisk = Math.max(windRisk, rainRisk, snowRisk, loadRisk)

  const natural = { wind: windRisk, rain: rainRisk, snow: snowRisk }
  const drivers = Object.entries(natural)
    .filter(([, risk]) => risk === finalRisk)
    .map(([name]) => name)
  if (loadRisk === finalRisk && loadRisk > windRisk) drivers.push('load')

  return {
    wind_risk: windRisk,
    wind_risk_label: RISK_LABELS[windRisk],
    rain_risk: rainRisk,
    rain_risk_label: RISK_LABELS[rainRisk],
    snow_risk: snowRisk,
    snow_risk_label: RISK_LABELS[snowRisk],
    load_risk: loadRisk,
    load_risk_label: RISK_LABELS[loadRisk],
    final_risk: finalRisk,
    final_label: RISK_LABELS[finalRisk],
    drivers,
  }
}

const UNAVAILABLE_WEATHER = {
  time_iso: null,
  available: false,
  wind_mph: null,
  rain_in_hr: null,
  snow_in_hr: null,
}

function pointIsUsable(point) {
  return (
    !!point &&
    point.available !== false &&
    point.wind_mph != null &&
    point.rain_in_hr != null &&
    point.snow_in_hr != null
  )
}

export function weatherAtOffset(checkpoint, offsetHours) {
  const series = checkpoint.series
  if (series && Array.isArray(series.points)) {
    const point = series.points[offsetHours]
    return pointIsUsable(point) ? point : null
  }
  return pointIsUsable(checkpoint.weather) ? checkpoint.weather : null
}

export function analyzeRouteLocal(route, truckLoadLb, offsetHours) {
  const source = route.checkpoints || []
  const checkpoints = source.map((cp, position) => {
    let segment = cp.segment_miles
    if (segment == null) {
      segment =
        position + 1 < source.length
          ? Math.max(
              0,
              Number(source[position + 1].distance_from_origin_miles) -
                Number(cp.distance_from_origin_miles),
            )
          : 0
    }
    segment = Number(segment) || 0
    const point = weatherAtOffset(cp, offsetHours)
    if (!point) {
      return {
        ...cp,
        segment_miles: segment,
        weather_available: false,
        weather: UNAVAILABLE_WEATHER,
        wind_risk: null,
        wind_risk_label: null,
        rain_risk: null,
        rain_risk_label: null,
        snow_risk: null,
        snow_risk_label: null,
        load_risk: null,
        load_risk_label: null,
        final_risk: null,
        final_label: 'Unavailable',
        drivers: [],
      }
    }
    return {
      ...cp,
      segment_miles: segment,
      weather_available: true,
      weather: point,
      ...evaluateCheckpoint(point.wind_mph, point.rain_in_hr, point.snow_in_hr, truckLoadLb),
    }
  })

  const round2 = (value) => Math.round(value * 100) / 100
  const buckets = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 }
  let unavailableMiles = 0
  let weightedSum = 0
  let weightedMiles = 0
  let maxRisk = null
  let availableCount = 0
  let hasNoTravel = false

  checkpoints.forEach((cp) => {
    const seg = Number(cp.segment_miles) || 0
    if (cp.final_risk == null) {
      unavailableMiles += seg
      return
    }
    buckets[cp.final_risk] += seg
    weightedSum += cp.final_risk * seg
    weightedMiles += seg
    maxRisk = maxRisk == null ? cp.final_risk : Math.max(maxRisk, cp.final_risk)
    availableCount += 1
    if (cp.final_risk === 5) hasNoTravel = true
  })

  const durationSeconds = Number(route.duration_seconds) || 0
  const lastDistance = checkpoints.length
    ? Number(checkpoints[checkpoints.length - 1].distance_from_origin_miles)
    : 0
  const analysis = {
    total_distance_miles: round2(Number(route.distance_miles) || lastDistance),
    total_travel_time_seconds: durationSeconds,
    total_travel_time_minutes: round2(durationSeconds / 60),
    checkpoint_count: checkpoints.length,
    available_checkpoint_count: availableCount,
    low_risk_miles: round2(buckets[1]),
    moderate_risk_miles: round2(buckets[2]),
    high_risk_miles: round2(buckets[3]),
    severe_risk_miles: round2(buckets[4]),
    no_travel_miles: round2(buckets[5]),
    unavailable_miles: round2(unavailableMiles),
    avg_risk_score: weightedMiles > 0 ? Math.round((weightedSum / weightedMiles) * 1000) / 1000 : null,
    max_risk_level: maxRisk,
    max_risk_label: maxRisk == null ? null : RISK_LABELS[maxRisk],
    has_no_travel: hasNoTravel,
  }
  return { checkpoints, analysis }
}

// ---- Recommendation (exact lexicographic priority) -------------------------
function sortKey(route, position) {
  const a = route.analysis || {}
  const avg = a.avg_risk_score
  const duration = a.total_travel_time_seconds
  return [
    a.has_no_travel ? 1 : 0,
    Number(a.severe_risk_miles) || 0,
    Number(a.high_risk_miles) || 0,
    avg == null ? Infinity : Number(avg),
    duration == null ? Infinity : Number(duration),
    position,
  ]
}

function compareKeys(a, b) {
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] < b[i]) return -1
    if (a[i] > b[i]) return 1
  }
  return 0
}

function fmtMiles(value) {
  return `${(Number(value) || 0).toFixed(1)} mi`
}

function fmtTime(a) {
  const total = Math.round(Number(a.total_travel_time_minutes) || 0)
  const h = Math.floor(total / 60)
  const m = total % 60
  return `${h}h ${String(m).padStart(2, '0')}m`
}

function buildReason(ordered) {
  const best = ordered[0]
  const bestLabel = best.label || best.id
  const a = best.analysis || {}
  const unsafe = ordered.filter((r) => r.analysis?.has_no_travel)
  const unsafeNames = unsafe.map((r) => r.label || r.id)

  if (a.has_no_travel) {
    return `Every candidate route includes No Travel conditions. ${bestLabel} ranks first only because it minimises exposure (severe-risk miles: ${fmtMiles(a.severe_risk_miles)}, high-risk miles: ${fmtMiles(a.high_risk_miles)}). Postpone the trip or change the departure time — no route currently qualifies as safe.`
  }

  const reasons = [`${bestLabel} is recommended because it avoids No Travel conditions`]
  if (unsafeNames.length) {
    reasons.push(`${unsafeNames.join(', ')} ${unsafeNames.length > 1 ? 'are' : 'is'} flagged unsafe`)
  }

  if (ordered.length > 1) {
    const runner = ordered[1]
    const runnerLabel = runner.label || runner.id
    const b = runner.analysis || {}
    if (b.has_no_travel) {
      // already explained above
    } else if (Number(a.severe_risk_miles || 0) < Number(b.severe_risk_miles || 0)) {
      reasons.push(
        `it has fewer severe-risk miles than ${runnerLabel} (${fmtMiles(a.severe_risk_miles)} vs ${fmtMiles(b.severe_risk_miles)})`,
      )
    } else if (Number(a.high_risk_miles || 0) < Number(b.high_risk_miles || 0)) {
      reasons.push(
        `it has fewer high-risk miles than ${runnerLabel} (${fmtMiles(a.high_risk_miles)} vs ${fmtMiles(b.high_risk_miles)})`,
      )
    } else if (
      a.avg_risk_score != null &&
      b.avg_risk_score != null &&
      Number(a.avg_risk_score).toFixed(3) < Number(b.avg_risk_score).toFixed(3)
    ) {
      reasons.push(
        `it has the lower average risk score (${Number(a.avg_risk_score).toFixed(2)} vs ${Number(b.avg_risk_score).toFixed(2)})`,
      )
    } else if (Number(a.total_travel_time_seconds || 0) < Number(b.total_travel_time_seconds || 0)) {
      reasons.push(
        `it has the shorter estimated travel time (${fmtTime(a)} vs ${fmtTime(b)})`,
      )
    } else {
      reasons.push(
        'the leading routes tie on severe-risk miles, high-risk miles, average risk score and travel time, so route order breaks the tie',
      )
    }
  }

  const avgText = a.avg_risk_score != null ? Number(a.avg_risk_score).toFixed(2) : 'n/a'
  reasons.push(
    `Trip estimate: ${fmtMiles(a.total_distance_miles)}, ${fmtTime(a)}, average risk score ${avgText}, max risk ${a.max_risk_label || 'n/a'}`,
  )
  return `${reasons.join('; ')}.`
}

export function recommendRoutesLocal(routes) {
  if (!routes.length) {
    return { recommended_route_id: null, recommended_route_label: null, ranking: [], unsafe_route_ids: [], reason: '', comparison: [] }
  }
  const ordered = routes
    .map((route, position) => ({ route, key: sortKey(route, position) }))
    .sort((x, y) => compareKeys(x.key, y.key))
    .map((item) => item.route)

  const best = ordered[0]
  const comparison = ordered.map((route, index) => {
    const a = route.analysis || {}
    return {
      route_id: route.id,
      label: route.label || route.id,
      rank: index + 1,
      is_recommended: route === best,
      unsafe_no_travel: !!a.has_no_travel,
      distance_miles: a.total_distance_miles,
      travel_time_minutes: a.total_travel_time_minutes,
      travel_time_seconds: a.total_travel_time_seconds,
      avg_risk_score: a.avg_risk_score,
      max_risk_level: a.max_risk_level,
      max_risk_label: a.max_risk_label,
      severe_risk_miles: a.severe_risk_miles,
      high_risk_miles: a.high_risk_miles,
      moderate_risk_miles: a.moderate_risk_miles,
      low_risk_miles: a.low_risk_miles,
      no_travel_miles: a.no_travel_miles,
      unavailable_miles: a.unavailable_miles,
    }
  })

  return {
    recommended_route_id: best.id,
    recommended_route_label: best.label || best.id,
    ranking: ordered.map((r) => r.id),
    unsafe_route_ids: routes.filter((r) => r.analysis?.has_no_travel).map((r) => r.id),
    reason: buildReason(ordered),
    comparison,
  }
}
