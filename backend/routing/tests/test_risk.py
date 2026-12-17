from django.test import SimpleTestCase

from routing.services.risk_engine import (
    RiskLevel,
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint,
    load_rule_risk,
    risk_label,
)


class WindClassificationTests(SimpleTestCase):
    def test_wind_thresholds_and_boundaries(self):
        cases = [
            (0.0, RiskLevel.LOW),
            (24.99, RiskLevel.LOW),
            (25.0, RiskLevel.MODERATE),
            (25.01, RiskLevel.MODERATE),
            (34.99, RiskLevel.MODERATE),
            (35.0, RiskLevel.HIGH),
            (44.99, RiskLevel.HIGH),
            (45.0, RiskLevel.SEVERE),
            (54.99, RiskLevel.SEVERE),
            (55.0, RiskLevel.NO_TRAVEL),
            (90.0, RiskLevel.NO_TRAVEL),
        ]
        for wind, expected in cases:
            with self.subTest(wind=wind):
                self.assertEqual(classify_wind(wind), expected)


class RainClassificationTests(SimpleTestCase):
    def test_rain_thresholds_and_boundaries(self):
        cases = [
            (0.0, RiskLevel.LOW),
            (0.099, RiskLevel.LOW),
            (0.10, RiskLevel.MODERATE),
            (0.25, RiskLevel.MODERATE),   # exact upper boundary keeps lower category
            (0.251, RiskLevel.HIGH),
            (0.50, RiskLevel.HIGH),       # exact upper boundary keeps lower category
            (0.501, RiskLevel.SEVERE),
            (1.00, RiskLevel.SEVERE),     # exact upper boundary keeps lower category
            (1.001, RiskLevel.NO_TRAVEL),
            (2.5, RiskLevel.NO_TRAVEL),
        ]
        for rain, expected in cases:
            with self.subTest(rain=rain):
                self.assertEqual(classify_rain(rain), expected)


class SnowClassificationTests(SimpleTestCase):
    def test_snow_thresholds_and_boundaries(self):
        cases = [
            (0.0, RiskLevel.LOW),
            (0.49, RiskLevel.LOW),
            (0.5, RiskLevel.MODERATE),
            (1.0, RiskLevel.MODERATE),    # exact upper boundary keeps lower category
            (1.01, RiskLevel.HIGH),
            (2.0, RiskLevel.HIGH),
            (2.01, RiskLevel.SEVERE),
            (3.0, RiskLevel.SEVERE),
            (3.01, RiskLevel.NO_TRAVEL),
            (6.0, RiskLevel.NO_TRAVEL),
        ]
        for snow, expected in cases:
            with self.subTest(snow=snow):
                self.assertEqual(classify_snow(snow), expected)


class LoadRuleTests(SimpleTestCase):
    def test_wind_at_or_above_55_is_no_travel_for_every_load(self):
        for load in (1000, 30000, 80000):
            with self.subTest(load=load):
                self.assertEqual(load_rule_risk(55.0, load), RiskLevel.NO_TRAVEL)

    def test_wind_45_to_54_with_heavy_load_is_no_travel(self):
        self.assertEqual(load_rule_risk(45.0, 30001), RiskLevel.NO_TRAVEL)
        self.assertEqual(load_rule_risk(50.0, 45000), RiskLevel.NO_TRAVEL)
        self.assertEqual(load_rule_risk(54.99, 30001), RiskLevel.NO_TRAVEL)
        # Load exactly at the threshold does not trigger the rule.
        self.assertEqual(load_rule_risk(45.0, 30000), RiskLevel.LOW)
        self.assertEqual(load_rule_risk(50.0, 25000), RiskLevel.LOW)

    def test_wind_35_to_44_with_very_heavy_load_is_severe(self):
        self.assertEqual(load_rule_risk(35.0, 40001), RiskLevel.SEVERE)
        self.assertEqual(load_rule_risk(40.0, 50000), RiskLevel.SEVERE)
        self.assertEqual(load_rule_risk(44.99, 40001), RiskLevel.SEVERE)
        # Load exactly at 40,000 lb does not trigger the rule.
        self.assertEqual(load_rule_risk(35.0, 40000), RiskLevel.LOW)
        self.assertEqual(load_rule_risk(40.0, 30001), RiskLevel.LOW)

    def test_wind_below_35_has_no_load_rule(self):
        self.assertEqual(load_rule_risk(34.99, 80000), RiskLevel.LOW)
        self.assertEqual(load_rule_risk(20.0, 80000), RiskLevel.LOW)


