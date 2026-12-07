import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import requests

from .risk_engine import evaluate_checkpoint_risk, summarize_route_risk, rank_routes

METERS_PER_MILE = 1609.344
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_BASE_URL = "https://router.project-osrm.org/route/v1/driving"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

HEADERS = {"User-Agent": "SpotterWeatherTruckRouting/1.0"}

PRESET_COORDS = {
    "chicago, il": {"lat": 41.8781, "lon": -87.6298, "display_name": "Chicago, IL, USA"},
    "dallas, tx": {"lat": 32.7767, "lon": -96.7970, "display_name": "Dallas, TX, USA"},
    "denver, co": {"lat": 39.7392, "lon": -104.9903, "display_name": "Denver, CO, USA"},
    "salt lake city, ut": {"lat": 40.7608, "lon": -111.8910, "display_name": "Salt Lake City, UT, USA"},
    "seattle, wa": {"lat": 47.6062, "lon": -122.3321, "display_name": "Seattle, WA, USA"},
    "los angeles, ca": {"lat": 34.0522, "lon": -118.2437, "display_name": "Los Angeles, CA, USA"},
    "atlanta, ga": {"lat": 33.7490, "lon": -84.3880, "display_name": "Atlanta, GA, USA"},
    "miami, fl": {"lat": 25.7617, "lon": -80.1918, "display_name": "Miami, FL, USA"},
    "new york, ny": {"lat": 40.7128, "lon": -74.0060, "display_name": "New York, NY, USA"},
    "houston, tx": {"lat": 29.7604, "lon": -95.3698, "display_name": "Houston, TX, USA"},
}


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_miles = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r_miles * math.asin(math.sqrt(a))


def geocode_place(query: str) -> dict:
    clean = (query or "").strip()
    if not clean:
        raise ValueError("Location query cannot be empty.")
    key = clean.lower()
    if key in PRESET_COORDS:
        return PRESET_COORDS[key]

    resp = requests.get(
        NOMINATIM_URL,
        params={"q": clean, "format": "json", "limit": 1},
        headers=HEADERS,
        timeout=10,
    )
    resp.raise_for_status()
    items = resp.json()
    if not items:
        raise ValueError(f"Could not geocode location: '{clean}'")
    top = items[0]
    return {
        "lat": float(top["lat"]),
        "lon": float(top["lon"]),
        "display_name": top.get("display_name", clean),
    }


def _downsample_coords(coords_lon_lat: list, max_points: int = 240) -> list[list[float]]:
    """Convert OSRM [lon, lat] list into downsampled [lat, lon] list for Leaflet."""
    n = len(coords_lon_lat)
    if n <= max_points:
        return [[c[1], c[0]] for c in coords_lon_lat]
    step = (n - 1) / (max_points - 1)
    sampled = [coords_lon_lat[int(round(i * step))] for i in range(max_points)]
    return [[c[1], c[0]] for c in sampled]


def _query_osrm(waypoints_lon_lat: list[tuple[float, float]], alternatives: bool = True) -> list[dict]:
    coord_str = ";".join(f"{lon},{lat}" for lon, lat in waypoints_lon_lat)
    url = f"{OSRM_BASE_URL}/{coord_str}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "alternatives": "3" if alternatives else "false",
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok":
        return []
    return data.get("routes", [])


def fetch_three_routes(origin: dict, destination: dict) -> list[dict]:
    """Fetch 3 distinct drivable routes using OSRM, generating detour alternatives if needed."""
    p1 = (origin["lon"], origin["lat"])
    p2 = (destination["lon"], destination["lat"])
    raw_routes = _query_osrm([p1, p2], alternatives=True)

    # Ensure 3 route options by querying slight perpendicular midpoint detours if < 3 returned
    if len(raw_routes) < 3:
        mid_lat = (origin["lat"] + destination["lat"]) / 2
        mid_lon = (origin["lon"] + destination["lon"]) / 2
        dlat = destination["lat"] - origin["lat"]
        dlon = destination["lon"] - origin["lon"]
        norm = math.hypot(dlat, dlon) or 1.0
        # Perpendicular offset scaled (~8% of trip span, capped between 0.15 and 1.2 deg)
        offset = max(0.15, min(1.2, norm * 0.12))
        perp_lat = -dlon / norm
        perp_lon = dlat / norm

        for sign in (1, -1):
            if len(raw_routes) >= 3:
                break
            wp = (mid_lon + sign * offset * perp_lon, mid_lat + sign * offset * perp_lat)
            detours = _query_osrm([p1, wp, p2], alternatives=False)
            for dr in detours:
                # Avoid exact duplicate distances
                if all(abs(dr["distance"] - r["distance"]) > 800 for r in raw_routes):
                    raw_routes.append(dr)
                    break

    routes_out = []
    labels = ["Route A (Primary)", "Route B (Northern/Alt)", "Route C (Southern/Alt)"]
    for idx, r in enumerate(raw_routes[:3]):
        coords = r["geometry"]["coordinates"]
        total_miles = r["distance"] / METERS_PER_MILE
        duration_minutes = r["duration"] / 60.0
        routes_out.append(
            {
                "id": f"route-{idx + 1}",
                "name": labels[idx] if idx < len(labels) else f"Route {idx + 1}",
                "distance_miles": round(total_miles, 1),
                "duration_minutes": round(duration_minutes, 1),
                "polyline": _downsample_coords(coords),
                "raw_coords_lon_lat": coords,
            }
        )
    return routes_out


