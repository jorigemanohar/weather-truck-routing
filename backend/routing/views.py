"""REST API views for the Weather-Aware Truck Routing backend."""
from datetime import datetime

from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    ForecastQuerySerializer,
    RecommendRequestSerializer,
    RiskAnalyzeRequestSerializer,
    TripInputSerializer,
    WeatherCheckpointsRequestSerializer,
)
from .services.geo import iso_utc
from .services.pipeline import generate_trip_routes
from .services.route_analyzer import analyze_route, recommend_routes
from .services.weather_client import OpenMeteoClient, attach_weather_to_routes


def _checkpoint_to_json(checkpoint):
    output = dict(checkpoint)
    eta = output.get("eta_iso")
    if isinstance(eta, datetime):
        output["eta_iso"] = iso_utc(eta)
    return output


def _normalize_analysis(raw):
    analysis = dict(raw)
    for key in (
        "low_risk_miles", "moderate_risk_miles", "high_risk_miles",
        "severe_risk_miles", "no_travel_miles", "unavailable_miles",
        "total_travel_time_seconds", "total_travel_time_minutes", "total_distance_miles",
    ):
        if key in analysis and analysis[key] is not None:
            analysis[key] = float(analysis[key])
    if analysis.get("avg_risk_score") is not None:
        analysis["avg_risk_score"] = float(analysis["avg_risk_score"])
    return analysis


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok", "service": "weather-truck-routing-api"})


class GenerateRoutesView(APIView):
    """POST /api/routes/generate/ — geocode, fetch three routes, build checkpoints."""

    def post(self, request):
        serializer = TripInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = generate_trip_routes(
            origin_text=data["origin"],
            destination_text=data["destination"],
            departure_datetime=data["departure_datetime"],
            checkpoint_interval_miles=data["checkpoint_interval_miles"],
        )
        return Response(result)


class WeatherCheckpointsView(APIView):
    """POST /api/weather/checkpoints/ — attach arrival-time forecast series to checkpoints."""

    def post(self, request):
        serializer = WeatherCheckpointsRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        routes = [
            {
                "id": route["id"],
                "checkpoints": [dict(cp) for cp in route["checkpoints"]],
            }
            for route in data["routes"]
        ]
        attach_weather_to_routes(routes, window_hours=data["window_hours"])

        return Response({
            "window_hours": data["window_hours"],
            "routes": [
                {
                    "id": route["id"],
                    "checkpoints": [_checkpoint_to_json(cp) for cp in route["checkpoints"]],
                }
                for route in routes
            ],
        })


class AnalyzeRiskView(APIView):
    """POST /api/risk/analyze/ — per-checkpoint risk + per-route distance-weighted metrics."""

    def post(self, request):
        serializer = RiskAnalyzeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        truck_load = data["truck_load_lb"]
        offset = data["forecast_offset_hours"]

        results = []
        for route in data["routes"]:
            analyzed = analyze_route(route, truck_load, offset_hours=offset)
            analysis = analyzed["analysis"]
            results.append({
                "id": route["id"],
                "label": route.get("label") or route["id"],
                "distance_miles": float(route.get("distance_miles") or analysis["total_distance_miles"]),
                "duration_seconds": float(route.get("duration_seconds") or analysis["total_travel_time_seconds"]),
                "checkpoints": [_checkpoint_to_json(cp) for cp in analyzed["checkpoints"]],
                "analysis": analysis,
            })

        return Response({
            "forecast_offset_hours": offset,
            "truck_load_lb": truck_load,
            "routes": results,
        })


class RecommendRouteView(APIView):
    """POST /api/routes/recommend/ — lexicographic route ranking + explanation."""

    def post(self, request):
        serializer = RecommendRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        routes = []
        for route in serializer.validated_data["routes"]:
            routes.append({
                **route,
                "analysis": _normalize_analysis(route["analysis"]),
            })
        return Response(recommend_routes(routes))


class ForecastView(APIView):
    """GET /api/forecast/?latitude=&longitude=&start_date=&end_date= — raw forecast passthrough."""

    def get(self, request):
        serializer = ForecastQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        client = OpenMeteoClient()
        result = client.fetch_forecast(
            data["latitude"], data["longitude"], data["start_date"], data["end_date"]
        )
        return Response(result)
