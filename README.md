# WeatherRoute — Weather-Aware Truck Routing System

A production-style full-stack application (React + Vite + Tailwind frontend, Django + DRF backend) that helps truck
drivers and logistics teams compare three alternative routes by **weather risk at estimated arrival time**, **truck load
weight** and **route geometry**, then recommends the safest route using an exact lexicographic priority.

| Concern | Technology |
| --- | --- |
| Frontend | React 18, Vite, Tailwind CSS 3, React Leaflet / Leaflet, OpenStreetMap tiles, Recharts, Axios, Lucide icons |
| Backend | Python, Django 5, Django REST Framework, modular service layer |
| External APIs | OpenRouteService (geocoding + 3 alternative routes), Open-Meteo (hourly forecast, no key needed), OpenStreetMap |
| Tests | Django `SimpleTestCase` / DRF `APISimpleTestCase` with mocked upstreams |

---

## 1. Repository layout

```
weather-truck-routing/
├── .env.example                 # Every env var (backend + frontend) documented
├── .gitignore
├── README.md
├── REPORT.md                    # Project report (phases, architecture, verification)
├── render.yaml                  # Render Blueprint: free API service + static frontend
├── docs/
│   ├── DEPLOYMENT.md            # Frontend + backend deployment instructions
│   └── LOOM_WALKTHROUGH.md      # 5–10 minute Loom demo script
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── Procfile                 # gunicorn start command for PaaS hosts
│   ├── .env.example
│   ├── config/
│   │   ├── settings.py
│   │   ├── urls.py
│   │   ├── wsgi.py
│   │   └── asgi.py
│   └── routing/
│       ├── apps.py
│       ├── urls.py              # /api/... routes
│       ├── exceptions.py        # UpstreamServiceError -> HTTP 502
│       ├── serializers.py       # Request validation
│       ├── views.py             # REST endpoints
│       ├── services/
│       │   ├── geo.py           # Haversine + checkpoint interpolation
│       │   ├── ors_client.py    # OpenRouteService: geocode + 3 routes (+ detour fallback)
│       │   ├── osrm_client.py   # Keyless OSM fallback: Nominatim + OSRM (same interface)
│       │   ├── weather_client.py# Open-Meteo client, caching, arrival-time series
│       │   ├── risk_engine.py   # Exact wind/rain/snow + load thresholds
│       │   ├── route_analyzer.py# Distance-weighted analysis + recommendation
│       │   └── pipeline.py      # Geocode -> routes -> checkpoints
│       └── tests/
│           ├── test_risk.py
│           ├── test_checkpoints.py
│           ├── test_weather.py
│           ├── test_recommendation.py
│           ├── test_ors_client.py
│           ├── test_fallback.py
│           └── test_api.py
└── frontend/
    ├── package.json
    ├── vite.config.js           # Dev proxy /api -> http://localhost:8000
    ├── vercel.json              # Vercel build settings + SPA rewrite
    ├── netlify.toml             # Netlify build settings + SPA redirect
    ├── tailwind.config.js
    ├── postcss.config.js
    ├── index.html
    ├── .env.example
    └── src/
        ├── main.jsx
        ├── index.css
        ├── App.jsx
        ├── api/client.js        # Axios calls + sequential 4-step pipeline
        ├── hooks/useTripPlanner.js
        ├── constants/risk.js    # Risk palette / labels
        ├── utils/format.js
        ├── utils/riskEngine.js  # JS mirror used by the forecast slider
        └── components/
            ├── Header.jsx
            ├── TripForm.jsx
            ├── RouteSelector.jsx
            ├── RouteMap.jsx     # Leaflet map, polylines, markers, heatmap
            ├── MapLegend.jsx
            ├── ForecastSlider.jsx
            ├── RecommendationPanel.jsx
            ├── RouteComparison.jsx
            ├── RiskCharts.jsx   # Recharts risk distribution + time/distance
            └── CheckpointTable.jsx
```

---

## 2. Local setup (development)

Prerequisites: Python 3.11+ and Node.js 18+.

### 2.1 Backend (Django)

```bash
cd backend
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# Windows (Git Bash):   source .venv/Scripts/activate
# macOS / Linux:        source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and set ORS_API_KEY (free token: https://account.heigit.org/)
# Open-Meteo needs no key.

python manage.py check
python manage.py runserver 8000
```