def sample_checkpoints(
    coords_lon_lat: list,
    total_miles: float,
    duration_minutes: float,
    departure_dt: datetime,
    interval_miles: int = 25,
) -> list[dict]:
    """Sample route checkpoints every 10 / 25 / 50 miles with interpolated ETA."""
    if not coords_lon_lat:
        return []

    interval = max(10, int(interval_miles))
    # Build cumulative distance table
    cum_miles = [0.0]
    for i in range(1, len(coords_lon_lat)):
        lon1, lat1 = coords_lon_lat[i - 1]
        lon2, lat2 = coords_lon_lat[i]
        cum_miles.append(cum_miles[-1] + haversine_miles(lat1, lon1, lat2, lon2))

    geom_total = cum_miles[-1] or 1.0
    scale = total_miles / geom_total

    target_miles = [0.0]
    m = float(interval)
    while m < total_miles:
        target_miles.append(m)
        m += interval
    if total_miles > 0 and (total_miles - target_miles[-1]) > 1.0:
        target_miles.append(total_miles)

    checkpoints = []
    seg_ptr = 0
    for idx, tm in enumerate(target_miles):
        geom_target = tm / scale
        while seg_ptr < len(cum_miles) - 2 and cum_miles[seg_ptr + 1] < geom_target:
            seg_ptr += 1

        d0, d1 = cum_miles[seg_ptr], cum_miles[min(seg_ptr + 1, len(cum_miles) - 1)]
        lon0, lat0 = coords_lon_lat[seg_ptr]
        lon1, lat1 = coords_lon_lat[min(seg_ptr + 1, len(coords_lon_lat) - 1)]
        frac = ((geom_target - d0) / (d1 - d0)) if d1 > d0 else 0.0
        lat = lat0 + frac * (lat1 - lat0)
        lon = lon0 + frac * (lon1 - lon0)

        ratio = (tm / total_miles) if total_miles > 0 else 0.0
        eta_dt = departure_dt + timedelta(minutes=duration_minutes * ratio)
        prev_m = target_miles[idx - 1] if idx > 0 else 0.0
        seg_len = round(tm - prev_m, 1) if idx > 0 else min(float(interval), round(total_miles, 1))

        checkpoints.append(
            {
                "index": idx,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "mile_marker": round(tm, 1),
                "segment_miles": seg_len,
                "eta_iso": eta_dt.isoformat(),
                "eta_dt": eta_dt,
            }
        )
    return checkpoints


import time

_WEATHER_MEM_CACHE: dict[tuple[float, float], tuple[float, dict]] = {}
_CACHE_TTL_SEC = 600


def _fetch_open_meteo_batch(coords: list[tuple[float, float]]) -> dict[tuple[float, float], dict]:
    """Fetch 48+ hours of hourly weather for multiple coordinates in batched Open-Meteo HTTP calls."""
    now = time.time()
    out: dict[tuple[float, float], dict] = {}
    missing: list[tuple[float, float]] = []

    for gk in coords:
        cached = _WEATHER_MEM_CACHE.get(gk)
        if cached and (now - cached[0]) < _CACHE_TTL_SEC:
            out[gk] = cached[1]
        else:
            missing.append(gk)

    # Query Open-Meteo in chunks of up to 40 coordinates per HTTP request
    chunk_size = 40
    for i in range(0, len(missing), chunk_size):
        chunk = missing[i : i + chunk_size]
        lats = ",".join(str(c[0]) for c in chunk)
        lons = ",".join(str(c[1]) for c in chunk)
        try:
            resp = requests.get(
                OPEN_METEO_URL,
                params={
                    "latitude": lats,
                    "longitude": lons,
                    "hourly": "wind_speed_10m,rain,snowfall",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "forecast_days": 4,
                    "timezone": "UTC",
                },
                timeout=12,
            )
            resp.raise_for_status()
            payload = resp.json()
            items = payload if isinstance(payload, list) else [payload]
            for gk, item in zip(chunk, items):
                hourly = item.get("hourly", {}) if isinstance(item, dict) else {}
                out[gk] = hourly
                _WEATHER_MEM_CACHE[gk] = (now, hourly)
        except Exception:
            for gk in chunk:
                out[gk] = {}
    return out


