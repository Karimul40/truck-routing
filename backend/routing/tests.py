from django.test import TestCase
from .risk_engine import (
    classify_wind,
    classify_rain,
    classify_snow,
    evaluate_checkpoint_risk,
    rank_routes,
)


class RiskEngineTests(TestCase):
    def test_weather_thresholds(self):
        self.assertEqual(classify_wind(20), "Low")
        self.assertEqual(classify_wind(30), "Moderate")
        self.assertEqual(classify_wind(40), "High")
        self.assertEqual(classify_wind(50), "Severe")
        self.assertEqual(classify_wind(55), "No Travel")

        self.assertEqual(classify_rain(0.05), "Low")
        self.assertEqual(classify_rain(0.15), "Moderate")
        self.assertEqual(classify_rain(0.30), "High")
        self.assertEqual(classify_rain(0.75), "Severe")
        self.assertEqual(classify_rain(1.20), "No Travel")

        self.assertEqual(classify_snow(0.2), "Low")
        self.assertEqual(classify_snow(0.8), "Moderate")
        self.assertEqual(classify_snow(1.5), "High")
        self.assertEqual(classify_snow(2.5), "Severe")
        self.assertEqual(classify_snow(3.5), "No Travel")

    def test_load_weight_rules(self):
        # >=55 mph -> No Travel for any load
        r1 = evaluate_checkpoint_risk(56, 0, 0, 10000)
        self.assertEqual(r1["risk_level"], "No Travel")

        # 45-54 mph + >30,000 lb -> No Travel (vs Severe for <=30,000 lb)
        r2_light = evaluate_checkpoint_risk(48, 0, 0, 28000)
        r2_heavy = evaluate_checkpoint_risk(48, 0, 0, 35000)
        self.assertEqual(r2_light["risk_level"], "Severe")
        self.assertEqual(r2_heavy["risk_level"], "No Travel")

        # 35-44 mph + >40,000 lb -> Severe (vs High for <=40,000 lb)
        r3_med = evaluate_checkpoint_risk(38, 0, 0, 35000)
        r3_heavy = evaluate_checkpoint_risk(38, 0, 0, 45000)
        self.assertEqual(r3_med["risk_level"], "High")
        self.assertEqual(r3_heavy["risk_level"], "Severe")

    def test_route_recommendation_priority(self):
        routes = [
            {
                "id": "fast-but-severe",
                "summary": {
                    "no_travel_miles": 0,
                    "severe_miles": 25,
                    "high_miles": 0,
                    "avg_risk_score": 1.5,
                    "duration_minutes": 300,
                },
            },
            {
                "id": "safest-balanced",
                "summary": {
                    "no_travel_miles": 0,
                    "severe_miles": 0,
                    "high_miles": 25,
                    "avg_risk_score": 1.8,
                    "duration_minutes": 340,
                },
            },
            {
                "id": "no-travel-blocked",
                "summary": {
                    "no_travel_miles": 10,
                    "severe_miles": 0,
                    "high_miles": 0,
                    "avg_risk_score": 1.2,
                    "duration_minutes": 250,
                },
            },
        ]
        ranked = rank_routes(routes)
        self.assertEqual(ranked[0]["id"], "safest-balanced")
        self.assertTrue(ranked[0]["is_recommended"])
        self.assertEqual(ranked[1]["id"], "fast-but-severe")
        self.assertEqual(ranked[2]["id"], "no-travel-blocked")
