"""Open-Meteo weather client and checkpoint forecast attachment.

Open-Meteo forecast API (no API key required): https://open-meteo.com/en/docs

Units:
  - wind_speed_10m requested natively in mph (`wind_speed_unit=mph`)
  - `rain` arrives in mm per hour   -> divided by 25.4 to get inches/hour
  - `snowfall` arrives in cm per hour -> divided by 2.54 to get inches/hour
Time is always requested in GMT/UTC to keep checkpoint arrival-time matching deterministic.
"""
import logging
from datetime import datetime, timedelta, timezone as dt_timezone

import requests
from django.conf import settings
from django.core.cache import cache

from ..exceptions import UpstreamServiceError
from .geo import iso_utc, parse_iso_datetime

logger = logging.getLogger(__name__)

MM_PER_INCH = 25.4
CM_PER_INCH = 2.54
HOURLY_VARIABLES = "wind_speed_10m,rain,snowfall"
BATCH_SIZE = 50
MAX_FORECAST_DAYS_AHEAD = 15
SLIDER_WINDOW_HOURS = 48


def _floor_hour(dt):
    return dt.astimezone(dt_timezone.utc).replace(minute=0, second=0, microsecond=0)


def _unavailable_point(time_iso):
    return {
        "time_iso": time_iso,
        "available": False,
        "wind_mph": None,
        "rain_in_hr": None,
        "snow_in_hr": None,
    }


