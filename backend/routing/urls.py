from django.urls import path

from .views import (
    AnalyzeRiskView,
    ForecastView,
    GenerateRoutesView,
    HealthView,
    RecommendRouteView,
    WeatherCheckpointsView,
)

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("routes/generate/", GenerateRoutesView.as_view(), name="routes-generate"),
    path("weather/checkpoints/", WeatherCheckpointsView.as_view(), name="weather-checkpoints"),
    path("risk/analyze/", AnalyzeRiskView.as_view(), name="risk-analyze"),
    path("routes/recommend/", RecommendRouteView.as_view(), name="routes-recommend"),
    path("forecast/", ForecastView.as_view(), name="forecast"),
]
