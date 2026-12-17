from unittest.mock import MagicMock, patch

import requests
from django.conf import settings
from django.test import SimpleTestCase, override_settings

from routing.exceptions import UpstreamServiceError
from routing.services.ors_client import ORSClient

TEST_SETTINGS = dict(
    ORS_API_KEY="test-key",
    ORS_BASE_URL="https://api.heigit.org",
    ORS_PROFILE="driving-hgv",
    ORS_FALLBACK_PROFILE="driving-car",
    UPSTREAM_HTTP_TIMEOUT_SECONDS=5,
)


def _response(status=200, payload=None, text=""):
    response = MagicMock()
    response.status_code = status
    response.text = text
    if payload is not None:
        response.json.return_value = payload
    else:
        response.json.side_effect = ValueError("no json body")
    return response


class ORSHostConfigurationTests(SimpleTestCase):
    def test_default_base_url_is_heigit_unified_host(self):
        self.assertEqual(settings.ORS_BASE_URL, "https://api.heigit.org")

    @override_settings(**{**TEST_SETTINGS, "ORS_BASE_URL": "https://api.heigit.org/"})
    def test_trailing_slash_is_stripped(self):
        self.assertEqual(ORSClient().base_url, "https://api.heigit.org")


@override_settings(**TEST_SETTINGS)
class ORSClientEndpointTests(SimpleTestCase):
    @patch.object(requests.Session, "request")
    def test_geocode_uses_heigit_pelias_search_path(self, request):
        request.return_value = _response(payload={
            "features": [{
                "geometry": {"coordinates": [-87.62, 41.87]},
                "properties": {"label": "Chicago, IL, USA"},
            }]
        })
        client = ORSClient()

        result = client.geocode("Chicago, IL")

        args, kwargs = request.call_args
        self.assertEqual(args[0], "GET")
        self.assertEqual(args[1], "https://api.heigit.org/pelias/v1/search")
        self.assertEqual(kwargs["params"]["api_key"], "test-key")
        self.assertEqual(kwargs["params"]["text"], "Chicago, IL")
        self.assertEqual(kwargs["params"]["size"], 1)
        self.assertEqual(result, {"label": "Chicago, IL, USA", "lat": 41.87, "lon": -87.62})

    @patch.object(requests.Session, "request")
    def test_directions_use_heigit_openrouteservice_path(self, request):
        features = [
            {
                "geometry": {"coordinates": [[-87.62, 41.87], [-87.7 - i * 0.05, 42.4 + i * 0.1], [-87.9, 43.04]]},
                "properties": {"summary": {"distance": 75.2 + i, "duration": 4800.0 + i * 600}},
            }
            for i in range(3)
        ]
        request.return_value = _response(payload={"features": features})
        client = ORSClient()

        result = client.get_routes({"lat": 41.87, "lon": -87.62}, {"lat": 43.04, "lon": -87.9})

        self.assertEqual(request.call_count, 1)
        args, kwargs = request.call_args
        self.assertEqual(args[0], "POST")
        self.assertEqual(
            args[1],
            "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson",
        )
        self.assertEqual(kwargs["headers"]["Authorization"], "test-key")
        self.assertEqual(kwargs["json"]["units"], "mi")
        self.assertIn("alternative_routes", kwargs["json"])
        self.assertEqual(result["profile_used"], "driving-hgv")
        self.assertEqual(len(result["routes"]), 3)
        self.assertEqual(result["routes"][0]["geometry"][0], [41.87, -87.62])
        self.assertEqual(result["routes"][0]["distance_miles"], 75.2)

    @patch.object(requests.Session, "request")
    def test_rejected_key_reports_auth_error_with_upstream_detail(self, request):
        request.return_value = _response(status=403, payload={"error": "Access to this API has been disallowed"})
        client = ORSClient()

        with self.assertRaises(UpstreamServiceError) as ctx:
            client.geocode("Chicago, IL")

        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("rejected the API key", str(ctx.exception))
        self.assertIn("Access to this API has been disallowed", str(ctx.exception))

    @patch.object(requests.Session, "request")
    def test_placeholder_key_is_treated_as_not_configured_without_a_network_call(self, request):
        client = ORSClient(api_key="your_openrouteservice_api_key_here")

        with self.assertRaises(UpstreamServiceError) as ctx:
            client.geocode("Chicago, IL")

        self.assertIn("not configured", str(ctx.exception))
        request.assert_not_called()
