"""Keyless fallback for route generation: OSRM demo server + Nominatim geocoding.

Used only when OpenRouteService is unusable (no API key configured, key rejected,
quota exhausted). Exposes the same interface as ORSClient and reuses its detour
logic so three real routes are still produced without fabricating geometry.
"""
import requests
from django.conf import settings

from ..exceptions import UpstreamServiceError
from .ors_client import LAT_LON_PATTERN, ORSClient

METERS_PER_MILE = 1609.344
USER_AGENT = "WeatherRoute/1.0 (weather-aware truck routing)"


class OSRMClient(ORSClient):
    """OpenRouteService-compatible client backed by public OSM services."""

    provider_name = "OSRM/Nominatim"
    provider_key = "openstreetmap"

    def __init__(self, base_url=None, geocode_base_url=None, timeout=None):
        self.base_url = (base_url or settings.OSRM_BASE_URL).rstrip("/")
        self.geocode_base_url = (geocode_base_url or settings.NOMINATIM_BASE_URL).rstrip("/")
        self.profile = "osrm-driving"
        self.timeout = timeout or settings.UPSTREAM_HTTP_TIMEOUT_SECONDS
        self.session = requests.Session()

    def _has_api_key(self):
        return True

    @staticmethod
    def _raise_osm_status(response, provider):
        if response.status_code < 400:
            return
        detail = ""
        try:
            payload = response.json()
            if isinstance(payload, dict):
                raw = payload.get("message") or payload.get("error") or payload.get("code") or ""
                detail = raw if isinstance(raw, str) else str(raw)
        except ValueError:
            detail = response.text[:200]
        suffix = f": {detail}" if detail else ""
        raise UpstreamServiceError(
            f"{provider} error ({response.status_code}){suffix}",
            service="openstreetmap",
            status_code=response.status_code,
        )

    def geocode(self, query):
        match = LAT_LON_PATTERN.match(query or "")
        if match:
            lat, lon = float(match.group(1)), float(match.group(2))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise UpstreamServiceError(
                    "Coordinates are out of range (lat -90..90, lon -180..180)",
                    service="openstreetmap",
                )
            return {"label": f"{lat:.4f}, {lon:.4f}", "lat": lat, "lon": lon}

        response = self._request(
            "GET",
            f"{self.geocode_base_url}/search",
            params={"q": query, "format": "json", "limit": 1, "accept-language": "en"},
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        self._raise_osm_status(response, "Nominatim")
        try:
            results = response.json() or []
        except ValueError:
            results = []
        if not results:
            raise UpstreamServiceError(
                f"Could not find a location for '{query}'", service="openstreetmap"
            )
        top = results[0]
        try:
            lat, lon = float(top["lat"]), float(top["lon"])
        except (KeyError, TypeError, ValueError) as exc:
            raise UpstreamServiceError(
                "Nominatim returned an invalid response", service="openstreetmap"
            ) from exc
        label = top.get("display_name") or query
        return {"label": label, "lat": lat, "lon": lon}

    def _directions_request(self, profile, coordinates, use_alternatives):
        coord_string = ";".join(
            f"{round(lon, 6)},{round(lat, 6)}" for lat, lon in coordinates
        )
        params = {"overview": "full", "geometries": "geojson", "steps": "false"}
        if use_alternatives:
            params["alternatives"] = "true"
        response = self._request(
            "GET",
            f"{self.base_url}/route/v1/driving/{coord_string}",
            params=params,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        self._raise_osm_status(response, "OSRM")
        try:
            payload = response.json()
        except ValueError as exc:
            raise UpstreamServiceError(
                "OSRM returned an invalid response", service="openstreetmap"
            ) from exc
        if payload.get("code") != "Ok":
            reason = payload.get("message") or payload.get("code") or "unknown error"
            raise UpstreamServiceError(f"OSRM error: {reason}", service="openstreetmap")

        parsed = []
        for route in payload.get("routes") or []:
            coords = (route.get("geometry") or {}).get("coordinates") or []
            if len(coords) < 2:
                continue
            parsed.append({
                "geometry": [[round(float(lat), 6), round(float(lon), 6)] for lon, lat, *_ in coords],
                "distance_miles": float(route.get("distance") or 0.0) / METERS_PER_MILE,
                "duration_seconds": float(route.get("duration") or 0.0),
            })
        return parsed
