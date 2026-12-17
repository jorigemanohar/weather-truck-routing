"""Weather and load-based risk classification engine.

Exact thresholds from the product specification:

Wind (mph)   : <25 Low | 25–34 Moderate | 35–44 High | 45–54 Severe | >=55 No Travel
Rain (in/hr) : <0.10 Low | 0.10–0.25 Moderate | >0.25–0.50 High | >0.50–1.00 Severe | >1.00 No Travel
Snow (in/hr) : <0.5 Low | 0.5–1.0 Moderate | >1.0–2.0 High | >2.0–3.0 Severe | >3.0 No Travel

Boundary rule: at an exact upper boundary the lower category is retained until the next
category's threshold is reached (so rain 0.25 is Moderate, 0.26 is High; rain 0.50 is
High, 0.51 is Severe).

Load-based rules (applied on top of weather risk):
  - Wind >= 55 mph                          -> No Travel for all truck loads
  - Wind 45–54 mph AND load > 30,000 lb     -> No Travel
  - Wind 35–44 mph AND load > 40,000 lb     -> Severe

Final checkpoint risk = highest applicable risk across wind, rain, snow and load rules.
"""
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 1
    MODERATE = 2
    HIGH = 3
    SEVERE = 4
    NO_TRAVEL = 5


RISK_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


def risk_label(level):
    if level is None:
        return None
    return RISK_LABELS[RiskLevel(int(level))]


def classify_wind(wind_mph):
    """Wind speed in mph -> RiskLevel."""
    wind_mph = float(wind_mph)
    if wind_mph < 25:
        return RiskLevel.LOW
    if wind_mph < 35:
        return RiskLevel.MODERATE
    if wind_mph < 45:
        return RiskLevel.HIGH
    if wind_mph < 55:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def classify_rain(rain_in_hr):
    """Rainfall intensity in inches/hour -> RiskLevel."""
    rain = float(rain_in_hr)
    if rain < 0.10:
        return RiskLevel.LOW
    if rain <= 0.25:
        return RiskLevel.MODERATE
    if rain <= 0.50:
        return RiskLevel.HIGH
    if rain <= 1.00:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def classify_snow(snow_in_hr):
    """Snowfall intensity in inches/hour -> RiskLevel."""
    snow = float(snow_in_hr)
    if snow < 0.5:
        return RiskLevel.LOW
    if snow <= 1.0:
        return RiskLevel.MODERATE
    if snow <= 2.0:
        return RiskLevel.HIGH
    if snow <= 3.0:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def load_rule_risk(wind_mph, truck_load_lb):
    """Additional risk caused purely by truck load interacting with wind."""
    wind_mph = float(wind_mph)
    truck_load_lb = float(truck_load_lb)
    if wind_mph >= 55:
        return RiskLevel.NO_TRAVEL
    if 45 <= wind_mph < 55 and truck_load_lb > 30000:
        return RiskLevel.NO_TRAVEL
    if 35 <= wind_mph < 45 and truck_load_lb > 40000:
        return RiskLevel.SEVERE
    return RiskLevel.LOW


def evaluate_checkpoint(wind_mph, rain_in_hr, snow_in_hr, truck_load_lb):
    """Classify one checkpoint; final risk is the max of all applicable rules."""
    wind_risk = classify_wind(wind_mph)
    rain_risk = classify_rain(rain_in_hr)
    snow_risk = classify_snow(snow_in_hr)
    load_risk = load_rule_risk(wind_mph, truck_load_lb)

    final = max(wind_risk, rain_risk, snow_risk, load_risk)

    natural = {"wind": wind_risk, "rain": rain_risk, "snow": snow_risk}
    drivers = [name for name, risk in natural.items() if risk == final]
    if load_risk == final and load_risk > wind_risk:
        drivers.append("load")

    return {
        "wind_risk": int(wind_risk),
        "wind_risk_label": risk_label(wind_risk),
        "rain_risk": int(rain_risk),
        "rain_risk_label": risk_label(rain_risk),
        "snow_risk": int(snow_risk),
        "snow_risk_label": risk_label(snow_risk),
        "load_risk": int(load_risk),
        "load_risk_label": risk_label(load_risk),
        "final_risk": int(final),
        "final_label": risk_label(final),
        "drivers": drivers,
    }