API base URL: `http://localhost:8000/api/` — health check: `GET /api/health/`.

No database migrations are required: the app is stateless (routes are computed per request and weather is cached in
memory for `WEATHER_CACHE_TTL_SECONDS`).

### 2.2 Frontend (React + Vite)

In a second terminal:

```bash
cd frontend
npm install
cp .env.example .env   # optional in dev: leave VITE_API_BASE_URL empty to use the Vite proxy
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` to `http://localhost:8000`, so no CORS setup is needed in dev
(Django also allows `http://localhost:5173` via `CORS_ALLOWED_ORIGINS`).

Production build: `npm run build` → `frontend/dist/`.

### 2.3 Run the tests

```bash
cd backend
python manage.py test routing -v 2
```

Coverage highlights: wind/rain/snow boundary thresholds, load rules, distance-weighted risk miles, unavailable-forecast
handling, arrival-time weather alignment (not current weather), forecast slider slot indexing, lexicographic
recommendation, No-Travel guard, all five API endpoints, upstream error → 502, validation errors.

---

## 3. Deliverables

| Deliverable | Where |
| --- | --- |
| React frontend source | `frontend/src/**` |
| Django backend source | `backend/**` |
| API integration | `backend/routing/services/ors_client.py`, `weather_client.py` |
| Interactive route map | `frontend/src/components/RouteMap.jsx` |
| Weather risk heatmap | Canvas `CircleMarker` layer inside `RouteMap.jsx` |
| Forecast timeline slider (0–48h) | `frontend/src/components/ForecastSlider.jsx` + `utils/riskEngine.js` |
| Recommendation engine | `backend/routing/services/route_analyzer.py` |
| Backend unit tests | `backend/routing/tests/**` |
| README + run commands | this file |
| .env.example | `.env.example`, `backend/.env.example`, `frontend/.env.example` |
| Deployment instructions | `docs/DEPLOYMENT.md` |
| Report | `REPORT.md` |
| Loom walkthrough script (5–10 min) | `docs/LOOM_WALKTHROUGH.md` |

---

## 4. API reference

All endpoints are under `/api/`. Errors from upstream services return **HTTP 502** with
`{"detail": "...", "service": "openrouteservice" | "open-meteo"}`. Validation errors return **HTTP 400** with field
errors.

### `POST /api/routes/generate/`

Request:

```json
{
  "origin": "Chicago, IL",
  "destination": "Denver, CO",
  "departure_datetime": "2026-12-17T08:00:00Z",
  "truck_load_lb": 42000,
  "checkpoint_interval_miles": 25
}
```

- `origin` / `destination`: free text (geocoded through ORS Pelias) or `lat,lon`.
- `departure_datetime`: ISO-8601 **with timezone** (naive datetimes are rejected).
- `truck_load_lb`: 1 – 200,000.
- `checkpoint_interval_miles`: `10`, `25`, or `50`.

Response (abridged):

```json
{
  "origin": {"label": "Chicago, Illinois, United States", "lat": 41.87, "lon": -87.62},
  "destination": {"label": "Denver, Colorado, United States", "lat": 39.74, "lon": -104.99},
  "profile_used": "driving-hgv",
  "checkpoint_interval_miles": 25,
  "departure_time_iso": "2026-12-17T08:00:00Z",
  "routes": [
    {
      "id": "route-1",
      "label": "Route 1",
      "geometry": [[41.87, -87.62], "..."],
      "distance_miles": 1003.2,
      "duration_seconds": 61200.0,
      "duration_minutes": 1020.0,
      "departure_time_iso": "2026-12-17T08:00:00Z",
      "arrival_time_iso": "2026-12-17T01:00:00Z",
      "checkpoints": [
        {
          "index": 1,
          "lat": 41.87,
          "lon": -87.62,
          "distance_from_origin_miles": 0.0,
          "eta_iso": "2026-12-17T08:00:00Z",
          "segment_miles": 25.0
        }
      ]
    }
  ]
}
```

- `geometry` is `[[lat, lon], ...]` (Leaflet order). ORS GeoJSON `[lon, lat]` is converted at the client boundary.
- Each checkpoint's `segment_miles` is the distance from that checkpoint to the next (last = 0), so the sum equals
  the route distance.

