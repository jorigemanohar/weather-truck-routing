from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from rest_framework.test import APISimpleTestCase

from routing.exceptions import UpstreamServiceError

DEPARTURE_ISO = "2026-12-17T10:00:00Z"
GEN_URL = "/api/routes/generate/"
WEATHER_URL = "/api/weather/checkpoints/"
RISK_URL = "/api/risk/analyze/"
RECOMMEND_URL = "/api/routes/recommend/"
FORECAST_URL = "/api/forecast/"


class FakeORSClient:
    """Deterministic OpenRouteService stand-in for API tests."""

    def __init__(self, *args, **kwargs):
        pass

    def geocode(self, query):
        mapping = {
            "Origin City": {"label": "Origin City, PA", "lat": 40.0, "lon": -75.0},
            "Dest City": {"label": "Dest City, NJ", "lat": 40.0, "lon": -73.0},
        }
        if query in mapping:
            return dict(mapping[query])
        raise UpstreamServiceError(f"Could not find a location for '{query}'", service="openrouteservice")

    def get_routes(self, origin, destination):
        return {
            "profile_used": "driving-hgv",
            "routes": [
                {
                    "geometry": [[40.0, -75.0], [40.0, -74.0], [40.0, -73.0]],
                    "distance_miles": 105.9,
                    "duration_seconds": 7200.0,
                },
                {
                    "geometry": [[40.0, -75.0], [40.05, -74.0], [40.0, -73.0]],
                    "distance_miles": 108.4,
                    "duration_seconds": 9000.0,
                },
                {
                    "geometry": [[40.0, -75.0], [39.95, -74.0], [40.0, -73.0]],
                    "distance_miles": 108.6,
                    "duration_seconds": 10800.0,
                },
            ],
        }


def _build_hourly(start_date, end_date, weather_fn):
    current = datetime(start_date.year, start_date.month, start_date.day, tzinfo=dt_timezone.utc)
    end = datetime(end_date.year, end_date.month, end_date.day, 23, tzinfo=dt_timezone.utc)
    data = {}
    while current <= end:
        data[current.strftime("%Y-%m-%dT%H:%M")] = weather_fn(current)
        current += timedelta(hours=1)
    return data


class FakeWeatherClient:
    """Deterministic Open-Meteo stand-in: calm conditions everywhere."""

    def __init__(self, *args, **kwargs):
        pass

    @staticmethod
    def weather_fn(hour):
        return {"wind_mph": 12.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}

    def fetch_hourly_series(self, locations, start_date, end_date):
        return [_build_hourly(start_date, end_date, self.weather_fn) for _ in locations]


def _risk_checkpoint(index, wind, rain=0.0, snow=0.0, segment=25.0, distance=0.0):
    return {
        "index": index,
        "lat": 40.0,
        "lon": -75.0 + index * 0.2,
        "distance_from_origin_miles": distance,
        "eta_iso": DEPARTURE_ISO,
        "segment_miles": segment,
        "weather": {
            "available": True,
            "wind_mph": wind,
            "rain_in_hr": rain,
            "snow_in_hr": snow,
        },
    }


