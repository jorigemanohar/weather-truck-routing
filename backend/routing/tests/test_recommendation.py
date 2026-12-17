from django.test import SimpleTestCase

from routing.services.route_analyzer import analyze_route, recommend_routes


def _cp(index, wind, rain=0.0, snow=0.0, segment=25.0, available=True, eta="2026-12-17T10:00:00Z"):
    return {
        "index": index,
        "lat": 40.0,
        "lon": -75.0 + (index - 1) * 0.2,
        "distance_from_origin_miles": 0.0 if index == 1 else None,
        "eta_iso": eta,
        "segment_miles": segment,
        "weather": {
            "available": available,
            "wind_mph": wind,
            "rain_in_hr": rain,
            "snow_in_hr": snow,
        },
    }


def _route(checkpoints, distance=100.0, duration=3600.0, route_id="route-1", label="Route 1"):
    return {
        "id": route_id,
        "label": label,
        "distance_miles": distance,
        "duration_seconds": duration,
        "checkpoints": checkpoints,
    }


def _analyzed(route_id, sev=0.0, high=0.0, avg=2.0, minutes=100.0, has_no_travel=False,
              no_travel_miles=0.0, label=None, distance=100.0):
    return {
        "id": route_id,
        "label": label or route_id.upper(),
        "analysis": {
            "total_distance_miles": distance,
            "total_travel_time_seconds": minutes * 60.0,
            "total_travel_time_minutes": minutes,
            "checkpoint_count": 5,
            "available_checkpoint_count": 5,
            "low_risk_miles": 0.0,
            "moderate_risk_miles": 0.0,
            "high_risk_miles": float(high),
            "severe_risk_miles": float(sev),
            "no_travel_miles": float(no_travel_miles),
            "unavailable_miles": 0.0,
            "avg_risk_score": avg,
            "max_risk_level": 5 if has_no_travel else 4,
            "max_risk_label": "No Travel" if has_no_travel else "Severe",
            "has_no_travel": has_no_travel,
        },
    }


