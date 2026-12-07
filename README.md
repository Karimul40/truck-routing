# Spotter — Weather-Aware Truck Routing

A full-stack **React + Django** web application that helps truck drivers choose the safest route based on **weather conditions, load weight, and travel time**.

- **Live Hosted App:** https://spotter-truck-routing-gilt.vercel.app
- **Live Django API:** https://spotter-truck-routing-api-viry.onrender.com/api/health/
- **GitHub Repository:** https://github.com/Karimul40/truck-routing

---

## Features

- **3 Route Options:** Generates 3 distinct drivable routes using **OSRM** (`router.project-osrm.org`), with automatic perpendicular detour routing when fewer than 3 native alternatives are returned.
- **ETA-Based Weather Sampling:** Samples hourly weather forecasts from **Open-Meteo** at every **10 / 25 / 50 miles** along each route using the truck's estimated arrival time (ETA) at each checkpoint.
- **Exact Risk & Load Rules:**
  - **Wind (mph):** `<25` Low, `25–34` Moderate, `35–44` High, `45–54` Severe, `≥55` No Travel
  - **Rain (in/hr):** `<0.10` Low, `0.10–0.25` Moderate, `0.25–0.50` High, `0.50–1.00` Severe, `>1.00` No Travel
  - **Snow (in/hr):** `<0.5` Low, `0.5–1.0` Moderate, `1.0–2.0` High, `2.0–3.0` Severe, `>3.0` No Travel
  - **Load Overrides:**
    - `≥55 mph` → **No Travel** for any load
    - `45–54 mph` + `>30,000 lb` → **No Travel**
    - `35–44 mph` + `>40,000 lb` → **Severe**
- **Route Recommendation:** Ranks routes preferring: (1) zero No Travel miles, (2) fewest Severe miles, (3) fewest High miles, (4) lowest average risk, (5) shortest travel time.
- **Interactive Map & 0–48h Heatmap Slider:** Built with **Leaflet** (`preferCanvas: true`), color-coded checkpoints with ETA/weather popups, and a smooth **0–48 hour corridor weather heatmap** with Play/Pause animation.

---

## Local Setup & Run

### 1. Backend (Django)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py test
python manage.py runserver 8000
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.
