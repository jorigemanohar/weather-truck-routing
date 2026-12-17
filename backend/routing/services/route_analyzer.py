"""Route risk analysis and lexicographic recommendation engine.

Recommendation priority (strict lexicographic order, no weighted score):
  1. Fewest Severe-risk miles
  2. Fewest High-risk miles
  3. Lowest average risk score
  4. Shortest estimated travel time

Additionally, routes containing No Travel conditions are always ranked behind routes
without No Travel conditions and flagged unsafe.
"""
from .risk_engine import RiskLevel, evaluate_checkpoint, risk_label


def _point_is_usable(point):
    return (
        isinstance(point, dict)
        and point.get("available", True)
        and point.get("wind_mph") is not None
        and point.get("rain_in_hr") is not None
        and point.get("snow_in_hr") is not None
    )


def _select_weather_point(checkpoint, offset_hours):
    """Pick the weather used for a checkpoint at the selected forecast offset.

    With a `series` present (from the weather step), slot `offset_hours` is used.
    Otherwise the checkpoint's own `weather` block is used.
    """
    series = checkpoint.get("series")
    if isinstance(series, dict) and isinstance(series.get("points"), list):
        points = series["points"]
        if 0 <= offset_hours < len(points) and _point_is_usable(points[offset_hours]):
            return points[offset_hours]
        return None
    weather = checkpoint.get("weather")
    if _point_is_usable(weather):
        return weather
    return None


def _segment_miles(checkpoints, position):
    cp = checkpoints[position]
    seg = cp.get("segment_miles")
    if seg is not None:
        return max(0.0, float(seg))
    if position + 1 < len(checkpoints):
        return max(
            0.0,
            float(checkpoints[position + 1]["distance_from_origin_miles"])
            - float(cp["distance_from_origin_miles"]),
        )
    return 0.0


def analyze_route(route, truck_load_lb, offset_hours=0):
    """Evaluate every checkpoint of one route and compute distance-weighted metrics."""
    checkpoints = route.get("checkpoints") or []
    evaluated = []
    bucket_miles = {
        RiskLevel.LOW: 0.0,
        RiskLevel.MODERATE: 0.0,
        RiskLevel.HIGH: 0.0,
        RiskLevel.SEVERE: 0.0,
        RiskLevel.NO_TRAVEL: 0.0,
    }
    unavailable_miles = 0.0
    weighted_sum = 0.0
    weighted_miles = 0.0
    max_risk = None
    available_count = 0
    has_no_travel = False

    for position, cp in enumerate(checkpoints):
        segment = _segment_miles(checkpoints, position)
        point = _select_weather_point(cp, offset_hours)
        item = dict(cp)
        item["segment_miles"] = segment
        item["series"] = cp.get("series")

        if point is None:
            item.update({
                "weather_available": False,
                "weather": {
                    "time_iso": None, "available": False,
                    "wind_mph": None, "rain_in_hr": None, "snow_in_hr": None,
                },
                "wind_risk": None, "wind_risk_label": None,
                "rain_risk": None, "rain_risk_label": None,
                "snow_risk": None, "snow_risk_label": None,
                "load_risk": None, "load_risk_label": None,
                "final_risk": None, "final_label": "Unavailable",
                "drivers": [],
            })
            unavailable_miles += segment
        else:
            evaluation = evaluate_checkpoint(
                point["wind_mph"], point["rain_in_hr"], point["snow_in_hr"], truck_load_lb
            )
            item.update(evaluation)
            item["weather_available"] = True
            item["weather"] = point
            level = RiskLevel(evaluation["final_risk"])
            bucket_miles[level] += segment
            weighted_sum += evaluation["final_risk"] * segment
            weighted_miles += segment
            max_risk = evaluation["final_risk"] if max_risk is None else max(max_risk, evaluation["final_risk"])
            available_count += 1
            if level == RiskLevel.NO_TRAVEL:
                has_no_travel = True
        evaluated.append(item)

    total_distance = float(route.get("distance_miles") or 0.0)
    if total_distance <= 0 and checkpoints:
        total_distance = float(checkpoints[-1].get("distance_from_origin_miles") or 0.0)
    duration_seconds = float(route.get("duration_seconds") or 0.0)
    avg_risk = round(weighted_sum / weighted_miles, 3) if weighted_miles > 0 else None

    analysis = {
        "total_distance_miles": round(total_distance, 2),
        "total_travel_time_seconds": round(duration_seconds, 1),
        "total_travel_time_minutes": round(duration_seconds / 60.0, 1),
        "checkpoint_count": len(checkpoints),
        "available_checkpoint_count": available_count,
        "low_risk_miles": round(bucket_miles[RiskLevel.LOW], 2),
        "moderate_risk_miles": round(bucket_miles[RiskLevel.MODERATE], 2),
        "high_risk_miles": round(bucket_miles[RiskLevel.HIGH], 2),
        "severe_risk_miles": round(bucket_miles[RiskLevel.SEVERE], 2),
        "no_travel_miles": round(bucket_miles[RiskLevel.NO_TRAVEL], 2),
        "unavailable_miles": round(unavailable_miles, 2),
        "avg_risk_score": avg_risk,
        "max_risk_level": max_risk,
        "max_risk_label": risk_label(max_risk),
        "has_no_travel": has_no_travel,
    }
    return {"checkpoints": evaluated, "analysis": analysis}