class EvaluateCheckpointTests(SimpleTestCase):
    def test_low_weather_with_light_load_is_low(self):
        result = evaluate_checkpoint(wind_mph=10, rain_in_hr=0.0, snow_in_hr=0.0, truck_load_lb=20000)
        self.assertEqual(result["final_risk"], int(RiskLevel.LOW))
        self.assertEqual(result["final_label"], "Low")
        self.assertEqual(result["drivers"], ["wind", "rain", "snow"])

    def test_final_risk_is_max_of_all_factors(self):
        # Wind 30 (Moderate), rain 0.30 (High), snow 0.0 (Low) -> High via rain.
        result = evaluate_checkpoint(wind_mph=30, rain_in_hr=0.30, snow_in_hr=0.0, truck_load_lb=20000)
        self.assertEqual(result["rain_risk"], int(RiskLevel.HIGH))
        self.assertEqual(result["final_risk"], int(RiskLevel.HIGH))
        self.assertEqual(result["drivers"], ["rain"])

    def test_heavy_load_escalates_wind_risk(self):
        # Wind 38 is High naturally, but 45,000 lb load (> 40,000) escalates to Severe.
        result = evaluate_checkpoint(wind_mph=38, rain_in_hr=0.0, snow_in_hr=0.0, truck_load_lb=45000)
        self.assertEqual(result["wind_risk"], int(RiskLevel.HIGH))
        self.assertEqual(result["load_risk"], int(RiskLevel.SEVERE))
        self.assertEqual(result["final_risk"], int(RiskLevel.SEVERE))
        self.assertEqual(result["final_label"], "Severe")
        self.assertIn("load", result["drivers"])

    def test_heavy_load_with_wind_45_to_54_is_no_travel(self):
        result = evaluate_checkpoint(wind_mph=47, rain_in_hr=0.0, snow_in_hr=0.0, truck_load_lb=35000)
        self.assertEqual(result["wind_risk"], int(RiskLevel.SEVERE))
        self.assertEqual(result["load_risk"], int(RiskLevel.NO_TRAVEL))
        self.assertEqual(result["final_risk"], int(RiskLevel.NO_TRAVEL))
        self.assertEqual(result["final_label"], "No Travel")
        self.assertIn("load", result["drivers"])

    def test_same_wind_is_less_severe_for_light_truck(self):
        light = evaluate_checkpoint(wind_mph=47, rain_in_hr=0.0, snow_in_hr=0.0, truck_load_lb=15000)
        self.assertEqual(light["final_risk"], int(RiskLevel.SEVERE))
        self.assertEqual(light["final_label"], "Severe")

    def test_snow_can_dominate(self):
        result = evaluate_checkpoint(wind_mph=10, rain_in_hr=0.0, snow_in_hr=1.5, truck_load_lb=20000)
        self.assertEqual(result["snow_risk"], int(RiskLevel.HIGH))
        self.assertEqual(result["final_risk"], int(RiskLevel.HIGH))
        self.assertEqual(result["drivers"], ["snow"])

    def test_boundary_values_do_not_escalate(self):
        # Rain exactly 0.25 is Moderate, wind exactly 25 is Moderate.
        result = evaluate_checkpoint(wind_mph=25, rain_in_hr=0.25, snow_in_hr=0.0, truck_load_lb=20000)
        self.assertEqual(result["final_risk"], int(RiskLevel.MODERATE))

    def test_risk_labels_cover_all_levels(self):
        self.assertEqual(risk_label(1), "Low")
        self.assertEqual(risk_label(2), "Moderate")
        self.assertEqual(risk_label(3), "High")
        self.assertEqual(risk_label(4), "Severe")
        self.assertEqual(risk_label(5), "No Travel")
        self.assertIsNone(risk_label(None))
