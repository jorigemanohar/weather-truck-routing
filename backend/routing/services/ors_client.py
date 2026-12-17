"""OpenRouteService client: geocoding and alternative route generation.

HeiGIT unified API layout (since api.openrouteservice.org was retired):
  directions: {base}/openrouteservice/v2/directions/{profile}/geojson
  geocoding:  {base}/pelias/v1/search
Docs: https://openrouteservice.org/dev/#/api-docs
"""
import logging
import math
import re
import time

import requests
from django.conf import settings

from ..exceptions import UpstreamServiceError
from .geo import haversine_miles

logger = logging.getLogger(__name__)

GEOCODE_PATH = "/pelias/v1/search"
DIRECTIONS_PATH = "/openrouteservice/v2/directions/{profile}/geojson"
LAT_LON_PATTERN = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
MAX_ROUTES = 3
PLACEHOLDER_API_KEYS = {"", "your_openrouteservice_api_key_here"}


class ORSClient:
    """Thin client around the OpenRouteService REST API."""

    provider_name = "OpenRouteService"
    provider_key = "openrouteservice"

    def __init__(self, api_key=None, base_url=None, profile=None, timeout=None):
        self.api_key = api_key if api_key is not None else settings.ORS_API_KEY
        self.base_url = (base_url or settings.ORS_BASE_URL).rstrip("/")
        self.profile = profile or settings.ORS_PROFILE
        self.timeout = timeout or settings.UPSTREAM_HTTP_TIMEOUT_SECONDS
        self.session = requests.Session()

    # ---- HTTP helpers ------------------------------------------------------
    def _request(self, method, url, **kwargs):
        attempts = 3
        for attempt in range(attempts):
            try:
                response = self.session.request(method, url, timeout=self.timeout, **kwargs)
            except requests.Timeout as exc:
                if attempt == attempts - 1:
                    raise UpstreamServiceError(
                        f"{self.provider_name} request timed out", service=self.provider_key
                    ) from exc
                continue
            except requests.RequestException as exc:
                raise UpstreamServiceError(
                    f"Could not reach {self.provider_name}: {exc}", service=self.provider_key
                ) from exc
            # Retry only transient throttling / server errors.
            if response.status_code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                time.sleep(0.6 * (attempt + 1))
                continue
            return response
        raise UpstreamServiceError(f"{self.provider_name} request failed", service=self.provider_key)

    @staticmethod
    def _raise_for_status(response):
        if response.status_code < 400:
            return
        detail = ""
        try:
            payload = response.json()
            raw = payload.get("error") if isinstance(payload, dict) else payload
            if isinstance(raw, dict):
                detail = raw.get("message") or str(raw)
            elif raw is not None:
                detail = str(raw)
        except ValueError:
            detail = response.text[:200]
        if response.status_code in (401, 403):
            suffix = f": {detail}" if detail else ""
            raise UpstreamServiceError(
                f"OpenRouteService rejected the API key (check ORS_API_KEY){suffix}",
                service="openrouteservice",
                status_code=response.status_code,
            )
        raise UpstreamServiceError(
            f"OpenRouteService error ({response.status_code}): {detail}",
            service="openrouteservice",
            status_code=response.status_code,
        )

    # ---- Public API --------------------------------------------------------
    def _has_api_key(self):
        return (self.api_key or "").strip() not in PLACEHOLDER_API_KEYS

    def geocode(self, query):
        """Resolve a free-text place name (or 'lat,lon') to {label, lat, lon}."""
        match = LAT_LON_PATTERN.match(query or "")
        if match:
            lat, lon = float(match.group(1)), float(match.group(2))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise UpstreamServiceError(
                    "Coordinates are out of range (lat -90..90, lon -180..180)",
                    service="openrouteservice",
                )
            return {"label": f"{lat:.4f}, {lon:.4f}", "lat": lat, "lon": lon}

        if not self._has_api_key():
            raise UpstreamServiceError(
                "ORS_API_KEY is not configured on the server", service="openrouteservice"
            )

        response = self._request(
            "GET",
            f"{self.base_url}{GEOCODE_PATH}",
            params={"api_key": self.api_key, "text": query, "size": 1},
        )
        self._raise_for_status(response)
        try:
            features = response.json().get("features") or []
        except ValueError:
            features = []
        if not features:
            raise UpstreamServiceError(
                f"Could not find a location for '{query}'", service="openrouteservice"
            )
        feature = features[0]
        lon, lat = feature["geometry"]["coordinates"][:2]
        label = (feature.get("properties") or {}).get("label") or query
        return {"label": label, "lat": float(lat), "lon": float(lon)}

    def get_routes(self, origin, destination):
        """Return up to three real routes between origin and destination.

        Primary attempt requests ORS alternatives. If ORS returns fewer than three
        (common for long or sparse routes), real detour routes are fetched by routing
        through a perpendicular via-point left and right of the direct corridor.
        """
        if not self._has_api_key():
            raise UpstreamServiceError(
                "ORS_API_KEY is not configured on the server", service="openrouteservice"
            )

        profiles_to_try = [self.profile]
        fallback = getattr(settings, "ORS_FALLBACK_PROFILE", "")
        if fallback and fallback != self.profile:
            profiles_to_try.append(fallback)

        routes = []
        profile_used = self.profile
        last_error = None
        for profile in profiles_to_try:
            try:
                routes = self._fetch_alternatives(profile, origin, destination)
                profile_used = profile
                break
            except UpstreamServiceError as exc:
                last_error = exc
                # Auth / network / timeout errors are not profile problems: do not retry.
                if exc.status_code in (401, 403) or exc.status_code is None:
                    raise
                logger.warning("ORS profile %s failed (%s); trying fallback profile", profile, exc)

        if not routes:
            if last_error is not None:
                raise last_error
            raise UpstreamServiceError(
                "OpenRouteService returned no routes for these locations",
                service="openrouteservice",
            )

        if len(routes) < MAX_ROUTES:
            routes = self._add_detour_routes(routes, profile_used, origin, destination)

        return {"profile_used": profile_used, "routes": routes[:MAX_ROUTES]}

    # ---- Internals ---------------------------------------------------------
    def _directions_request(self, profile, coordinates, use_alternatives):
        body = {
            "coordinates": [[round(lon, 6), round(lat, 6)] for lat, lon in coordinates],
            "instructions": False,
            "units": "mi",
        }
        if use_alternatives:
            body["alternative_routes"] = {
                "target_count": MAX_ROUTES,
                "share_factor": 0.6,
                "weight_factor": 1.4,
            }
        response = self._request(
            "POST",
            f"{self.base_url}{DIRECTIONS_PATH.format(profile=profile)}",
            json=body,
            headers={"Authorization": self.api_key, "Accept": "application/geo+json"},
        )
        self._raise_for_status(response)
        try:
            payload = response.json()
        except ValueError as exc:
            raise UpstreamServiceError(
                "OpenRouteService returned an invalid response", service="openrouteservice"
            ) from exc

        parsed = []
        for feature in payload.get("features") or []:
            coords = (feature.get("geometry") or {}).get("coordinates") or []
            summary = (feature.get("properties") or {}).get("summary") or {}
            if len(coords) < 2:
                continue
            parsed.append({
                # GeoJSON is [lon, lat]; the app standardises on [lat, lon].
                "geometry": [[round(float(lat), 6), round(float(lon), 6)] for lon, lat, *_ in coords],
                "distance_miles": float(summary.get("distance") or 0.0),
                "duration_seconds": float(summary.get("duration") or 0.0),
            })
        return parsed

    def _fetch_alternatives(self, profile, origin, destination):
        coords = [
            (origin["lat"], origin["lon"]),
            (destination["lat"], destination["lon"]),
        ]
        return self._directions_request(profile, coords, use_alternatives=True)

    def _add_detour_routes(self, routes, profile, origin, destination):
        if not routes:
            return routes
        base = routes[0]
        straight = haversine_miles(origin["lat"], origin["lon"], destination["lat"], destination["lon"])
        distance = max(base["distance_miles"], straight)
        offset_miles = min(45.0, max(8.0, distance * 0.12))
        existing_signatures = {self._route_signature(r) for r in routes}
        results = list(routes)

        for side in (1, -1):
            if len(results) >= MAX_ROUTES:
                break
            via = self._perpendicular_waypoint(origin, destination, offset_miles * side)
            coords = [
                (origin["lat"], origin["lon"]),
                via,
                (destination["lat"], destination["lon"]),
            ]
            try:
                candidates = self._directions_request(profile, coords, use_alternatives=False)
            except UpstreamServiceError as exc:
                logger.warning("Detour alternative route failed: %s", exc)
                continue
            for candidate in candidates:
                signature = self._route_signature(candidate)
                if signature in existing_signatures:
                    continue
                existing_signatures.add(signature)
                results.append(candidate)
                break
        return results

    @staticmethod
    def _route_signature(route):
        geometry = route.get("geometry") or []
        midpoint = geometry[len(geometry) // 2] if geometry else [0.0, 0.0]
        return (
            round(route.get("distance_miles", 0.0), 1),
            round(route.get("duration_seconds", 0.0), 0),
            round(midpoint[0], 2),
            round(midpoint[1], 2),
        )

    @staticmethod
    def _perpendicular_waypoint(origin, destination, offset_miles):
        lat0, lon0 = origin["lat"], origin["lon"]
        lat1, lon1 = destination["lat"], destination["lon"]
        mid_lat = (lat0 + lat1) / 2.0
        mid_lon = (lon0 + lon1) / 2.0
        cos_lat = max(0.1, math.cos(math.radians(mid_lat)))
        dx = (lon1 - lon0) * 69.172 * cos_lat  # miles east
        dy = (lat1 - lat0) * 69.0  # miles north
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return (mid_lat, mid_lon)
        px, py = -dy / length, dx / length  # unit perpendicular vector
        via_lat = mid_lat + (py * offset_miles) / 69.0
        via_lon = mid_lon + (px * offset_miles) / (69.172 * cos_lat)
        via_lat = max(-89.0, min(89.0, via_lat))
        return (round(via_lat, 6), round(via_lon, 6))
