from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase, override_settings

from routing.exceptions import UpstreamServiceError
from routing.services.osrm_client import METERS_PER_MILE, OSRMClient
from routing.services.pipeline import generate_trip_routes

TEST_SETTINGS = dict(
    ORS_PROFILE="driving-hgv",
    ORS_FALLBACK_PROFILE="driving-car",
    OSRM_BASE_URL="https://router.project-osrm.org",
    NOMINATIM_BASE_URL="https://nominatim.openstreetmap.org",
    UPSTREAM_HTTP_TIMEOUT_SECONDS=5,
)

DEPARTURE = datetime(2026, 12, 17, 16, 30, tzinfo=timezone.utc)


def _response(status=200, payload=None, text=""):
    response = MagicMock()
    response.status_code = status
    response.text = text
    if payload is not None:
        response.json.return_value = payload
    else:
        response.json.side_effect = ValueError("no json body")
    return response


def _osrm_payload(distance_m, duration_s, mid):
    return {
        "code": "Ok",
        "routes": [{
            "distance": distance_m,
            "duration": duration_s,
            "geometry": {"coordinates": [[80.0, 14.4], mid, [80.2, 13.1]]},
        }],
    }


@override_settings(**TEST_SETTINGS)
class OSRMClientTests(SimpleTestCase):
    @patch.object(requests.Session, "request")
    def test_geocode_uses_nominatim_and_maps_result(self, request):
        request.return_value = _response(payload=[{
            "lat": "14.4493717",
            "lon": "79.9873763",
            "display_name": "Nellore, Andhra Pradesh, India",
        }])
        client = OSRMClient()

        result = client.geocode("nellore")

        args, kwargs = request.call_args
        self.assertEqual(args[0], "GET")
        self.assertEqual(args[1], "https://nominatim.openstreetmap.org/search")
        self.assertEqual(kwargs["params"]["q"], "nellore")
        self.assertEqual(kwargs["params"]["format"], "json")
        self.assertIn("WeatherRoute", kwargs["headers"]["User-Agent"])
        self.assertEqual(result, {
            "label": "Nellore, Andhra Pradesh, India",
            "lat": 14.4493717,
            "lon": 79.9873763,
        })

    @patch.object(requests.Session, "request")
    def test_geocode_without_results_raises_upstream_error(self, request):
        request.return_value = _response(payload=[])
        with self.assertRaises(UpstreamServiceError) as ctx:
            OSRMClient().geocode("Nowhere At All")
        self.assertIn("Could not find a location", str(ctx.exception))
        self.assertEqual(ctx.exception.service, "openstreetmap")

    @patch.object(requests.Session, "request")
    def test_directions_parse_osrm_geojson_and_add_detours(self, request):
        request.side_effect = [
            _response(payload=_osrm_payload(175000, 8600, [80.05, 13.8])),
            _response(payload=_osrm_payload(182000, 9000, [80.25, 13.85])),
            _response(payload=_osrm_payload(184000, 9300, [79.85, 13.75])),
        ]
        client = OSRMClient()

        result = client.get_routes({"lat": 14.44, "lon": 79.99}, {"lat": 13.08, "lon": 80.27})

        self.assertEqual(request.call_count, 3)
        first_args, first_kwargs = request.call_args_list[0]
        self.assertEqual(
            first_args[1],
            "https://router.project-osrm.org/route/v1/driving/79.99,14.44;80.27,13.08",
        )
        self.assertEqual(first_kwargs["params"]["alternatives"], "true")
        self.assertEqual(first_kwargs["params"]["geometries"], "geojson")
        self.assertNotIn("alternatives", request.call_args_list[1][1]["params"])
        self.assertEqual(result["profile_used"], "osrm-driving")
        self.assertEqual(len(result["routes"]), 3)
        self.assertAlmostEqual(result["routes"][0]["distance_miles"], 175000 / METERS_PER_MILE, places=3)
        self.assertEqual(result["routes"][0]["geometry"][0], [14.4, 80.0])

    @patch.object(requests.Session, "request")
    def test_osrm_error_code_raises_upstream_error(self, request):
        request.return_value = _response(payload={"code": "NoRoute", "message": "Impossible route"})
        with self.assertRaises(UpstreamServiceError) as ctx:
            OSRMClient().get_routes({"lat": 14.44, "lon": 79.99}, {"lat": 13.08, "lon": 80.27})
        self.assertIn("Impossible route", str(ctx.exception))
        self.assertEqual(ctx.exception.service, "openstreetmap")


@override_settings(**TEST_SETTINGS)
class FallbackPipelineTests(SimpleTestCase):
    @patch("routing.services.pipeline.OSRMClient")
    @patch("routing.services.pipeline.ORSClient")
    def test_falls_back_to_osm_when_ors_key_rejected(self, ors_cls, osrm_cls):
        ors = ors_cls.return_value
        auth_error = UpstreamServiceError(
            "OpenRouteService rejected the API key (check ORS_API_KEY)", service="openrouteservice", status_code=403
        )
        ors.geocode.side_effect = auth_error
        ors.get_routes.side_effect = auth_error
        osrm = osrm_cls.return_value
        osrm.geocode.side_effect = lambda q: {
            "label": "Nellore" if "nellore" in q else "Chennai",
            "lat": 14.44 if "nellore" in q else 13.08,
            "lon": 79.99 if "nellore" in q else 80.27,
        }
        osrm.get_routes.return_value = {
            "profile_used": "osrm-driving",
            "routes": [{
                "geometry": [[14.44, 79.99], [13.8, 80.1], [13.08, 80.27]],
                "distance_miles": 108.4,
                "duration_seconds": 8600.0,
            }],
        }

        result = generate_trip_routes("nellore", "chennai", DEPARTURE, 25)

        self.assertEqual(result["profile_used"], "osrm-driving")
        self.assertEqual(result["origin"]["label"], "Nellore")
        self.assertEqual(result["destination"]["label"], "Chennai")
        self.assertEqual(len(result["routes"]), 1)
        self.assertEqual(result["routes"][0]["id"], "route-1")
        self.assertGreater(len(result["routes"][0]["checkpoints"]), 1)
        osrm.get_routes.assert_called_once()

    @patch("routing.services.pipeline.OSRMClient")
    @patch("routing.services.pipeline.ORSClient")
    def test_unknown_place_error_is_not_masked_by_fallback(self, ors_cls, osrm_cls):
        ors_cls.return_value.geocode.side_effect = UpstreamServiceError(
            "Could not find a location for 'Nowhere At All'", service="openrouteservice"
        )
        with self.assertRaises(UpstreamServiceError) as ctx:
            generate_trip_routes("Nowhere At All", "Chennai", DEPARTURE, 25)
        self.assertEqual(ctx.exception.service, "openrouteservice")
        osrm_cls.assert_not_called()