### `POST /api/weather/checkpoints/`

Attaches hourly forecast series to checkpoints.

```json
{
  "routes": [{"id": "route-1", "checkpoints": ["... from /routes/generate/ ..."]}],
  "window_hours": 48
}
```

Each returned checkpoint gains:

- `weather`: forecast for the hour of its `eta_iso` (hourly bucket = `floor(eta, hour)` UTC).
- `series`: `{start_iso, step_hours: 1, window_hours: 48, points: [...]}` with `window_hours + 1` points; point `k`
  is the forecast for `floor(eta) + k hours`. Points outside the Open-Meteo forecast range are
  `{"available": false, "wind_mph": null, "rain_in_hr": null, "snow_in_hr": null}` — never fabricated.

### `POST /api/risk/analyze/`

```json
{
  "routes": [{"id": "route-1", "label": "Route 1", "distance_miles": 1003.2, "duration_seconds": 61200,
              "checkpoints": ["... from /weather/checkpoints/ ..."]}],
  "truck_load_lb": 42000,
  "forecast_offset_hours": 0
}
```

For each checkpoint the response adds `wind_risk`, `rain_risk`, `snow_risk`, `load_risk` (numeric 1–5 + labels),
`final_risk`, `final_label`, `drivers` (`["wind","rain","snow","load"]`) and the selected `weather`. Per route it
adds `analysis`:

`total_distance_miles`, `total_travel_time_seconds`, `total_travel_time_minutes`, `checkpoint_count`,
`available_checkpoint_count`, `low_risk_miles`, `moderate_risk_miles`, `high_risk_miles`, `severe_risk_miles`,
`no_travel_miles`, `unavailable_miles`, `avg_risk_score`, `max_risk_level`, `max_risk_label`, `has_no_travel`.

### `POST /api/routes/recommend/`

```json
{"routes": [{"id": "route-1", "label": "Route 1", "analysis": {"... from /risk/analyze/": "..."}}]}
```

Response: `recommended_route_id`, `recommended_route_label`, `ranking` (ordered ids), `unsafe_route_ids`, `reason`
(human-readable explanation) and `comparison` (ranked per-route metrics).

### `GET /api/forecast/?latitude=41.87&longitude=-87.62&start_date=2026-12-17&end_date=2026-12-18`

Raw Open-Meteo passthrough with explicitly converted units (`wind: mph`, `rain: in/hr`, `snowfall: in/hr`). Max range
16 days.

The frontend (`frontend/src/api/client.js → planTrip`) calls the four POST endpoints **sequentially, once each**, merges
the results, and displays them. Moving the forecast slider re-evaluates locally with the same thresholds
(`frontend/src/utils/riskEngine.js`) to avoid extra round trips.

---

## 5. Risk rules (exact thresholds)

Risk levels are numeric for comparison: **Low = 1, Moderate = 2, High = 3, Severe = 4, No Travel = 5**.

### Wind (mph)

| Wind speed | Risk |
| --- | --- |
| Below 25 | Low |
| 25 – 34 | Moderate |
| 35 – 44 | High |
| 45 – 54 | Severe |
| 55 or above | No Travel |

### Rain (in/hr)

| Rainfall intensity | Risk |
| --- | --- |
| Below 0.10 | Low |
| 0.10 – 0.25 | Moderate |
| Above 0.25 – 0.50 | High |
| Above 0.50 – 1.00 | Severe |
| Above 1.00 | No Travel |

### Snow (in/hr)

| Snowfall intensity | Risk |
| --- | --- |
| Below 0.5 | Low |
| 0.5 – 1.0 | Moderate |
| Above 1.0 – 2.0 | High |
| Above 2.0 – 3.0 | Severe |
| Above 3.0 | No Travel |

**Boundary rule:** at exact upper boundaries the lower category is retained until the next threshold is reached
(rain `0.25` → Moderate, `0.26` → High; rain `0.50` → High, `0.51` → Severe; rain `1.00` → Severe, `1.01` → No Travel;
same pattern for snow `1.0/2.0/3.0`). Wind uses `25/35/45/55` thresholds.

### Load-based rules

