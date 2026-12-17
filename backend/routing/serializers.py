"""DRF serializers: request validation for all API endpoints."""
from datetime import datetime

from rest_framework import serializers


class AwareDateTimeField(serializers.DateTimeField):
    """DateTimeField that rejects naive ISO-8601 input instead of assuming UTC."""

    def to_internal_value(self, value):
        if isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            except ValueError:
                parsed = None
            if parsed is not None and parsed.tzinfo is None:
                raise serializers.ValidationError(
                    "departure_datetime must include a timezone offset (ISO 8601, e.g. 2026-12-17T08:00:00Z)."
                )
        return super().to_internal_value(value)

REQUIRED_ANALYSIS_FIELDS = (
    "has_no_travel",
    "severe_risk_miles",
    "high_risk_miles",
    "no_travel_miles",
    "avg_risk_score",
    "max_risk_level",
    "total_travel_time_seconds",
    "total_travel_time_minutes",
    "total_distance_miles",
)


class TripInputSerializer(serializers.Serializer):
    origin = serializers.CharField(min_length=2, max_length=200, trim_whitespace=True)
    destination = serializers.CharField(min_length=2, max_length=200, trim_whitespace=True)
    departure_datetime = AwareDateTimeField()
    truck_load_lb = serializers.FloatField(min_value=1, max_value=200000)
    checkpoint_interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate(self, attrs):
        if attrs["origin"].strip().lower() == attrs["destination"].strip().lower():
            raise serializers.ValidationError({"destination": "Origin and destination must be different."})
        return attrs


class CheckpointInputSerializer(serializers.Serializer):
    index = serializers.IntegerField(min_value=1)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    distance_from_origin_miles = serializers.FloatField(min_value=0)
    eta_iso = serializers.DateTimeField()
    segment_miles = serializers.FloatField(min_value=0, default=0.0)


class RouteCheckpointsSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=64)
    checkpoints = CheckpointInputSerializer(many=True, allow_empty=False)


class WeatherCheckpointsRequestSerializer(serializers.Serializer):
    routes = RouteCheckpointsSerializer(many=True, allow_empty=False)
    window_hours = serializers.IntegerField(min_value=0, max_value=48, default=48)

    def validate_routes(self, routes):
        ids = [route["id"] for route in routes]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Route ids must be unique.")
        total = sum(len(route["checkpoints"]) for route in routes)
        if total > 3000:
            raise serializers.ValidationError("Too many checkpoints in one request (max 3000).")
        return routes


class WeatherPointSerializer(serializers.Serializer):
    time_iso = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    available = serializers.BooleanField(default=False)
    wind_mph = serializers.FloatField(required=False, allow_null=True, min_value=0)
    rain_in_hr = serializers.FloatField(required=False, allow_null=True, min_value=0)
    snow_in_hr = serializers.FloatField(required=False, allow_null=True, min_value=0)


class WeatherSeriesSerializer(serializers.Serializer):
    start_iso = serializers.CharField(required=False, allow_blank=True)
    step_hours = serializers.IntegerField(required=False, default=1, min_value=1)
    window_hours = serializers.IntegerField(required=False, min_value=0)
    points = WeatherPointSerializer(many=True)


class RiskCheckpointSerializer(CheckpointInputSerializer):
    segment_miles = serializers.FloatField(min_value=0, required=False, allow_null=True, default=None)
    weather = WeatherPointSerializer(required=False, allow_null=True)
    series = WeatherSeriesSerializer(required=False, allow_null=True)


class RouteRiskRequestSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=64)
    label = serializers.CharField(max_length=100, required=False, allow_blank=True)
    distance_miles = serializers.FloatField(required=False, min_value=0)
    duration_seconds = serializers.FloatField(required=False, min_value=0)
    checkpoints = RiskCheckpointSerializer(many=True, allow_empty=False)


class RiskAnalyzeRequestSerializer(serializers.Serializer):
    routes = RouteRiskRequestSerializer(many=True, allow_empty=False)
    truck_load_lb = serializers.FloatField(min_value=1, max_value=200000)
    forecast_offset_hours = serializers.IntegerField(min_value=0, max_value=48, default=0)

    def validate_routes(self, routes):
        ids = [route["id"] for route in routes]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Route ids must be unique.")
        return routes


class RouteRecommendationInputSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=64)
    label = serializers.CharField(max_length=100, required=False, allow_blank=True)
    distance_miles = serializers.FloatField(required=False, min_value=0)
    duration_seconds = serializers.FloatField(required=False, min_value=0)
    analysis = serializers.DictField()

    def validate_analysis(self, value):
        missing = [field for field in REQUIRED_ANALYSIS_FIELDS if field not in value]
        if missing:
            raise serializers.ValidationError(
                f"analysis is missing required fields: {', '.join(missing)}"
            )
        if not isinstance(value.get("has_no_travel"), bool):
            raise serializers.ValidationError("analysis.has_no_travel must be a boolean.")
        numeric_fields = (
            "severe_risk_miles", "high_risk_miles", "no_travel_miles",
            "total_travel_time_seconds", "total_travel_time_minutes", "total_distance_miles",
        )
        for field in numeric_fields:
            try:
                float(value[field])
            except (TypeError, ValueError):
                raise serializers.ValidationError(f"analysis.{field} must be numeric.")
        if value.get("avg_risk_score") is not None:
            try:
                float(value["avg_risk_score"])
            except (TypeError, ValueError):
                raise serializers.ValidationError("analysis.avg_risk_score must be numeric or null.")
        return value


class RecommendRequestSerializer(serializers.Serializer):
    routes = RouteRecommendationInputSerializer(many=True, allow_empty=False)

    def validate_routes(self, routes):
        ids = [route["id"] for route in routes]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Route ids must be unique.")
        return routes


class ForecastQuerySerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    start_date = serializers.DateField()
    end_date = serializers.DateField()

    def validate(self, attrs):
        if attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "end_date must be on or after start_date."})
        if (attrs["end_date"] - attrs["start_date"]).days > 15:
            raise serializers.ValidationError({"end_date": "Date range cannot exceed 16 days."})
        return attrs
