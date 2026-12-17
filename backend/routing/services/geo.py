"""Geodesic helpers and route checkpoint generation.

Route geometry is always a list of [lat, lon] pairs.
"""
import math
from datetime import datetime, timedelta, timezone as dt_timezone

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance between two WGS84 points in statute miles."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def parse_iso_datetime(value):
    """Parse an ISO-8601 string (or datetime) into an aware UTC datetime."""
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=dt_timezone.utc)
    return dt.astimezone(dt_timezone.utc)


def iso_utc(dt):
    return dt.astimezone(dt_timezone.utc).isoformat().replace("+00:00", "Z")


def cumulative_distances_miles(geometry):
    """Cumulative distance (miles) at every vertex of a [lat, lon] polyline."""
    cumulative = [0.0]
    for i in range(1, len(geometry)):
        lat1, lon1 = geometry[i - 1]
        lat2, lon2 = geometry[i]
        cumulative.append(cumulative[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return cumulative


def _interpolate_point(geometry, cumulative, target_miles):
    if target_miles <= 0:
        return geometry[0][0], geometry[0][1]
    if target_miles >= cumulative[-1]:
        return geometry[-1][0], geometry[-1][1]
    # Binary search for the polyline segment containing target_miles.
    lo, hi = 0, len(cumulative) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if cumulative[mid] <= target_miles:
            lo = mid
        else:
            hi = mid
    seg_len = cumulative[hi] - cumulative[lo]
    if seg_len <= 0:
        return geometry[lo][0], geometry[lo][1]
    ratio = (target_miles - cumulative[lo]) / seg_len
    lat = geometry[lo][0] + (geometry[hi][0] - geometry[lo][0]) * ratio
    lon = geometry[lo][1] + (geometry[hi][1] - geometry[lo][1]) * ratio
    return lat, lon


def generate_checkpoints(geometry, interval_miles, departure_time, duration_seconds):
    """Create checkpoints every `interval_miles` along the geometry (destination always included).

    Arrival time is estimated linearly by distance progression:
        eta = departure_time + duration * (distance_from_origin / total_distance)

    `segment_miles` on each checkpoint is the distance from that checkpoint to the next one
    (the final checkpoint has a 0-mile segment), so the sum of segment miles equals the
    full route distance.
    """
    if len(geometry) < 2:
        raise ValueError("Route geometry must contain at least two points")
    if interval_miles <= 0:
        raise ValueError("Checkpoint interval must be greater than zero")

    cumulative = cumulative_distances_miles(geometry)
    total = cumulative[-1]
    departure_time = parse_iso_datetime(departure_time)
    duration_seconds = float(duration_seconds)

    targets = []
    if total <= 0:
        targets = [0.0]
    else:
        d = 0.0
        while d < total - 1e-9:
            targets.append(d)
            d += interval_miles
        # Always include the destination. If the last interval point sits on (or a negligible
        # distance from) the destination, snap it instead of creating a near-duplicate checkpoint.
        remainder = total - targets[-1] if targets else 0.0
        snap_threshold = max(1e-6, min(0.5, interval_miles * 0.02))
        if targets and remainder < snap_threshold:
            targets[-1] = total
        else:
            targets.append(total)

    checkpoints = []
    for i, target in enumerate(targets):
        lat, lon = _interpolate_point(geometry, cumulative, target)
        fraction = (target / total) if total > 0 else 0.0
        eta = departure_time + timedelta(seconds=duration_seconds * fraction)
        next_target = targets[i + 1] if i + 1 < len(targets) else target
        checkpoints.append({
            "index": i + 1,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "distance_from_origin_miles": round(target, 2),
            "eta_iso": iso_utc(eta),
            "segment_miles": round(max(0.0, next_target - target), 2),
        })
    return checkpoints
