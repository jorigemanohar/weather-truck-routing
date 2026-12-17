from datetime import date, datetime, timedelta, timezone as dt_timezone

from django.test import SimpleTestCase

from routing.services.weather_client import OpenMeteoClient, attach_weather_to_routes


def _hour_key(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def _make_route(eta_list, lat=40.0, lon=-75.0, segments=None):
    checkpoints = []
    for i, eta in enumerate(eta_list):
        checkpoints.append({
            "index": i + 1,
            "lat": lat,
            "lon": lon,
            "distance_from_origin_miles": float(i * 25),
            "eta_iso": eta,
            "segment_miles": segments[i] if segments else 25.0,
        })
    return {"id": "route-1", "checkpoints": checkpoints}


class FakeMeteoClient:
    """Deterministic stand-in for OpenMeteoClient used ONLY inside unit tests."""

    def __init__(self, hourly_factory):
        self.hourly_factory = hourly_factory
        self.calls = []

    def fetch_hourly_series(self, locations, start_date, end_date):
        self.calls.append((list(locations), start_date, end_date))
        return [self.hourly_factory(lat, lon, start_date, end_date) for lat, lon in locations]


def _all_hours(start_date, end_date, weather_fn):
    current = datetime(start_date.year, start_date.month, start_date.day, tzinfo=dt_timezone.utc)
    end = datetime(end_date.year, end_date.month, end_date.day, 23, tzinfo=dt_timezone.utc)
    data = {}
    while current <= end:
        data[_hour_key(current)] = weather_fn(current)
        current += timedelta(hours=1)
    return data


class ParseHourlyBlockTests(SimpleTestCase):
    def test_units_are_converted_to_mph_and_inches_per_hour(self):
        hourly = {
            "time": ["2026-12-17T10:00", "2026-12-17T11:00", "2026-12-17T12:00"],
            "wind_speed_10m": [25.4, 60.0, None],
            "rain": [25.4, 12.7, 0.0],          # mm -> inches
            "snowfall": [2.54, 5.08, 0.0],      # cm -> inches
        }
        parsed = OpenMeteoClient._parse_hourly_block(hourly)
        self.assertEqual(parsed["2026-12-17T10:00"]["wind_mph"], 25.4)
        self.assertAlmostEqual(parsed["2026-12-17T10:00"]["rain_in_hr"], 1.0, places=3)
        self.assertAlmostEqual(parsed["2026-12-17T10:00"]["snow_in_hr"], 1.0, places=3)
        # Missing values are omitted -> stored as unavailable.
        self.assertNotIn("2026-12-17T12:00", parsed)


class AttachWeatherTests(SimpleTestCase):
    def test_weather_matches_checkpoint_arrival_hour_not_departure(self):
        # Weather is awful from 12:00 UTC onwards; trip departs 10:00 UTC for 4h.
        # Checkpoint ETAs: 10:00 (slot 0), 10:56, 11:53, 12:50, 14:00.
        etas = [
            "2026-12-17T10:00:00Z",
            "2026-12-17T10:56:00Z",
            "2026-12-17T11:53:00Z",
            "2026-12-17T12:50:00Z",
            "2026-12-17T14:00:00Z",
        ]

        def weather_fn(hour):
            if hour.hour >= 12:
                return {"wind_mph": 60.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}
            return {"wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}

        client = FakeMeteoClient(
            lambda lat, lon, s, e: _all_hours(s, e, weather_fn)
        )
        routes = attach_weather_to_routes([_make_route(etas)], window_hours=48, client=client)
        checkpoints = routes[0]["checkpoints"]

        self.assertEqual(checkpoints[0]["weather"]["wind_mph"], 10.0)   # 10:00
        self.assertEqual(checkpoints[1]["weather"]["wind_mph"], 10.0)   # 10:56 -> hour 10
        self.assertEqual(checkpoints[2]["weather"]["wind_mph"], 10.0)   # 11:53 -> hour 11
        self.assertEqual(checkpoints[3]["weather"]["wind_mph"], 60.0)   # 12:50 -> hour 12
        self.assertEqual(checkpoints[4]["weather"]["wind_mph"], 60.0)   # 14:00

    def test_series_has_49_hourly_points_starting_at_arrival_hour_floor(self):
        etas = ["2026-12-17T10:20:00Z", "2026-12-17T12:20:00Z"]
        client = FakeMeteoClient(
            lambda lat, lon, s, e: _all_hours(
                s, e, lambda h: {"wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}
            )
        )
        routes = attach_weather_to_routes([_make_route(etas)], window_hours=48, client=client)
        for cp, expected_start in zip(routes[0]["checkpoints"], ["2026-12-17T10:00:00Z", "2026-12-17T12:00:00Z"]):
            series = cp["series"]
            self.assertEqual(series["start_iso"], expected_start)
            self.assertEqual(len(series["points"]), 49)
            self.assertTrue(series["points"][0]["available"])
            self.assertEqual(series["points"][0]["time_iso"], expected_start)

    def test_weather_series_aligns_with_slider_offset(self):
        # Rain ramps up over time so we can verify slider offset indexing.
        def weather_fn(hour):
            return {
                "wind_mph": 10.0,
                "rain_in_hr": 0.15 if hour.hour >= 15 else 0.0,
                "snow_in_hr": 0.0,
            }

        client = FakeMeteoClient(lambda lat, lon, s, e: _all_hours(s, e, weather_fn))
        routes = attach_weather_to_routes(
            [_make_route(["2026-12-17T14:00:00Z"])], window_hours=48, client=client
        )
        points = routes[0]["checkpoints"][0]["series"]["points"]
        self.assertEqual(points[0]["rain_in_hr"], 0.0)    # 14:00
        self.assertEqual(points[1]["rain_in_hr"], 0.15)   # 15:00 (offset +1h)

    def test_unavailable_hours_are_marked_not_fabricated(self):
        # Only provide hours up to 2026-12-17T14:00; later hours must be unavailable.
        limited = _all_hours(
            date(2026, 12, 17), date(2026, 12, 17),
            lambda h: {"wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
        )
        limited = {k: v for k, v in limited.items() if k <= "2026-12-17T14:00"}
        client = FakeMeteoClient(lambda lat, lon, s, e: limited)
        routes = attach_weather_to_routes(
            [_make_route(["2026-12-17T14:00:00Z"])], window_hours=48, client=client
        )
        points = routes[0]["checkpoints"][0]["series"]["points"]
        self.assertTrue(points[0]["available"])
        self.assertFalse(points[1]["available"])
        self.assertIsNone(points[1]["wind_mph"])
        self.assertIsNone(points[1]["rain_in_hr"])
        self.assertIsNone(points[1]["snow_in_hr"])

    def test_trip_beyond_forecast_horizon_does_not_call_api(self):
        far_future = (datetime.now(dt_timezone.utc) + timedelta(days=40)).strftime("%Y-%m-%dT10:00:00Z")
        client = FakeMeteoClient(lambda lat, lon, s, e: {})
        routes = attach_weather_to_routes(
            [_make_route([far_future])], window_hours=48, client=client
        )
        self.assertEqual(client.calls, [])
        cp = routes[0]["checkpoints"][0]
        self.assertFalse(cp["weather"]["available"])
        self.assertIsNone(cp["weather"]["wind_mph"])
        self.assertEqual(len(cp["series"]["points"]), 49)
        self.assertFalse(any(p["available"] for p in cp["series"]["points"]))

    def test_batches_locations_and_uses_cache_keys(self):
        etas = ["2026-12-17T10:00:00Z", "2026-12-17T11:00:00Z"]
        route_a = _make_route(etas, lat=40.0, lon=-75.0)
        route_b = _make_route(etas, lat=41.0, lon=-74.0)
        client = FakeMeteoClient(
            lambda lat, lon, s, e: _all_hours(
                s, e, lambda h: {"wind_mph": 12.0 + lat % 10, "rain_in_hr": 0.0, "snow_in_hr": 0.0}
            )
        )
        routes = attach_weather_to_routes([route_a, route_b], window_hours=48, client=client)
        self.assertEqual(len(client.calls), 1)  # one batched fetch for all locations
        locations = client.calls[0][0]
        self.assertEqual(len(locations), 2)
        self.assertNotEqual(
            routes[0]["checkpoints"][0]["weather"]["wind_mph"],
            routes[1]["checkpoints"][0]["weather"]["wind_mph"],
        )