class OpenMeteoClient:
    """Open-Meteo client with response caching and graceful missing-data handling."""

    def __init__(self, base_url=None, timeout=None):
        self.base_url = (base_url or settings.OPEN_METEO_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.UPSTREAM_HTTP_TIMEOUT_SECONDS
        self.session = requests.Session()

    def _request(self, url, params):
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.Timeout as exc:
            raise UpstreamServiceError(
                "Open-Meteo request timed out", service="open-meteo"
            ) from exc
        except requests.RequestException as exc:
            raise UpstreamServiceError(
                f"Could not reach Open-Meteo: {exc}", service="open-meteo"
            ) from exc
        if response.status_code >= 400:
            detail = response.text[:200]
            try:
                detail = response.json().get("reason") or detail
            except ValueError:
                pass
            raise UpstreamServiceError(
                f"Open-Meteo error ({response.status_code}): {detail}",
                service="open-meteo",
                status_code=response.status_code,
            )
        try:
            return response.json()
        except ValueError as exc:
            raise UpstreamServiceError(
                "Open-Meteo returned an invalid response", service="open-meteo"
            ) from exc

    @staticmethod
    def _parse_hourly_block(hourly):
        """Convert an hourly block into {hour_key: {wind_mph, rain_in_hr, snow_in_hr}}.

        Hours with any missing value are omitted so callers treat them as unavailable.
        """
        times = (hourly or {}).get("time") or []
        winds = (hourly or {}).get("wind_speed_10m") or []
        rains = (hourly or {}).get("rain") or []
        snows = (hourly or {}).get("snowfall") or []
        result = {}
        for i, raw_time in enumerate(times):
            wind = winds[i] if i < len(winds) else None
            rain_mm = rains[i] if i < len(rains) else None
            snow_cm = snows[i] if i < len(snows) else None
            if wind is None or rain_mm is None or snow_cm is None:
                continue
            key = str(raw_time)[:16]  # "YYYY-MM-DDTHH:MM"
            result[key] = {
                "wind_mph": round(float(wind), 2),
                "rain_in_hr": round(float(rain_mm) / MM_PER_INCH, 4),
                "snow_in_hr": round(float(snow_cm) / CM_PER_INCH, 4),
            }
        return result

    def fetch_hourly_series(self, locations, start_date, end_date):
        """Fetch hourly weather for many (lat, lon) locations, cached per location.

        Returns a list of dicts aligned with `locations`.
        """
        start_key = start_date.isoformat() if hasattr(start_date, "isoformat") else str(start_date)
        end_key = end_date.isoformat() if hasattr(end_date, "isoformat") else str(end_date)

        results = [None] * len(locations)
        pending = []
        for idx, (lat, lon) in enumerate(locations):
            cache_key = f"openmeteo:{lat:.3f}:{lon:.3f}:{start_key}:{end_key}"
            cached = cache.get(cache_key)
            if cached is not None:
                results[idx] = cached
            else:
                pending.append((idx, cache_key, lat, lon))

        for chunk_start in range(0, len(pending), BATCH_SIZE):
            chunk = pending[chunk_start:chunk_start + BATCH_SIZE]
            params = {
                "latitude": ",".join(f"{lat:.4f}" for _, _, lat, _ in chunk),
                "longitude": ",".join(f"{lon:.4f}" for _, _, _, lon in chunk),
                "hourly": HOURLY_VARIABLES,
                "wind_speed_unit": "mph",
                "timezone": "GMT",
                "start_date": start_key,
                "end_date": end_key,
            }
            payload = self._request(f"{self.base_url}/v1/forecast", params)
            blocks = payload if isinstance(payload, list) else [payload]
            if len(blocks) != len(chunk):
                raise UpstreamServiceError(
                    "Open-Meteo returned an unexpected number of locations",
                    service="open-meteo",
                )
            for (out_idx, cache_key, _, _), block in zip(chunk, blocks):
                series = self._parse_hourly_block(block.get("hourly"))
                cache.set(cache_key, series, settings.WEATHER_CACHE_TTL_SECONDS)
                results[out_idx] = series
        return results

    def fetch_forecast(self, latitude, longitude, start_date, end_date):
        """Raw forecast passthrough for GET /api/forecast/ (explicit converted units)."""
        params = {
            "latitude": f"{latitude:.4f}",
            "longitude": f"{longitude:.4f}",
            "hourly": HOURLY_VARIABLES,
            "wind_speed_unit": "mph",
            "timezone": "GMT",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        }
        payload = self._request(f"{self.base_url}/v1/forecast", params)
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        winds = hourly.get("wind_speed_10m") or []
        rains = hourly.get("rain") or []
        snows = hourly.get("snowfall") or []
        entries = []
        for i, raw_time in enumerate(times):
            wind = winds[i] if i < len(winds) else None
            rain_mm = rains[i] if i < len(rains) else None
            snow_cm = snows[i] if i < len(snows) else None
            text = str(raw_time)
            time_iso = text + ":00Z" if len(text) == 16 else text
            if wind is None or rain_mm is None or snow_cm is None:
                entries.append(_unavailable_point(time_iso))
                continue
            entries.append({
                "time_iso": time_iso,
                "available": True,
                "wind_mph": round(float(wind), 2),
                "rain_in_hr": round(float(rain_mm) / MM_PER_INCH, 4),
                "snow_in_hr": round(float(snow_cm) / CM_PER_INCH, 4),
            })
        return {
            "latitude": latitude,
            "longitude": longitude,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "units": {"wind": "mph", "rain": "in/hr", "snowfall": "in/hr"},
            "hourly": entries,
        }


def attach_weather_to_routes(routes, window_hours=SLIDER_WINDOW_HOURS, client=None):
    """Attach hourly forecast series to every checkpoint of every route.

    For each checkpoint:
      - `weather`: conditions at its estimated arrival hour (series slot 0)
      - `series`: hourly points for offsets 0..window_hours starting at floor_hour(eta),
        used by the 0–48h forecast slider (slot k == arrival hour + k hours)

    Hours outside the available Open-Meteo forecast window are marked available=False;
    nothing is fabricated. If the entire trip is beyond the forecast horizon the API is
    not called and all series points are unavailable.
    """
    client = client or OpenMeteoClient()

    pairs = []
    for route in routes:
        for cp in route.get("checkpoints") or []:
            pairs.append(cp)
    if not pairs:
        return routes

    bases = [_floor_hour(parse_iso_datetime(cp["eta_iso"])) for cp in pairs]
    min_base = min(bases)
    max_needed = max(bases) + timedelta(hours=window_hours)
    today = datetime.now(dt_timezone.utc).date()
    horizon = today + timedelta(days=MAX_FORECAST_DAYS_AHEAD)

    weather_maps = {}
    if min_base.date() <= horizon:
        start_date = min_base.date()
        end_date = min(max_needed.date(), horizon)
        location_keys = sorted({(round(float(cp["lat"]), 4), round(float(cp["lon"]), 4)) for cp in pairs})
        series_list = client.fetch_hourly_series(location_keys, start_date, end_date)
        weather_maps = dict(zip(location_keys, series_list))

    for cp, base in zip(pairs, bases):
        location_key = (round(float(cp["lat"]), 4), round(float(cp["lon"]), 4))
        hourly_map = weather_maps.get(location_key, {})
        points = []
        for k in range(window_hours + 1):
            moment = base + timedelta(hours=k)
            values = hourly_map.get(moment.strftime("%Y-%m-%dT%H:%M"))
            if values:
                points.append({
                    "time_iso": iso_utc(moment),
                    "available": True,
                    "wind_mph": values["wind_mph"],
                    "rain_in_hr": values["rain_in_hr"],
                    "snow_in_hr": values["snow_in_hr"],
                })
            else:
                points.append(_unavailable_point(iso_utc(moment)))
        cp["weather"] = dict(points[0])
        cp["series"] = {
            "start_iso": iso_utc(base),
            "step_hours": 1,
            "window_hours": window_hours,
            "points": points,
        }
    return routes
