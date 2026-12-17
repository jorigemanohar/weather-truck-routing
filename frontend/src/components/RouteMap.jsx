import { useEffect, useMemo } from 'react'
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet'
import L from 'leaflet'
import { DRIVER_LABELS, HEAT_COLORS, riskMeta, routeColor } from '../constants/risk'
import {
  formatDateTime,
  formatDuration,
  formatInchesPerHour,
  formatMiles,
  formatSpeed,
} from '../utils/format'

const DEFAULT_CENTER = [39.5, -98.35]
const DEFAULT_ZOOM = 4

function createCheckpointIcon(level) {
  const meta = riskMeta(level)
  return L.divIcon({
    className: 'checkpoint-marker',
    html: `<div style="width:16px;height:16px;border-radius:9999px;background:${meta.color};border:2px solid #ffffff;box-shadow:0 1px 3px rgba(15,23,42,0.5)"></div>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8],
    popupAnchor: [0, -10],
  })
}

const CHECKPOINT_ICONS = {
  0: createCheckpointIcon(null),
  1: createCheckpointIcon(1),
  2: createCheckpointIcon(2),
  3: createCheckpointIcon(3),
  4: createCheckpointIcon(4),
  5: createCheckpointIcon(5),
}

function endpointIcon(letter, color) {
  return L.divIcon({
    className: 'endpoint-marker',
    html: `<div style="display:flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:8px;background:${color};color:#ffffff;font-weight:700;font-size:12px;border:2px solid #ffffff;box-shadow:0 2px 6px rgba(15,23,42,0.4)">${letter}</div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    popupAnchor: [0, -14],
  })
}

const ORIGIN_ICON = endpointIcon('A', '#0f172a')
const DESTINATION_ICON = endpointIcon('B', '#4f46e5')

function bearingDegrees([lat1, lon1], [lat2, lon2]) {
  const toRad = (deg) => (deg * Math.PI) / 180
  const toDeg = (rad) => (rad * 180) / Math.PI
  const y = Math.sin(toRad(lon2 - lon1)) * Math.cos(toRad(lat2))
  const x =
    Math.cos(toRad(lat1)) * Math.sin(toRad(lat2)) -
    Math.sin(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.cos(toRad(lon2 - lon1))
  return (toDeg(Math.atan2(y, x)) + 360) % 360
}

function midpointAndBearing(geometry) {
  if (!geometry || geometry.length < 2) return null
  const mid = Math.floor(geometry.length / 2)
  const start = geometry[Math.max(0, mid - 1)]
  const end = geometry[Math.min(geometry.length - 1, mid + 1)]
  return { position: geometry[mid], bearing: bearingDegrees(start, end) }
}

function createArrowIcon(bearing, color, size) {
  const html = `<div class="route-arrow" style="transform: translate(-50%, -50%) rotate(${bearing}deg); line-height: 0;"><svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="${color}" stroke="#ffffff" stroke-width="1.5"><path d="M12 3 L21 20 L12 15.5 L3 20 Z"/></svg></div>`
  return L.divIcon({ className: '', html, iconSize: [0, 0], iconAnchor: [0, 0] })
}

function FitBounds({ routes, fitKey }) {
  const map = useMap()
  useEffect(() => {
    const bounds = L.latLngBounds([])
    routes.forEach((route) => {
      ;(route.geometry || []).forEach((point) => bounds.extend(point))
    })
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [44, 44] })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey, map])
  return null
}

function DetailRow({ label, value }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right font-medium text-slate-800">{value}</dd>
    </div>
  )
}

function CheckpointPopup({ checkpoint }) {
  const meta = riskMeta(checkpoint.final_risk)
  const weather = checkpoint.weather
  const available = Boolean(weather?.available)
  return (
    <div className="w-60 text-xs">
      <div className="mb-2 flex items-center justify-between gap-2 border-b border-slate-200 pb-2">
        <span className="text-sm font-semibold text-slate-900">Checkpoint #{checkpoint.index}</span>
        <span
          className="rounded-full px-2 py-0.5 text-[11px] font-semibold"
          style={{ backgroundColor: meta.bg, color: meta.text }}
        >
          {checkpoint.final_label || meta.label}
        </span>
      </div>
      <dl className="space-y-1.5">
        <DetailRow label="Distance from origin" value={formatMiles(checkpoint.distance_from_origin_miles)} />
        <DetailRow label="Est. arrival time" value={formatDateTime(checkpoint.eta_iso)} />
        <DetailRow label="Wind speed" value={available ? formatSpeed(weather.wind_mph) : 'Unavailable'} />
        <DetailRow
          label="Rain intensity"
          value={available ? formatInchesPerHour(weather.rain_in_hr) : 'Unavailable'}
        />
        <DetailRow
          label="Snow intensity"
          value={available ? formatInchesPerHour(weather.snow_in_hr) : 'Unavailable'}
        />
        <DetailRow
          label="Forecast valid"
          value={available ? formatDateTime(weather.time_iso) : 'No forecast data'}
        />
      </dl>
      {checkpoint.final_risk != null && checkpoint.drivers?.length > 0 && (
        <p className="mt-2 border-t border-slate-100 pt-2 text-[11px] text-slate-500">
          Driven by: {checkpoint.drivers.map((driver) => DRIVER_LABELS[driver] || driver).join(', ')}
        </p>
      )}
    </div>
  )
}