def _extract_weather_at_time(hourly: dict, target_dt: datetime) -> tuple[float, float, float]:
    times = hourly.get("time", [])
    if not times:
        return 5.0, 0.0, 0.0

    target_utc = target_dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    target_str = target_utc.strftime("%Y-%m-%dT%H:00")
    try:
        idx = times.index(target_str)
    except ValueError:
        idx = min(len(times) - 1, max(0, int((target_utc - datetime.now(timezone.utc)).total_seconds() // 3600)))

    wind = float((hourly.get("wind_speed_10m") or [0])[idx] or 0.0)
    rain = float((hourly.get("rain") or [0])[idx] or 0.0)
    # Open-Meteo snowfall in inch-mode is already in inches/hr
    snow = float((hourly.get("snowfall") or [0])[idx] or 0.0)
    return round(wind, 1), round(rain, 2), round(snow, 2)


def analyze_routes(
    origin_query: str,
    destination_query: str,
    departure_iso: str,
    load_weight_lb: float,
    interval_miles: int = 25,
) -> dict:
    origin = geocode_place(origin_query)
    destination = geocode_place(destination_query)

    if departure_iso:
        clean_iso = departure_iso.replace("Z", "+00:00")
        departure_dt = datetime.fromisoformat(clean_iso)
        if departure_dt.tzinfo is None:
            departure_dt = departure_dt.replace(tzinfo=timezone.utc)
    else:
        departure_dt = datetime.now(timezone.utc)

    routes = fetch_three_routes(origin, destination)
    if not routes:
        raise ValueError("No drivable routes found between origin and destination.")

    # Sample checkpoints for each route
    grid_coords: dict[tuple[float, float], tuple[float, float]] = {}
    for route in routes:
        cps = sample_checkpoints(
            route["raw_coords_lon_lat"],
            route["distance_miles"],
            route["duration_minutes"],
            departure_dt,
            interval_miles=interval_miles,
        )
        route["checkpoints"] = cps
        for cp in cps:
            # 0.25-deg spatial deduplication (~17 mi) for fast Open-Meteo batching
            gk = (round(cp["lat"] * 4) / 4, round(cp["lon"] * 4) / 4)
            cp["grid_key"] = gk
            grid_coords[gk] = gk

    # Fetch weather in batched multi-coordinate requests (1-2 HTTP calls total)
    weather_cache = _fetch_open_meteo_batch(list(grid_coords.keys()))

    # Score each checkpoint and build 0-48h corridor heatmap timeline
    corridor_points_seen = set()
    corridor_points = []

    for route in routes:
        enriched_cps = []
        for cp in route["checkpoints"]:
            hourly = weather_cache.get(cp["grid_key"], {})
            wind, rain, snow = _extract_weather_at_time(hourly, cp["eta_dt"])
            risk = evaluate_checkpoint_risk(wind, rain, snow, load_weight_lb)
            enriched_cps.append(
                {
                    "index": cp["index"],
                    "lat": cp["lat"],
                    "lon": cp["lon"],
                    "mile_marker": cp["mile_marker"],
                    "segment_miles": cp["segment_miles"],
                    "eta_iso": cp["eta_iso"],
                    "wind_mph": wind,
                    "rain_in_hr": rain,
                    "snow_in_hr": snow,
                    "risk_level": risk["risk_level"],
                    "risk_score": risk["risk_score"],
                    "breakdown": risk["breakdown"],
                }
            )
            if cp["grid_key"] not in corridor_points_seen:
                corridor_points_seen.add(cp["grid_key"])
                corridor_points.append((cp["lat"], cp["lon"], hourly))

        route["checkpoints"] = enriched_cps
        route["summary"] = summarize_route_risk(
            enriched_cps, route["distance_miles"], route["duration_minutes"]
        )
        route.pop("raw_coords_lon_lat", None)

    ranked_routes = rank_routes(routes)

    # Precompute 0..48h forecast heatmap frames for smooth slider scrubbing
    heatmap_frames = []
    for offset_hr in range(0, 49):
        frame_dt = departure_dt + timedelta(hours=offset_hr)
        pts = []
        for lat, lon, hourly in corridor_points:
            wind, rain, snow = _extract_weather_at_time(hourly, frame_dt)
            risk = evaluate_checkpoint_risk(wind, rain, snow, load_weight_lb)
            pts.append(
                {
                    "lat": lat,
                    "lon": lon,
                    "risk_score": risk["risk_score"],
                    "risk_level": risk["risk_level"],
                    "wind_mph": wind,
                    "rain_in_hr": rain,
                    "snow_in_hr": snow,
                }
            )
        heatmap_frames.append(
            {
                "offset_hours": offset_hr,
                "timestamp_iso": frame_dt.isoformat(),
                "points": pts,
            }
        )

    return {
        "origin": origin,
        "destination": destination,
        "departure_iso": departure_dt.isoformat(),
        "load_weight_lb": load_weight_lb,
        "interval_miles": interval_miles,
        "routes": ranked_routes,
        "heatmap_frames": heatmap_frames,
    }