# ---- Recommendation --------------------------------------------------------
def _sort_key(position, route):
    analysis = route.get("analysis") or {}
    has_no_travel = 1 if analysis.get("has_no_travel") else 0
    avg = analysis.get("avg_risk_score")
    avg_key = float("inf") if avg is None else float(avg)
    duration = analysis.get("total_travel_time_seconds")
    if duration is None:
        duration = route.get("duration_seconds")
    duration_key = float(duration) if duration is not None else float("inf")
    return (
        has_no_travel,
        float(analysis.get("severe_risk_miles") or 0.0),
        float(analysis.get("high_risk_miles") or 0.0),
        avg_key,
        duration_key,
        position,
    )


def _fmt_miles(value):
    return f"{float(value or 0):.1f} mi"


def _fmt_time(analysis):
    minutes = int(round(float(analysis.get("total_travel_time_minutes") or 0)))
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins:02d}m"


def _build_reason(ordered):
    best = ordered[0]
    best_label = best.get("label") or best.get("id")
    a = best["analysis"]

    unsafe = [r for r in ordered if r["analysis"].get("has_no_travel")]
    unsafe_names = [str(r.get("label") or r.get("id")) for r in unsafe]

    if a.get("has_no_travel"):
        return (
            f"Every candidate route includes No Travel conditions. {best_label} ranks first only "
            f"because it minimises exposure (severe-risk miles: {_fmt_miles(a.get('severe_risk_miles'))}, "
            f"high-risk miles: {_fmt_miles(a.get('high_risk_miles'))}). Postpone the trip or change the "
            "departure time — no route currently qualifies as safe."
        )

    reasons = [f"{best_label} is recommended because it avoids No Travel conditions"]
    if unsafe_names:
        verb = "are" if len(unsafe_names) > 1 else "is"
        reasons.append(f"{', '.join(unsafe_names)} {verb} flagged unsafe")

    if len(ordered) > 1:
        runner = ordered[1]
        runner_label = runner.get("label") or runner.get("id")
        b = runner["analysis"]
        if b.get("has_no_travel"):
            pass  # already explained above
        elif round(float(a.get("severe_risk_miles") or 0), 2) < round(float(b.get("severe_risk_miles") or 0), 2):
            reasons.append(
                f"it has fewer severe-risk miles than {runner_label} "
                f"({_fmt_miles(a.get('severe_risk_miles'))} vs {_fmt_miles(b.get('severe_risk_miles'))})"
            )
        elif round(float(a.get("high_risk_miles") or 0), 2) < round(float(b.get("high_risk_miles") or 0), 2):
            reasons.append(
                f"it has fewer high-risk miles than {runner_label} "
                f"({_fmt_miles(a.get('high_risk_miles'))} vs {_fmt_miles(b.get('high_risk_miles'))})"
            )
        elif (
            a.get("avg_risk_score") is not None
            and b.get("avg_risk_score") is not None
            and round(float(a["avg_risk_score"]), 3) < round(float(b["avg_risk_score"]), 3)
        ):
            reasons.append(
                f"it has the lower average risk score "
                f"({float(a['avg_risk_score']):.2f} vs {float(b['avg_risk_score']):.2f})"
            )
        elif float(a.get("total_travel_time_seconds") or 0) < float(b.get("total_travel_time_seconds") or 0):
            reasons.append(
                f"it has the shorter estimated travel time "
                f"({_fmt_time(a)} vs {_fmt_time(b)})"
            )
        else:
            reasons.append(
                "the leading routes tie on severe-risk miles, high-risk miles, average risk score "
                "and travel time, so route order breaks the tie"
            )

    avg_text = f"{float(a['avg_risk_score']):.2f}" if a.get("avg_risk_score") is not None else "n/a"
    reasons.append(
        f"Trip estimate: {_fmt_miles(a.get('total_distance_miles'))}, {_fmt_time(a)}, "
        f"average risk score {avg_text}, max risk {a.get('max_risk_label') or 'n/a'}"
    )
    return "; ".join(reasons) + "."


def recommend_routes(analyzed_routes):
    """Rank routes by the exact lexicographic priority and explain the winner."""
    if not analyzed_routes:
        raise ValueError("At least one analyzed route is required")

    indexed = list(enumerate(analyzed_routes))
    indexed.sort(key=lambda pair: _sort_key(pair[0], pair[1]))
    ordered = [entry for _, entry in indexed]
    best = ordered[0]

    comparison = []
    for rank, entry in enumerate(ordered, start=1):
        analysis = entry["analysis"]
        comparison.append({
            "route_id": entry.get("id"),
            "label": entry.get("label") or entry.get("id"),
            "rank": rank,
            "is_recommended": entry is best,
            "unsafe_no_travel": bool(analysis.get("has_no_travel")),
            "distance_miles": analysis.get("total_distance_miles"),
            "travel_time_minutes": analysis.get("total_travel_time_minutes"),
            "travel_time_seconds": analysis.get("total_travel_time_seconds"),
            "avg_risk_score": analysis.get("avg_risk_score"),
            "max_risk_level": analysis.get("max_risk_level"),
            "max_risk_label": analysis.get("max_risk_label"),
            "severe_risk_miles": analysis.get("severe_risk_miles"),
            "high_risk_miles": analysis.get("high_risk_miles"),
            "moderate_risk_miles": analysis.get("moderate_risk_miles"),
            "low_risk_miles": analysis.get("low_risk_miles"),
            "no_travel_miles": analysis.get("no_travel_miles"),
            "unavailable_miles": analysis.get("unavailable_miles"),
        })

    return {
        "recommended_route_id": best.get("id"),
        "recommended_route_label": best.get("label") or best.get("id"),
        "ranking": [entry.get("id") for entry in ordered],
        "unsafe_route_ids": [
            entry.get("id") for entry in analyzed_routes if entry["analysis"].get("has_no_travel")
        ],
        "reason": _build_reason(ordered),
        "comparison": comparison,
    }