| Condition | Risk |
| --- | --- |
| Wind ≥ 55 mph (any load) | No Travel |
| Wind 45–54 mph AND load > 30,000 lb | No Travel |
| Wind 35–44 mph AND load > 40,000 lb | Severe |

Final checkpoint risk = highest applicable risk from wind, rain, snow and load rules.

---

## 6. Route analysis & recommendation

- **Risk miles** are computed from the segment distance each checkpoint represents (not checkpoint counts).
- **Average risk score** = Σ(risk × segment miles) / Σ(segment miles) over checkpoints with forecast data;
  checkpoints without forecast data are reported as `unavailable_miles` and excluded from the average.
- **Maximum risk level** = max over available checkpoints.
- **Recommendation priority (strict lexicographic, no weighted score):**
  1. Routes without No Travel conditions rank ahead of routes with them (flagged unsafe).
  2. Fewest Severe-risk miles.
  3. Fewest High-risk miles.
  4. Lowest average risk score.
  5. Shortest estimated travel time.

---

## 7. External API limitations & fallbacks

1. **OpenRouteService alternatives.** ORS returns *up to* the requested number of alternatives; long or sparse
   routes often yield only 1–2. To guarantee three **real** routes, if alternatives are fewer than three the backend
   fetches genuine ORS routes through perpendicular detour waypoints (left and right of the corridor, offset ≈ 12% of
   the trip distance, clamped 8–45 miles) and deduplicates them. No geometry is fabricated.
2. **ORS heavy-vehicle profile.** `ORS_PROFILE=driving-hgv` is tried first. The public API restricts heavy-vehicle
   routing on some plans/regions; on a non-auth 4xx the client retries with `ORS_FALLBACK_PROFILE` (default
   `driving-car`) and reports the profile actually used in `profile_used`.
3. **Forecast horizon.** Open-Meteo's forecast API covers roughly 16 days ahead. Checkpoints whose arrival hours fall
   outside available data are marked `available: false` and excluded from averages (counted as `unavailable_miles`).
   If the entire trip is beyond the horizon the API is not called at all and every slot is marked unavailable.
4. **Hourly resolution.** Open-Meteo forecasts are hourly, so each checkpoint's weather is the forecast for the UTC
   hour containing its estimated arrival time and the slider offset `k` maps to `floor(eta) + k hours`.
5. **Caching & retries.** Weather responses are cached per rounded location (3 decimals ≈ 100 m) and date range for
   15 minutes (`WEATHER_CACHE_TTL_SECONDS`); locations are batched 50 per Open-Meteo request. ORS calls retry up to 3
   times on 429/5xx/timeouts; all calls have explicit timeouts.
6. **Units.** Wind is requested natively in mph; rain (mm/hr) is divided by 25.4 and snowfall (cm/hr) by 2.54 to give
   inches/hour.
7. **ORS host (HeiGIT unified API).** `api.openrouteservice.org` was retired on 2026-11-24. The client now targets
   `ORS_BASE_URL=https://api.heigit.org` with HeiGIT's service-prefixed paths: directions at
   `/openrouteservice/v2/directions/{profile}/geojson` and Pelias geocoding at `/pelias/v1/search`. Existing tokens and
   quotas work unchanged on the new host (`ORS_API_KEY`), and tokens are managed at https://account.heigit.org/.
8. **Keyless fallback (OSRM + Nominatim).** If ORS is unusable — `ORS_API_KEY` missing or still the placeholder, key
   rejected (401/403), quota exceeded (429), or endpoint missing (404/410) — the pipeline transparently falls back to
   public OpenStreetMap services: Nominatim for geocoding and the OSRM demo server for routing
   (`profile_used: "osrm-driving"`), reusing the same detour logic so three real routes are still returned. Validation
   errors such as an unknown place are not masked by the fallback. Set `OSRM_BASE_URL` / `NOMINATIM_BASE_URL` to point
   at self-hosted instances; once a valid `ORS_API_KEY` is configured, ORS is used automatically.

---

## 8. Deployment

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for step-by-step instructions (Render/Railway for Django, Vercel/Netlify
for Vite) and a Loom walkthrough script in [`docs/LOOM_WALKTHROUGH.md`](docs/LOOM_WALKTHROUGH.md).
