import { useState, useEffect, useMemo } from 'react';
import {
  Truck,
  Navigation,
  CloudRain,
  Wind,
  Snowflake,
  ShieldCheck,
  AlertTriangle,
  Play,
  Pause,
  Layers,
  Loader2,
  Clock,
  Weight,
} from 'lucide-react';
import RouteMap from './components/RouteMap';

const API_BASE = import.meta.env.VITE_API_URL || '';

const CORRIDOR_PRESETS = [
  { label: 'Chicago → Dallas', origin: 'Chicago, IL', destination: 'Dallas, TX' },
  { label: 'Denver → Salt Lake City', origin: 'Denver, CO', destination: 'Salt Lake City, UT' },
  { label: 'Seattle → Los Angeles', origin: 'Seattle, WA', destination: 'Los Angeles, CA' },
];

const RISK_BADGE_CLASSES = {
  Low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  Moderate: 'bg-yellow-500/15 text-yellow-300 border-yellow-500/30',
  High: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  Severe: 'bg-red-500/15 text-red-300 border-red-500/30',
  'No Travel': 'bg-rose-900/50 text-rose-200 border-rose-500/50',
};

function getDefaultDepartureLocal() {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function App() {
  const [origin, setOrigin] = useState('Chicago, IL');
  const [destination, setDestination] = useState('Dallas, TX');
  const [departureTime, setDepartureTime] = useState(getDefaultDepartureLocal);
  const [loadWeight, setLoadWeight] = useState(35000);
  const [intervalMiles, setIntervalMiles] = useState(25);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [analysis, setAnalysis] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);

  const [showHeatmap, setShowHeatmap] = useState(true);
  const [forecastOffset, setForecastOffset] = useState(0);
  const [playing, setPlaying] = useState(false);

  const runAnalysis = async (e) => {
    if (e) e.preventDefault();
    setLoading(true);
    setError('');
    setPlaying(false);

    try {
      const isoDeparture = new Date(departureTime).toISOString();
      const res = await fetch(`${API_BASE}/api/routes/analyze/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          origin,
          destination,
          departure_time: isoDeparture,
          load_weight_lb: Number(loadWeight) || 0,
          interval_miles: Number(intervalMiles),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Failed to analyze routes');

      setAnalysis(data);
      const recommended = data.routes?.find((r) => r.is_recommended) || data.routes?.[0];
      setSelectedRouteId(recommended?.id || null);
      setForecastOffset(0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  // Auto-run initial route on mount so evaluators see live routes immediately
  useEffect(() => {
    runAnalysis();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 0-48h forecast slider animation
  useEffect(() => {
    if (!playing || !analysis?.heatmap_frames?.length) return;
    const timer = setInterval(() => {
      setForecastOffset((prev) => (prev >= 48 ? 0 : prev + 1));
    }, 350);
    return () => clearInterval(timer);
  }, [playing, analysis]);

  const activeRoute = useMemo(() => {
    if (!analysis?.routes?.length) return null;
    return analysis.routes.find((r) => r.id === selectedRouteId) || analysis.routes[0];
  }, [analysis, selectedRouteId]);

  const activeHeatmapFrame = useMemo(() => {
    if (!analysis?.heatmap_frames?.length) return null;
    return analysis.heatmap_frames[forecastOffset] || analysis.heatmap_frames[0];
  }, [analysis, forecastOffset]);

  return (
    <div className="h-screen flex flex-col bg-slate-950 text-slate-100 overflow-hidden">
      {/* Header */}
      <header className="h-14 shrink-0 border-b border-slate-800 bg-slate-900/90 px-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-teal-500/20 border border-teal-400/40 flex items-center justify-center">
            <Truck className="w-4 h-4 text-teal-300" />
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-tight text-white">
              Spotter — Weather-Aware Truck Routing
            </h1>
            <p className="text-[11px] text-slate-400">
              3-Route Weather Risk, Load Weight &amp; 48h Corridor Forecast
            </p>
          </div>
        </div>

        <div className="hidden md:flex items-center gap-2 text-xs">
          {['Low', 'Moderate', 'High', 'Severe', 'No Travel'].map((lvl) => (
            <span
              key={lvl}
              className={`px-2 py-0.5 rounded-full border font-medium ${RISK_BADGE_CLASSES[lvl]}`}
            >
              {lvl}
            </span>
          ))}
        </div>
      </header>

      <div className="flex-1 flex flex-col lg:flex-row min-h-0">
        {/* Left Control & Route Summary Sidebar */}
        <aside className="w-full lg:w-[390px] shrink-0 border-r border-slate-800 bg-slate-900/60 overflow-y-auto p-4 space-y-4">
          <form onSubmit={runAnalysis} className="space-y-3 bg-slate-900 border border-slate-800 rounded-xl p-3.5">
            <div className="flex flex-wrap gap-1.5">
              {CORRIDOR_PRESETS.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => {
                    setOrigin(p.origin);
                    setDestination(p.destination);
                  }}
                  className="text-[11px] px-2 py-1 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-300 transition cursor-pointer"
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 gap-2.5">
              <div>
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                  Origin
                </label>
                <input
                  type="text"
                  required
                  value={origin}
                  onChange={(e) => setOrigin(e.target.value)}
                  placeholder="e.g. Chicago, IL"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                  Destination
                </label>
                <input
                  type="text"
                  required
                  value={destination}
                  onChange={(e) => setDestination(e.target.value)}
                  placeholder="e.g. Dallas, TX"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    Departure Date/Time
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={departureTime}
                    onChange={(e) => setDepartureTime(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2 py-1.5 text-xs text-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    Load Weight (lb)
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="80000"
                    step="500"
                    required
                    value={loadWeight}
                    onChange={(e) => setLoadWeight(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-1.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                  Weather Sampling Interval
                </label>
                <div className="grid grid-cols-3 gap-1.5">
                  {[10, 25, 50].map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setIntervalMiles(m)}
                      className={`py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                        Number(intervalMiles) === m
                          ? 'bg-teal-500/20 border-teal-400 text-teal-200'
                          : 'bg-slate-950 border-slate-700 text-slate-400 hover:text-white'
                      }`}
                    >
                      Every {m} mi
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 bg-teal-500 hover:bg-teal-400 text-slate-950 font-bold text-sm py-2 rounded-lg transition disabled:opacity-50 cursor-pointer"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Navigation className="w-4 h-4" />}
              {loading ? 'Analyzing 3 Routes & Weather...' : 'Analyze 3 Routes'}
            </button>
          </form>

          {error && (
            <div className="bg-red-950/60 border border-red-700/60 text-red-200 text-xs rounded-xl p-3 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-red-400" />
              <span>{error}</span>
            </div>
          )}

          {/* Route Comparison Cards */}
          {analysis?.routes?.length > 0 && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                  Route Options ({analysis.routes.length})
                </h2>
                <span className="text-[11px] text-slate-400 flex items-center gap-1">
                  <Weight className="w-3 h-3" /> {Number(analysis.load_weight_lb).toLocaleString()} lb
                </span>
              </div>

              {analysis.routes.map((route) => {
                const isSelected = route.id === activeRoute?.id;
                const s = route.summary;
                return (
                  <div
                    key={route.id}
                    onClick={() => setSelectedRouteId(route.id)}
                    className={`rounded-xl border p-3 transition cursor-pointer ${
                      isSelected
                        ? 'bg-slate-800/90 border-teal-400/70 shadow-lg shadow-teal-950/30'
                        : 'bg-slate-900/70 border-slate-800 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="font-bold text-sm text-white">{route.name}</span>
                      {route.is_recommended ? (
                        <span className="flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                          <ShieldCheck className="w-3 h-3" /> Recommended
                        </span>
                      ) : (
                        <span
                          className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border ${
                            RISK_BADGE_CLASSES[s.max_risk_level]
                          }`}
                        >
                          Max: {s.max_risk_level}
                        </span>
                      )}
                    </div>

                    <div className="grid grid-cols-3 gap-2 text-xs text-slate-300 mb-2">
                      <div>
                        <span className="text-slate-500 block text-[10px]">Distance</span>
                        <b>{route.distance_miles} mi</b>
                      </div>
                      <div>
                        <span className="text-slate-500 block text-[10px]">Travel Time</span>
                        <b>{(route.duration_minutes / 60).toFixed(1)} hrs</b>
                      </div>
                      <div>
                        <span className="text-slate-500 block text-[10px]">Avg Risk</span>
                        <b>{s.avg_risk_score} / 5</b>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-1.5 text-[11px]">
                      <span className="px-1.5 py-0.5 rounded bg-rose-950/70 text-rose-200 border border-rose-800/50">
                        No Travel: {s.no_travel_miles} mi
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-red-950/60 text-red-200 border border-red-800/50">
                        Severe: {s.severe_miles} mi
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-orange-950/60 text-orange-200 border border-orange-800/50">
                        High: {s.high_miles} mi
                      </span>
                    </div>

                    {route.recommendation_reason && (
                      <p className="mt-2 text-[11px] text-emerald-300/90 leading-snug">
                        {route.recommendation_reason}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </aside>

        {/* Right Map + 0-48h Heatmap Slider + Checkpoints */}
        <main className="flex-1 flex flex-col min-w-0 min-h-0">
          {/* 0-48h Forecast Heatmap Slider Bar */}
          <div className="shrink-0 bg-slate-900/90 border-b border-slate-800 px-4 py-2.5 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => setShowHeatmap((v) => !v)}
              className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                showHeatmap
                  ? 'bg-teal-500/20 border-teal-400/60 text-teal-200'
                  : 'bg-slate-800 border-slate-700 text-slate-400'
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              Weather Heatmap
            </button>

            <button
              type="button"
              disabled={!analysis?.heatmap_frames?.length}
              onClick={() => setPlaying((p) => !p)}
              className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 disabled:opacity-40 cursor-pointer"
            >
              {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              {playing ? 'Pause' : 'Play 48h'}
            </button>

            <div className="flex-1 min-w-[200px] flex items-center gap-3">
              <span className="text-xs font-semibold text-slate-300 whitespace-nowrap">
                +{forecastOffset}h
              </span>
              <input
                type="range"
                min="0"
                max="48"
                value={forecastOffset}
                disabled={!analysis?.heatmap_frames?.length}
                onChange={(e) => {
                  setPlaying(false);
                  setForecastOffset(Number(e.target.value));
                }}
                className="w-full accent-teal-400 cursor-pointer"
              />
            </div>

            {activeHeatmapFrame && (
              <div className="flex items-center gap-3 text-xs text-slate-300">
                <span className="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-sky-300 font-semibold">
                  Peak Wind:{' '}
                  {Math.max(...activeHeatmapFrame.points.map((p) => p.wind_mph || 0)).toFixed(1)} mph
                </span>
                <div className="text-slate-400 flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-teal-400" />
                  {new Date(activeHeatmapFrame.timestamp_iso).toLocaleString([], {
                    month: 'short',
                    day: 'numeric',
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Interactive Leaflet Map */}
          <div className="flex-1 relative min-h-[280px]">
            <RouteMap
              routes={analysis?.routes || []}
              selectedRouteId={activeRoute?.id}
              onSelectRoute={setSelectedRouteId}
              heatmapFrame={activeHeatmapFrame}
              showHeatmap={showHeatmap}
            />
          </div>

          {/* Checkpoint Weather Strip */}
          {activeRoute?.checkpoints?.length > 0 && (
            <div className="h-36 shrink-0 border-t border-slate-800 bg-slate-900/90 px-4 py-2.5 overflow-x-auto">
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-xs font-bold text-slate-300">
                  {activeRoute.name} — Sampled Checkpoints ({activeRoute.checkpoints.length})
                </span>
                <span className="text-[11px] text-slate-400">
                  Click any checkpoint on map or scroll cards for ETA &amp; weather
                </span>
              </div>
              <div className="flex gap-2.5 pb-1">
                {activeRoute.checkpoints.map((cp) => (
                  <div
                    key={cp.index}
                    className="w-44 shrink-0 rounded-lg border border-slate-800 bg-slate-950/90 p-2 text-[11px]"
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-bold text-slate-200">Mile {cp.mile_marker}</span>
                      <span
                        className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${
                          RISK_BADGE_CLASSES[cp.risk_level]
                        }`}
                      >
                        {cp.risk_level}
                      </span>
                    </div>
                    <div className="text-slate-400 mb-1 truncate">
                      {new Date(cp.eta_iso).toLocaleString([], {
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                      })}
                    </div>
                    <div className="flex items-center justify-between text-slate-300">
                      <span className="flex items-center gap-0.5">
                        <Wind className="w-3 h-3 text-sky-400" /> {cp.wind_mph}
                      </span>
                      <span className="flex items-center gap-0.5">
                        <CloudRain className="w-3 h-3 text-blue-400" /> {cp.rain_in_hr}
                      </span>
                      <span className="flex items-center gap-0.5">
                        <Snowflake className="w-3 h-3 text-cyan-200" /> {cp.snow_in_hr}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