@patch("routing.services.weather_client.OpenMeteoClient", FakeWeatherClient)
@patch("routing.services.pipeline.ORSClient", FakeORSClient)
class FullPipelineTests(APISimpleTestCase):
    def _generate_payload(self, **overrides):
        payload = {
            "origin": "Origin City",
            "destination": "Dest City",
            "departure_datetime": DEPARTURE_ISO,
            "truck_load_lb": 20000,
            "checkpoint_interval_miles": 25,
        }
        payload.update(overrides)
        return payload

    def _run_full_plan(self, interval=25, load=20000):
        gen = self.client.post(GEN_URL, self._generate_payload(checkpoint_interval_miles=interval, truck_load_lb=load), format="json")
        self.assertEqual(gen.status_code, 200, gen.content)
        routes = gen.data["routes"]

        weather = self.client.post(
            WEATHER_URL,
            {"routes": [{"id": r["id"], "checkpoints": r["checkpoints"]} for r in routes], "window_hours": 48},
            format="json",
        )
        self.assertEqual(weather.status_code, 200, weather.content)
        weather_by_id = {r["id"]: r["checkpoints"] for r in weather.data["routes"]}
        merged = [{**r, "checkpoints": weather_by_id[r["id"]]} for r in routes]

        risk = self.client.post(
            RISK_URL,
            {"routes": merged, "truck_load_lb": load, "forecast_offset_hours": 0},
            format="json",
        )
        self.assertEqual(risk.status_code, 200, risk.content)
        risk_by_id = {r["id"]: r for r in risk.data["routes"]}
        analyzed = [{**r, **{k: risk_by_id[r["id"]][k] for k in ("checkpoints", "analysis")}} for r in merged]

        recommend = self.client.post(
            RECOMMEND_URL,
            {
                "routes": [
                    {
                        "id": r["id"], "label": r["label"],
                        "distance_miles": r["distance_miles"],
                        "duration_seconds": r["duration_seconds"],
                        "analysis": r["analysis"],
                    }
                    for r in analyzed
                ]
            },
            format="json",
        )
        self.assertEqual(recommend.status_code, 200, recommend.content)
        return gen.data, weather.data, risk.data, recommend.data

    def test_three_alternative_routes_are_generated(self):
        response = self.client.post(GEN_URL, self._generate_payload(), format="json")
        self.assertEqual(response.status_code, 200)
        routes = response.data["routes"]
        self.assertEqual(len(routes), 3)
        self.assertEqual([r["id"] for r in routes], ["route-1", "route-2", "route-3"])
        self.assertEqual(response.data["profile_used"], "driving-hgv")
        for route in routes:
            self.assertGreater(len(route["geometry"]), 1)
            self.assertGreater(route["distance_miles"], 0)
            self.assertGreater(route["duration_seconds"], 0)
            self.assertIn("arrival_time_iso", route)

    def test_arrival_time_equals_departure_plus_duration(self):
        response = self.client.post(GEN_URL, self._generate_payload(), format="json")
        route = response.data["routes"][0]
        self.assertEqual(route["departure_time_iso"], DEPARTURE_ISO)
        self.assertEqual(route["arrival_time_iso"], "2026-12-17T12:00:00Z")  # 10:00Z + 2h

    def test_checkpoints_created_at_selected_interval(self):
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                response = self.client.post(
                    GEN_URL, self._generate_payload(checkpoint_interval_miles=interval), format="json"
                )
                self.assertEqual(response.status_code, 200)
                for route in response.data["routes"]:
                    checkpoints = route["checkpoints"]
                    self.assertEqual(checkpoints[0]["distance_from_origin_miles"], 0.0)
                    for cp in checkpoints[:-1]:
                        self.assertAlmostEqual(cp["distance_from_origin_miles"] % interval, 0.0, delta=0.011)
                    # Spacing strictly respects the interval (except destination remainder).
                    distances = [cp["distance_from_origin_miles"] for cp in checkpoints]
                    for earlier, later in zip(distances, distances[1:]):
                        self.assertLessEqual(later - earlier, interval + 0.01)
                # Smaller interval yields more checkpoints.
        gen_10 = self.client.post(GEN_URL, self._generate_payload(checkpoint_interval_miles=10), format="json")
        gen_50 = self.client.post(GEN_URL, self._generate_payload(checkpoint_interval_miles=50), format="json")
        self.assertGreater(
            len(gen_10.data["routes"][0]["checkpoints"]),
            len(gen_50.data["routes"][0]["checkpoints"]),
        )

    def test_weather_step_attaches_arrival_hour_forecast_series(self):
        gen = self.client.post(GEN_URL, self._generate_payload(), format="json")
        payload = {
            "routes": [{"id": r["id"], "checkpoints": r["checkpoints"]} for r in gen.data["routes"]],
            "window_hours": 48,
        }
        response = self.client.post(WEATHER_URL, payload, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        for route in response.data["routes"]:
            for cp in route["checkpoints"]:
                self.assertTrue(cp["weather"]["available"])
                self.assertEqual(cp["weather"]["wind_mph"], 12.0)
                self.assertEqual(len(cp["series"]["points"]), 49)
                # Series starts at the checkpoint arrival hour (floored).
                self.assertTrue(cp["series"]["start_iso"].endswith(":00:00Z"))
                self.assertEqual(cp["weather"]["time_iso"], cp["series"]["points"][0]["time_iso"])

    def test_complete_plan_flow_recommends_shortest_when_risk_ties(self):
        gen_data, weather_data, risk_data, recommend_data = self._run_full_plan()
        self.assertEqual(len(risk_data["routes"]), 3)
        for route in risk_data["routes"]:
            analysis = route["analysis"]
            self.assertFalse(analysis["has_no_travel"])
            self.assertEqual(analysis["avg_risk_score"], 1.0)
            self.assertEqual(analysis["max_risk_label"], "Low")
            segment_total = sum(cp["segment_miles"] for cp in route["checkpoints"])
            self.assertAlmostEqual(analysis["low_risk_miles"], segment_total, delta=0.1)
            self.assertGreater(analysis["low_risk_miles"], 100.0)
            self.assertTrue(all(cp["final_label"] == "Low" for cp in route["checkpoints"]))
        # All risk metrics tie -> shortest travel time wins -> Route 1 (2h).
        self.assertEqual(recommend_data["recommended_route_id"], "route-1")
        self.assertEqual(recommend_data["ranking"], ["route-1", "route-2", "route-3"])
        self.assertEqual(len(recommend_data["comparison"]), 3)
        self.assertIsInstance(recommend_data["reason"], str)
        self.assertIn("Route 1", recommend_data["reason"])
        self.assertTrue(recommend_data["comparison"][0]["is_recommended"])

    def test_risk_endpoint_applies_load_rules_and_offset(self):
        route = {
            "id": "route-1",
            "label": "Route 1",
            "distance_miles": 50.0,
            "duration_seconds": 3600.0,
            "checkpoints": [
                _risk_checkpoint(1, wind=47, segment=25, distance=0),
                _risk_checkpoint(2, wind=47, segment=25, distance=25),
            ],
        }
        light = self.client.post(RISK_URL, {"routes": [route], "truck_load_lb": 20000}, format="json")
        heavy = self.client.post(RISK_URL, {"routes": [route], "truck_load_lb": 35000}, format="json")
        self.assertEqual(light.status_code, 200)
        self.assertEqual(light.data["routes"][0]["analysis"]["max_risk_label"], "Severe")
        self.assertEqual(heavy.data["routes"][0]["analysis"]["max_risk_label"], "No Travel")
        self.assertTrue(heavy.data["routes"][0]["analysis"]["has_no_travel"])
        self.assertEqual(heavy.data["routes"][0]["analysis"]["no_travel_miles"], 50.0)

    def test_risk_endpoint_reports_unavailable_forecast(self):
        route = {
            "id": "route-1",
            "label": "Route 1",
            "distance_miles": 50.0,
            "duration_seconds": 3600.0,
            "checkpoints": [
                {
                    "index": 1, "lat": 40.0, "lon": -75.0,
                    "distance_from_origin_miles": 0.0, "eta_iso": DEPARTURE_ISO,
                    "segment_miles": 25.0,
                    "weather": {"available": False, "wind_mph": None, "rain_in_hr": None, "snow_in_hr": None},
                },
                {
                    "index": 2, "lat": 40.0, "lon": -74.0,
                    "distance_from_origin_miles": 25.0, "eta_iso": DEPARTURE_ISO,
                    "segment_miles": 25.0,
                    "weather": {"available": False, "wind_mph": None, "rain_in_hr": None, "snow_in_hr": None},
                },
            ],
        }
        response = self.client.post(RISK_URL, {"routes": [route], "truck_load_lb": 20000}, format="json")
        self.assertEqual(response.status_code, 200)
        analysis = response.data["routes"][0]["analysis"]
        self.assertEqual(analysis["unavailable_miles"], 50.0)
        self.assertIsNone(analysis["avg_risk_score"])
        self.assertEqual(response.data["routes"][0]["checkpoints"][0]["final_label"], "Unavailable")

    def test_recommend_endpoint_never_prefers_no_travel_route(self):
        analysis_tpl = {
            "total_distance_miles": 100.0,
            "total_travel_time_seconds": 3600.0,
            "total_travel_time_minutes": 60.0,
            "checkpoint_count": 4,
            "available_checkpoint_count": 4,
            "low_risk_miles": 0.0,
            "moderate_risk_miles": 0.0,
            "high_risk_miles": 0.0,
            "severe_risk_miles": 0.0,
            "no_travel_miles": 0.0,
            "unavailable_miles": 0.0,
            "avg_risk_score": 1.0,
            "max_risk_level": 1,
            "max_risk_label": "Low",
            "has_no_travel": False,
        }
        unsafe = {
            "id": "route-1", "label": "Route 1", "analysis": {
                **analysis_tpl, "has_no_travel": True, "no_travel_miles": 25.0,
                "max_risk_level": 5, "max_risk_label": "No Travel",
            },
        }
        safe = {
            "id": "route-2", "label": "Route 2", "analysis": {
                **analysis_tpl, "severe_risk_miles": 30.0, "high_risk_miles": 20.0,
                "avg_risk_score": 3.4, "max_risk_level": 4, "max_risk_label": "Severe",
                "total_travel_time_seconds": 9000.0, "total_travel_time_minutes": 150.0,
            },
        }
        response = self.client.post(RECOMMEND_URL, {"routes": [unsafe, safe]}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["recommended_route_id"], "route-2")
        self.assertEqual(response.data["unsafe_route_ids"], ["route-1"])
        self.assertIn("No Travel", response.data["reason"])

    def test_trip_input_validation_errors(self):
        base = self._generate_payload()
        bad_cases = [
            ({**base, "origin": ""}, "origin"),
            ({**base, "truck_load_lb": 0}, "truck_load_lb"),
            ({**base, "truck_load_lb": "heavy"}, "truck_load_lb"),
            ({**base, "checkpoint_interval_miles": 30}, "checkpoint_interval_miles"),
            ({**base, "departure_datetime": "2026-12-17T10:00:00"}, "departure_datetime"),  # naive
            ({**base, "departure_datetime": "not-a-date"}, "departure_datetime"),
            ({**base, "destination": "origin city"}, "destination"),  # same as origin
        ]
        for payload, field in bad_cases:
            with self.subTest(field=field, value=payload.get(field)):
                response = self.client.post(GEN_URL, payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data)

    def test_unknown_place_returns_502_with_detail(self):
        response = self.client.post(GEN_URL, self._generate_payload(origin="Nowhere At All"), format="json")
        self.assertEqual(response.status_code, 502)
        self.assertIn("detail", response.data)
        self.assertEqual(response.data["service"], "openrouteservice")

    def test_weather_and_risk_step_validation_errors(self):
        bad_weather = self.client.post(WEATHER_URL, {"routes": []}, format="json")
        self.assertEqual(bad_weather.status_code, 400)

        bad_risk = self.client.post(RISK_URL, {"routes": [{"id": "r1", "checkpoints": []}], "truck_load_lb": 1000}, format="json")
        self.assertEqual(bad_risk.status_code, 400)

        bad_offset = self.client.post(
            RISK_URL,
            {"routes": [{"id": "r1", "checkpoints": [_risk_checkpoint(1, 10)]}], "truck_load_lb": 1000, "forecast_offset_hours": 99},
            format="json",
        )
        self.assertEqual(bad_offset.status_code, 400)

        missing_analysis = self.client.post(
            RECOMMEND_URL, {"routes": [{"id": "r1", "analysis": {"has_no_travel": False}}]}, format="json"
        )
        self.assertEqual(missing_analysis.status_code, 400)

    def test_health_endpoint(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ok")


class ForecastEndpointTests(APISimpleTestCase):
    @patch("routing.views.OpenMeteoClient")
    def test_forecast_passthrough(self, mock_client_cls):
        mock_client_cls.return_value.fetch_forecast.return_value = {
            "latitude": 40.0,
            "longitude": -75.0,
            "start_date": "2026-12-17",
            "end_date": "2026-12-17",
            "units": {"wind": "mph", "rain": "in/hr", "snowfall": "in/hr"},
            "hourly": [{"time_iso": "2026-12-17T00:00:00Z", "available": True, "wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}],
        }
        response = self.client.get(
            FORECAST_URL,
            {"latitude": 40.0, "longitude": -75.0, "start_date": "2026-12-17", "end_date": "2026-12-17"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["hourly"][0]["wind_mph"], 10.0)
        mock_client_cls.return_value.fetch_forecast.assert_called_once_with(
            40.0, -75.0, date(2026, 12, 17), date(2026, 12, 17)
        )

    def test_forecast_query_validation(self):
        missing = self.client.get(FORECAST_URL, {"latitude": 40.0})
        self.assertEqual(missing.status_code, 400)
        reversed_dates = self.client.get(
            FORECAST_URL,
            {"latitude": 40.0, "longitude": -75.0, "start_date": "2026-12-18", "end_date": "2026-12-17"},
        )
        self.assertEqual(reversed_dates.status_code, 400)
        too_long = self.client.get(
            FORECAST_URL,
            {"latitude": 40.0, "longitude": -75.0, "start_date": "2026-12-01", "end_date": "2026-12-31"},
        )
        self.assertEqual(too_long.status_code, 400)

    @patch("routing.views.OpenMeteoClient")
    def test_upstream_failure_returns_502(self, mock_client_cls):
        mock_client_cls.return_value.fetch_forecast.side_effect = UpstreamServiceError(
            "Open-Meteo request timed out", service="open-meteo"
        )
        response = self.client.get(
            FORECAST_URL,
            {"latitude": 40.0, "longitude": -75.0, "start_date": "2026-12-17", "end_date": "2026-12-17"},
        )
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.data["service"], "open-meteo")
