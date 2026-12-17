"""Route generation pipeline: geocoding -> alternative routes -> checkpoints."""
import logging
from datetime import timedelta

from ..exceptions import UpstreamServiceError
from .geo import generate_checkpoints, iso_utc, parse_iso_datetime
from .ors_client import ORSClient
from .osrm_client import OSRMClient

logger = logging.getLogger(__name__)

ROUTE_LABELS = ["Route 1", "Route 2", "Route 3"]
# ORS failures that mean "ORS cannot serve this request" rather than "bad input".
FALLBACK_STATUS_CODES = (401, 403, 404, 410, 429)


def _should_fallback(exc):
    if exc.status_code in FALLBACK_STATUS_CODES:
        return True
    return "not configured" in str(exc).lower()


def generate_trip_routes(
    origin_text,
    destination_text,
    departure_datetime,
    checkpoint_interval_miles,
    client=None,
):
    """Resolve endpoints, fetch up to three routes and build distance-based checkpoints."""
    primary = client or ORSClient()
    fallback = None

    def fallback_client():
        nonlocal fallback
        if fallback is None:
            fallback = OSRMClient()
        return fallback

    def geocode(text):
        try:
            return primary.geocode(text)
        except UpstreamServiceError as exc:
            if not _should_fallback(exc):
                raise
            logger.warning("ORS geocoding unavailable (%s); using Nominatim fallback", exc)
            return fallback_client().geocode(text)

    def get_routes(origin, destination):
        try:
            return primary.get_routes(origin, destination)
        except UpstreamServiceError as exc:
            if not _should_fallback(exc):
                raise
            logger.warning("ORS routing unavailable (%s); using OSRM fallback", exc)
            return fallback_client().get_routes(origin, destination)

    origin = geocode(origin_text)
    destination = geocode(destination_text)
    directions = get_routes(origin, destination)
    departure = parse_iso_datetime(departure_datetime)

    routes = []
    for idx, raw_route in enumerate(directions["routes"][:3]):
        duration_seconds = float(raw_route["duration_seconds"])
        arrival = departure + timedelta(seconds=duration_seconds)
        checkpoints = generate_checkpoints(
            raw_route["geometry"], checkpoint_interval_miles, departure, duration_seconds
        )
        routes.append({
            "id": f"route-{idx + 1}",
            "label": ROUTE_LABELS[idx],
            "geometry": raw_route["geometry"],
            "distance_miles": round(float(raw_route["distance_miles"]), 2),
            "duration_seconds": round(duration_seconds, 1),
            "duration_minutes": round(duration_seconds / 60.0, 1),
            "departure_time_iso": iso_utc(departure),
            "arrival_time_iso": iso_utc(arrival),
            "checkpoints": checkpoints,
        })

    return {
        "origin": origin,
        "destination": destination,
        "profile_used": directions["profile_used"],
        "checkpoint_interval_miles": checkpoint_interval_miles,
        "departure_time_iso": iso_utc(departure),
        "routes": routes,
    }
