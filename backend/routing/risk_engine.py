from dataclasses import dataclass

RISK_LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"]
RISK_SCORE = {
    "Low": 1,
    "Moderate": 2,
    "High": 3,
    "Severe": 4,
    "No Travel": 5,
}


def classify_wind(wind_mph: float) -> str:
    """Classify wind speed (mph) using Spotter Risk Rules."""
    if wind_mph >= 55:
        return "No Travel"
    if wind_mph >= 45:
        return "Severe"
    if wind_mph >= 35:
        return "High"
    if wind_mph >= 25:
        return "Moderate"
    return "Low"


def classify_rain(rain_in_hr: float) -> str:
    """Classify rain rate (in/hr) using Spotter Risk Rules."""
    if rain_in_hr > 1.00:
        return "No Travel"
    if rain_in_hr >= 0.50:
        return "Severe"
    if rain_in_hr >= 0.25:
        return "High"
    if rain_in_hr >= 0.10:
        return "Moderate"
    return "Low"


def classify_snow(snow_in_hr: float) -> str:
    """Classify snow rate (in/hr) using Spotter Risk Rules."""
    if snow_in_hr > 3.0:
        return "No Travel"
    if snow_in_hr >= 2.0:
        return "Severe"
    if snow_in_hr >= 1.0:
        return "High"
    if snow_in_hr >= 0.5:
        return "Moderate"
    return "Low"


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lb: float,
) -> dict:
    """
    Evaluate combined weather + load risk for a single checkpoint.
    Load rules:
      - >=55 mph -> No Travel for any load
      - 45-54 mph + >30,000 lb -> No Travel
      - 35-44 mph + >40,000 lb -> Severe
    """
    wind_level = classify_wind(wind_mph)
    rain_level = classify_rain(rain_in_hr)
    snow_level = classify_snow(snow_in_hr)

    load_override = None
    if wind_mph >= 55:
        load_override = "No Travel"
    elif 45 <= wind_mph < 55 and load_weight_lb > 30000:
        load_override = "No Travel"
    elif 35 <= wind_mph < 45 and load_weight_lb > 40000:
        load_override = "Severe"

    candidates = [wind_level, rain_level, snow_level]
    if load_override:
        candidates.append(load_override)

    overall_level = max(candidates, key=lambda lvl: RISK_SCORE[lvl])

    return {
        "risk_level": overall_level,
        "risk_score": RISK_SCORE[overall_level],
        "breakdown": {
            "wind": wind_level,
            "rain": rain_level,
            "snow": snow_level,
            "load_adjusted": load_override is not None,
            "load_rule_applied": (
                "Wind >=55 mph -> No Travel (any load)"
                if wind_mph >= 55
                else (
                    "Wind 45-54 mph + Load >30,000 lb -> No Travel"
                    if load_override == "No Travel"
                    else (
                        "Wind 35-44 mph + Load >40,000 lb -> Severe"
                        if load_override == "Severe"
                        else None
                    )
                )
            ),
        },
    }


def summarize_route_risk(checkpoints: list[dict], total_miles: float, duration_minutes: float) -> dict:
    """
    Compute mile-weighted risk summary for a route's checkpoints.
    Each checkpoint represents a segment of length `segment_miles`.
    """
    if not checkpoints:
        return {
            "no_travel_miles": 0.0,
            "severe_miles": 0.0,
            "high_miles": 0.0,
            "moderate_miles": 0.0,
            "low_miles": round(total_miles, 1),
            "avg_risk_score": 1.0,
            "max_risk_level": "Low",
            "duration_minutes": round(duration_minutes, 1),
        }

    counts = {lvl: 0.0 for lvl in RISK_LEVELS}
    total_score = 0.0
    max_score = 1
    max_level = "Low"

    for cp in checkpoints:
        seg = float(cp.get("segment_miles", 0.0))
        lvl = cp["risk_level"]
        score = cp["risk_score"]
        counts[lvl] += seg
        total_score += score
        if score > max_score:
            max_score = score
            max_level = lvl

    avg_risk = round(total_score / len(checkpoints), 2)
    return {
        "no_travel_miles": round(counts["No Travel"], 1),
        "severe_miles": round(counts["Severe"], 1),
        "high_miles": round(counts["High"], 1),
        "moderate_miles": round(counts["Moderate"], 1),
        "low_miles": round(counts["Low"], 1),
        "avg_risk_score": avg_risk,
        "max_risk_level": max_level,
        "duration_minutes": round(duration_minutes, 1),
    }


def rank_routes(routes: list[dict]) -> list[dict]:
    """
    Rank routes according to Spotter Route Recommendation priority:
      1. Avoid No Travel miles (0 preferred)
      2. Fewest Severe miles
      3. Fewest High miles
      4. Lowest average risk
      5. Shortest travel time
    """
    ranked = sorted(
        routes,
        key=lambda r: (
            1 if r["summary"]["no_travel_miles"] > 0 else 0,
            r["summary"]["no_travel_miles"],
            r["summary"]["severe_miles"],
            r["summary"]["high_miles"],
            r["summary"]["avg_risk_score"],
            r["summary"]["duration_minutes"],
        ),
    )

    for idx, route in enumerate(ranked):
        route["is_recommended"] = idx == 0
        if idx == 0:
            s = route["summary"]
            if s["no_travel_miles"] > 0:
                route["recommendation_reason"] = (
                    f"Best available option ({s['no_travel_miles']} No-Travel mi), "
                    "though extreme caution / delay is advised."
                )
            else:
                route["recommendation_reason"] = (
                    f"Lowest risk profile: {s['severe_miles']} Severe mi, "
                    f"{s['high_miles']} High mi, avg risk {s['avg_risk_score']}/5 "
                    f"({round(s['duration_minutes'] / 60, 1)} hrs)."
                )
        else:
            route["recommendation_reason"] = ""

    return ranked