class RouteAnalysisTests(SimpleTestCase):
    def test_risk_miles_use_segment_distance_not_checkpoint_count(self):
        # Equal-length 25-mile segments: 25 Low, 25 High, 25 Severe, 0 No Travel.
        checkpoints = [
            _cp(1, wind=10, segment=25),
            _cp(2, wind=40, segment=25),   # High (wind 35-44, load 20k below 40k threshold)
            _cp(3, wind=50, segment=25),   # Severe (wind 45-54, load 20k below 30k threshold)
            _cp(4, wind=56, segment=0),    # No Travel at destination
        ]
        result = analyze_route(_route(checkpoints), truck_load_lb=20000)
        analysis = result["analysis"]

        self.assertEqual(analysis["low_risk_miles"], 25.0)
        self.assertEqual(analysis["high_risk_miles"], 25.0)
        self.assertEqual(analysis["severe_risk_miles"], 25.0)
        self.assertEqual(analysis["no_travel_miles"], 0.0)
        self.assertTrue(analysis["has_no_travel"])  # flagged even with 0 segment miles
        self.assertEqual(analysis["max_risk_level"], 5)
        self.assertEqual(analysis["max_risk_label"], "No Travel")
        self.assertAlmostEqual(analysis["avg_risk_score"], (1 * 25 + 3 * 25 + 4 * 25) / 75, places=3)
        self.assertEqual(analysis["checkpoint_count"], 4)

    def test_unequal_segments_are_distance_weighted(self):
        # 1 cp Low covers 10 mi, 1 cp High covers 90 mi -> avg = (1*10 + 3*90)/100 = 2.8.
        checkpoints = [
            _cp(1, wind=10, segment=10),
            _cp(2, wind=40, segment=90),
        ]
        analysis = analyze_route(_route(checkpoints, distance=100.0), truck_load_lb=20000)["analysis"]
        self.assertEqual(analysis["low_risk_miles"], 10.0)
        self.assertEqual(analysis["high_risk_miles"], 90.0)
        self.assertAlmostEqual(analysis["avg_risk_score"], 2.8, places=3)

    def test_load_rules_escalate_route_risk(self):
        checkpoints = [
            _cp(1, wind=38, segment=50),   # High naturally
            _cp(2, wind=38, segment=50),
        ]
        light = analyze_route(_route(checkpoints), truck_load_lb=20000)["analysis"]
        heavy = analyze_route(_route(checkpoints), truck_load_lb=45000)["analysis"]
        self.assertEqual(light["high_risk_miles"], 100.0)
        self.assertEqual(light["severe_risk_miles"], 0.0)
        self.assertEqual(heavy["high_risk_miles"], 0.0)
        self.assertEqual(heavy["severe_risk_miles"], 100.0)
        self.assertEqual(heavy["max_risk_label"], "Severe")

    def test_load_rule_can_produce_no_travel(self):
        checkpoints = [_cp(1, wind=47, segment=40), _cp(2, wind=47, segment=60)]
        moderate_load = analyze_route(_route(checkpoints), truck_load_lb=25000)["analysis"]
        heavy_load = analyze_route(_route(checkpoints), truck_load_lb=31000)["analysis"]
        self.assertFalse(moderate_load["has_no_travel"])
        self.assertEqual(moderate_load["severe_risk_miles"], 100.0)
        self.assertTrue(heavy_load["has_no_travel"])
        self.assertEqual(heavy_load["no_travel_miles"], 100.0)
        self.assertEqual(heavy_load["max_risk_label"], "No Travel")

    def test_unavailable_weather_is_excluded_from_average_and_counted(self):
        checkpoints = [
            _cp(1, wind=10, segment=50, available=True),
            _cp(2, wind=None, segment=50, available=False),
            _cp(3, wind=None, segment=0, available=False),
        ]
        result = analyze_route(_route(checkpoints), truck_load_lb=20000)
        analysis = result["analysis"]
        self.assertEqual(analysis["available_checkpoint_count"], 1)
        self.assertEqual(analysis["low_risk_miles"], 50.0)
        self.assertEqual(analysis["unavailable_miles"], 50.0)
        self.assertAlmostEqual(analysis["avg_risk_score"], 1.0, places=3)
        self.assertEqual(analysis["max_risk_level"], 1)
        self.assertIsNone(result["checkpoints"][1]["final_risk"])
        self.assertEqual(result["checkpoints"][1]["final_label"], "Unavailable")

    def test_all_unavailable_gives_null_average(self):
        checkpoints = [
            _cp(1, wind=None, segment=50, available=False),
            _cp(2, wind=None, segment=50, available=False),
        ]
        analysis = analyze_route(_route(checkpoints), truck_load_lb=20000)["analysis"]
        self.assertIsNone(analysis["avg_risk_score"])
        self.assertIsNone(analysis["max_risk_level"])
        self.assertEqual(analysis["unavailable_miles"], 100.0)

    def test_series_offset_selects_forecast_hour(self):
        series_points = [
            {"time_iso": "2026-12-17T10:00:00Z", "available": True, "wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
            {"time_iso": "2026-12-17T11:00:00Z", "available": True, "wind_mph": 60.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
            {"time_iso": "2026-12-17T12:00:00Z", "available": False, "wind_mph": None, "rain_in_hr": None, "snow_in_hr": None},
        ]
        cp = _cp(1, wind=10, segment=100)
        cp["series"] = {"start_iso": "2026-12-17T10:00:00Z", "step_hours": 1, "window_hours": 2, "points": series_points}
        route = _route([cp])

        at_0 = analyze_route(route, truck_load_lb=20000, offset_hours=0)
        at_1 = analyze_route(route, truck_load_lb=20000, offset_hours=1)
        at_2 = analyze_route(route, truck_load_lb=20000, offset_hours=2)

        self.assertEqual(at_0["checkpoints"][0]["final_label"], "Low")
        self.assertEqual(at_1["checkpoints"][0]["final_label"], "No Travel")
        self.assertIsNone(at_2["checkpoints"][0]["final_risk"])
        self.assertEqual(at_2["analysis"]["unavailable_miles"], 100.0)

    def test_segment_miles_falls_back_to_distance_differences(self):
        cps = [
            {"index": 1, "lat": 40.0, "lon": -75.0, "distance_from_origin_miles": 0.0, "eta_iso": "2026-12-17T10:00:00Z", "segment_miles": None,
             "weather": {"available": True, "wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}},
            {"index": 2, "lat": 40.0, "lon": -74.0, "distance_from_origin_miles": 60.0, "eta_iso": "2026-12-17T11:00:00Z", "segment_miles": None,
             "weather": {"available": True, "wind_mph": 40.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}},
            {"index": 3, "lat": 40.0, "lon": -73.0, "distance_from_origin_miles": 100.0, "eta_iso": "2026-12-17T12:00:00Z", "segment_miles": None,
             "weather": {"available": True, "wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}},
        ]
        analysis = analyze_route(_route(cps), truck_load_lb=20000)["analysis"]
        # segment_miles is the distance to the next checkpoint (cp1: 0->60 low, cp2: 60->100 high)
        self.assertEqual(analysis["low_risk_miles"], 60.0)
        self.assertEqual(analysis["high_risk_miles"], 40.0)


class RecommendationPriorityTests(SimpleTestCase):
    def test_priority_1_fewest_severe_miles_beats_everything(self):
        a = _analyzed("a", sev=10, high=0, avg=1.0, minutes=10)
        b = _analyzed("b", sev=0, high=50, avg=3.5, minutes=500)
        result = recommend_routes([a, b])
        self.assertEqual(result["recommended_route_id"], "b")
        self.assertEqual(result["ranking"], ["b", "a"])
        self.assertEqual([c["route_id"] for c in result["comparison"]], ["b", "a"])
        self.assertTrue(result["comparison"][0]["is_recommended"])
        self.assertFalse(result["comparison"][1]["is_recommended"])

    def test_priority_2_fewest_high_miles_when_severe_tied(self):
        a = _analyzed("a", sev=0, high=40, avg=2.0, minutes=100)
        b = _analyzed("b", sev=0, high=30, avg=3.0, minutes=900)
        result = recommend_routes([a, b])
        self.assertEqual(result["recommended_route_id"], "b")
        self.assertIn("high-risk miles", result["reason"])

    def test_priority_3_lowest_average_risk_when_severe_and_high_tied(self):
        a = _analyzed("a", sev=0, high=0, avg=1.8, minutes=700)
        b = _analyzed("b", sev=0, high=0, avg=2.2, minutes=400)
        result = recommend_routes([a, b])
        self.assertEqual(result["recommended_route_id"], "a")
        self.assertIn("average risk score", result["reason"])

    def test_priority_4_shortest_time_when_risk_metrics_tied(self):
        a = _analyzed("a", sev=0, high=0, avg=2.0, minutes=300)
        b = _analyzed("b", sev=0, high=0, avg=2.0, minutes=280)
        result = recommend_routes([a, b])
        self.assertEqual(result["recommended_route_id"], "b")
        self.assertIn("travel time", result["reason"])

    def test_no_travel_route_is_never_recommended_over_safe_route(self):
        unsafe = _analyzed("unsafe", sev=0, high=0, avg=1.0, minutes=100, has_no_travel=True, no_travel_miles=25, label="Route 1")
        safe = _analyzed("safe", sev=8, high=10, avg=3.2, minutes=800, label="Route 2")
        result = recommend_routes([unsafe, safe])
        self.assertEqual(result["recommended_route_id"], "safe")
        self.assertEqual(result["unsafe_route_ids"], ["unsafe"])
        self.assertIn("No Travel", result["reason"])
        self.assertTrue(result["comparison"][0]["unsafe_no_travel"] is False)

    def test_all_routes_no_travel_warns_and_picks_least_exposure(self):
        worse = _analyzed("worse", sev=12, high=5, avg=4.5, minutes=100, has_no_travel=True, no_travel_miles=40)
        better = _analyzed("better", sev=3, high=9, avg=4.2, minutes=200, has_no_travel=True, no_travel_miles=20)
        result = recommend_routes([worse, better])
        self.assertEqual(result["recommended_route_id"], "better")
        self.assertIn("Every candidate route includes No Travel", result["reason"])
        self.assertIn("Postpone", result["reason"])
        self.assertEqual(sorted(result["unsafe_route_ids"]), ["better", "worse"])

    def test_three_route_combined_ordering(self):
        route_a = _analyzed("route-a", sev=0, high=40, avg=2.5, minutes=300)
        route_b = _analyzed("route-b", sev=0, high=30, avg=2.9, minutes=420)
        route_c = _analyzed("route-c", sev=12, high=0, avg=1.5, minutes=240)
        result = recommend_routes([route_a, route_b, route_c])
        self.assertEqual(result["ranking"], ["route-b", "route-a", "route-c"])
        self.assertEqual(result["recommended_route_id"], "route-b")

    def test_single_route_is_recommended(self):
        only = _analyzed("only", label="Route 1")
        result = recommend_routes([only])
        self.assertEqual(result["recommended_route_id"], "only")
        self.assertEqual(len(result["comparison"]), 1)
        self.assertIn("Route 1", result["reason"])

    def test_empty_routes_raise(self):
        with self.assertRaises(ValueError):
            recommend_routes([])

    def test_null_average_scores_rank_after_known_averages(self):
        unknown = _analyzed("unknown", sev=0, high=0, avg=None, minutes=50)
        known = _analyzed("known", sev=0, high=0, avg=2.5, minutes=500)
        result = recommend_routes([unknown, known])
        self.assertEqual(result["recommended_route_id"], "known")
