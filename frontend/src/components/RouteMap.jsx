import { useEffect, useRef } from 'react';
import L from 'leaflet';

const RISK_COLORS = {
  Low: '#22c55e',
  Moderate: '#eab308',
  High: '#f97316',
  Severe: '#ef4444',
  'No Travel': '#991b1b',
};

const ROUTE_COLORS = ['#10b981', '#38bdf8', '#a78bfa'];

function formatEta(iso) {
  try {
    return new Date(iso).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export default function RouteMap({
  routes,
  selectedRouteId,
  onSelectRoute,
  heatmapFrame,
  showHeatmap,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const routeLayerRef = useRef(null);
  const checkpointLayerRef = useRef(null);
  const heatLayerRef = useRef(null);
  const lastFitSignatureRef = useRef('');

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [39.5, -98.35],
      zoom: 4,
      zoomControl: true,
      preferCanvas: true,
    });

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    heatLayerRef.current = L.layerGroup().addTo(map);
    routeLayerRef.current = L.layerGroup().addTo(map);
    checkpointLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Render routes & checkpoints
  useEffect(() => {
    const map = mapRef.current;
    const routeLayer = routeLayerRef.current;
    const cpLayer = checkpointLayerRef.current;
    if (!map || !routeLayer || !cpLayer) return;

    routeLayer.clearLayers();
    cpLayer.clearLayers();

    if (!routes || routes.length === 0) return;

    const allPoints = [];

    // Draw non-selected routes first so selected sits on top
    const ordered = [
      ...routes.filter((r) => r.id !== selectedRouteId),
      ...routes.filter((r) => r.id === selectedRouteId),
    ];

    ordered.forEach((route) => {
      const isSelected = route.id === selectedRouteId;
      const idx = routes.findIndex((r) => r.id === route.id);
      const color = route.is_recommended
        ? '#10b981'
        : ROUTE_COLORS[idx % ROUTE_COLORS.length];

      const line = L.polyline(route.polyline || [], {
        color,
        weight: isSelected ? 6 : 3.5,
        opacity: isSelected ? 0.95 : 0.45,
        dashArray: isSelected ? null : '8 6',
      });

      line.on('click', () => onSelectRoute(route.id));
      line.bindTooltip(
        `${route.name} • ${route.distance_miles} mi • ${(route.duration_minutes / 60).toFixed(1)} hrs`,
        { sticky: true }
      );
      line.addTo(routeLayer);

      if (isSelected) {
        (route.polyline || []).forEach((pt) => allPoints.push(pt));
      }
    });

    // Draw checkpoints for selected route
    const activeRoute = routes.find((r) => r.id === selectedRouteId) || routes[0];
    if (activeRoute) {
      (activeRoute.checkpoints || []).forEach((cp, idx) => {
        const fillColor = RISK_COLORS[cp.risk_level] || '#22c55e';
        const isEndpoint = idx === 0 || idx === activeRoute.checkpoints.length - 1;
        const marker = L.circleMarker([cp.lat, cp.lon], {
          radius: isEndpoint ? 8 : 6,
          color: '#0f172a',
          weight: 2,
          fillColor,
          fillOpacity: 0.95,
        });

        const loadNote = cp.breakdown?.load_rule_applied
          ? `<div style="margin-top:4px;padding:3px 6px;background:#fef2f2;color:#991b1b;border-radius:4px;font-size:11px;font-weight:600;">${cp.breakdown.load_rule_applied}</div>`
          : '';

        marker.bindPopup(`
          <div style="font-family:system-ui,sans-serif;min-width:190px;color:#0f172a;">
            <div style="font-weight:700;font-size:13px;margin-bottom:4px;">
              Mile ${cp.mile_marker} — <span style="color:${fillColor}">${cp.risk_level}</span>
            </div>
            <div style="font-size:12px;color:#475569;margin-bottom:6px;">ETA: ${formatEta(cp.eta_iso)}</div>
            <div style="font-size:12px;line-height:1.5;">
              Wind: <b>${cp.wind_mph} mph</b><br/>
              Rain: <b>${cp.rain_in_hr} in/hr</b><br/>
              Snow: <b>${cp.snow_in_hr} in/hr</b>
            </div>
            ${loadNote}
          </div>
        `);
        marker.addTo(cpLayer);
      });
    }

    const sig = routes.map((r) => r.id + ':' + r.distance_miles).join('|');
    if (allPoints.length > 1 && lastFitSignatureRef.current !== sig) {
      lastFitSignatureRef.current = sig;
      map.fitBounds(L.latLngBounds(allPoints), { padding: [40, 40] });
    }
  }, [routes, selectedRouteId, onSelectRoute]);

  // Render smooth 0-48h weather heatmap corridor layer
  useEffect(() => {
    const heatLayer = heatLayerRef.current;
    if (!heatLayer) return;

    heatLayer.clearLayers();
    if (!showHeatmap || !heatmapFrame?.points?.length) return;

    const canvasRenderer = L.canvas({ padding: 0.5 });

    heatmapFrame.points.forEach((pt) => {
      let color = RISK_COLORS[pt.risk_level] || '#22c55e';
      // Show subtle calm-to-breezy shift even within Low risk so 48h scrubbing is visibly informative
      if (pt.risk_level === 'Low' && pt.wind_mph < 12 && pt.rain_in_hr === 0 && pt.snow_in_hr === 0) {
        color = '#0ea5e9';
      }
      const windRatio = Math.min(1, (pt.wind_mph || 0) / 55);
      const precipRatio = Math.min(1, ((pt.rain_in_hr || 0) + (pt.snow_in_hr || 0)) / 1.0);
      const dynamicIntensity = Math.max(pt.risk_score / 5, windRatio, precipRatio);
      const intensityOpacity = 0.16 + dynamicIntensity * 0.34;
      const radiusMeters = 20000 + dynamicIntensity * 28000;

      // Outer soft heat halo
      L.circle([pt.lat, pt.lon], {
        renderer: canvasRenderer,
        radius: radiusMeters * 1.45,
        stroke: false,
        fillColor: color,
        fillOpacity: intensityOpacity * 0.55,
        interactive: false,
      }).addTo(heatLayer);

      // Inner concentrated heat core
      L.circle([pt.lat, pt.lon], {
        renderer: canvasRenderer,
        radius: radiusMeters * 0.85,
        stroke: false,
        fillColor: color,
        fillOpacity: intensityOpacity,
        interactive: false,
      }).addTo(heatLayer);
    });
  }, [heatmapFrame, showHeatmap]);

  return <div ref={containerRef} className="w-full h-full" />;
}