export default function RouteMap({ routes, activeRouteId, onSelectRoute, origin, destination }) {
  const activeRoute = routes.find((route) => route.id === activeRouteId) || routes[0]
  const fitKey = routes.map((route) => `${route.id}:${route.distance_miles}`).join('|')

  const arrows = useMemo(
    () =>
      routes
        .map((route, index) => {
          const info = midpointAndBearing(route.geometry)
          if (!info) return null
          const prominent = route.id === activeRouteId
          return {
            route,
            index,
            position: info.position,
            icon: createArrowIcon(info.bearing, routeColor(index), prominent ? 22 : 16),
          }
        })
        .filter(Boolean),
    [routes, activeRouteId],
  )

  return (
    <MapContainer
      center={DEFAULT_CENTER}
      zoom={DEFAULT_ZOOM}
      className="h-[520px] w-full"
      preferCanvas
      scrollWheelZoom
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitBounds routes={routes} fitKey={fitKey} />

      {/* Route lines (click to focus) */}
      {routes.map((route, index) => {
        const prominent = route.id === activeRouteId
        return (
          <Polyline
            key={route.id}
            positions={route.geometry}
            pathOptions={{
              color: routeColor(index),
              weight: prominent ? 6 : 4,
              opacity: prominent ? 0.95 : 0.45,
            }}
            eventHandlers={{ click: () => onSelectRoute(route.id) }}
          >
            <Tooltip sticky>{route.label} — click to focus</Tooltip>
          </Polyline>
        )
      })}

      {/* Weather risk heatmap for the active route (canvas-rendered translucent circles) */}
      {activeRoute?.checkpoints?.map((cp) => {
        if (cp.final_risk == null) return null
        const radius = 14 + cp.final_risk * 8
        return (
          <CircleMarker
            key={`heat-${activeRoute.id}-${cp.index}`}
            center={[cp.lat, cp.lon]}
            radius={radius}
            pathOptions={{
              color: HEAT_COLORS[cp.final_risk],
              fillColor: HEAT_COLORS[cp.final_risk],
              fillOpacity: 0.26,
              weight: 0,
              opacity: 0,
            }}
            interactive={false}
          />
        )
      })}

      {/* Direction arrows with route label, distance and duration */}
      {arrows.map(({ route, index, position, icon }) => (
        <Marker
          key={`arrow-${route.id}`}
          position={position}
          icon={icon}
          zIndexOffset={route.id === activeRouteId ? 400 : 300}
          eventHandlers={{ click: () => onSelectRoute(route.id) }}
        >
          <Tooltip permanent direction="top" offset={[0, -8]} opacity={1}>
            <span className="text-[11px] font-semibold" style={{ color: routeColor(index) }}>
              {route.label} · {formatMiles(route.distance_miles)} ·{' '}
              {formatDuration(route.duration_minutes)}
            </span>
          </Tooltip>
        </Marker>
      ))}

      {/* Checkpoint markers for the active route, colored by final risk */}
      {activeRoute?.checkpoints?.map((cp) => (
        <Marker
          key={`cp-${activeRoute.id}-${cp.index}`}
          position={[cp.lat, cp.lon]}
          icon={CHECKPOINT_ICONS[cp.final_risk || 0]}
          zIndexOffset={cp.final_risk === 5 ? 500 : 100}
        >
          <Popup>
            <CheckpointPopup checkpoint={cp} />
          </Popup>
        </Marker>
      ))}

      {origin && (
        <Marker position={[origin.lat, origin.lon]} icon={ORIGIN_ICON} zIndexOffset={600}>
          <Popup>
            <div className="text-xs">
              <p className="font-semibold text-slate-900">Origin</p>
              <p className="text-slate-600">{origin.label}</p>
            </div>
          </Popup>
        </Marker>
      )}
      {destination && (
        <Marker position={[destination.lat, destination.lon]} icon={DESTINATION_ICON} zIndexOffset={600}>
          <Popup>
            <div className="text-xs">
              <p className="font-semibold text-slate-900">Destination</p>
              <p className="text-slate-600">{destination.label}</p>
            </div>
          </Popup>
        </Marker>
      )}
    </MapContainer>
  )
}
