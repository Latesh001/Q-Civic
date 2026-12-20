import React, { useEffect, useRef } from "react";
import L from "leaflet";
import { Complaint, Ward, WasteBin } from "../types";

interface MapViewProps {
  center?: [number, number];
  zoom?: number;
  complaints?: Complaint[];
  wasteBins?: WasteBin[];
  wards?: Ward[];
  vehicles?: Array<{ id: number; registration_no: string; current_lat: number; current_lng: number; vehicle_type: string }>;
  workers?: Array<{
    id: number;
    name: string;
    role_title: string;
    department_code?: string | null;
    current_lat: number;
    current_lng: number;
    is_available: boolean;
    distance_km?: number;
  }>;
  routePolylines?: Array<{ coords: number[][]; color?: string; label?: string }>;
  selectedPin?: [number, number] | null;
  selectedWardId?: number | null;
  onSelectLocation?: (lat: number, lng: number) => void;
  onSelectComplaint?: (complaint: Complaint) => void;
  onSelectWard?: (ward: Ward) => void;
  heightClass?: string;
}

const CATEGORY_COLORS: Record<string, { color: string; symbol: string }> = {
  pothole: { color: "#ea580c", symbol: "P" },
  waste: { color: "#16a34a", symbol: "W" },
  drainage: { color: "#7c3aed", symbol: "D" },
  water: { color: "#0284c7", symbol: "H2O" },
  animal_welfare: { color: "#db2777", symbol: "A" },
  tree: { color: "#15803d", symbol: "T" },
};

function makeMarkerIcon(label: string, bg: string, size = 26) {
  return L.divIcon({
    className: "qcivic-marker",
    html: `<div style="background:${bg};color:#fff;width:${size}px;height:${size}px;border-radius:9999px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:10px;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);">${label}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

export const MapView: React.FC<MapViewProps> = ({
  center = [17.385, 78.4867],
  zoom = 12,
  complaints = [],
  wasteBins = [],
  wards = [],
  vehicles = [],
  workers = [],
  routePolylines = [],
  selectedPin = null,
  selectedWardId = null,
  onSelectLocation,
  onSelectComplaint,
  onSelectWard,
  heightClass = "h-80",
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current).setView(center, zoom);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    const lg = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = lg;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const handler = (e: L.LeafletMouseEvent) => {
      if (onSelectLocation) {
        onSelectLocation(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
      }
    };
    map.on("click", handler);
    return () => {
      map.off("click", handler);
    };
  }, [onSelectLocation]);

  useEffect(() => {
    const map = mapRef.current;
    if (map) {
      map.invalidateSize();
      map.setView(center, zoom, { animate: true });
    }
  }, [center[0], center[1], zoom]);

  useEffect(() => {
    const map = mapRef.current;
    if (map && selectedPin) {
      map.panTo(selectedPin, { animate: true });
    }
  }, [selectedPin?.[0], selectedPin?.[1]]);

  useEffect(() => {
    const lg = layerGroupRef.current;
    if (!lg) return;
    lg.clearLayers();

    // Ward boundary polygons
    wards.forEach((w) => {
      if (w.boundary_polygon && w.boundary_polygon.length >= 3) {
        const isSelected = selectedWardId === w.id;
        const poly = L.polygon(w.boundary_polygon as L.LatLngExpression[], {
          color: isSelected ? "#1d4ed8" : "#3b82f6",
          weight: isSelected ? 3 : 1.5,
          fillOpacity: isSelected ? 0.16 : 0.06,
        })
          .bindTooltip(`${w.name} (${w.code})`)
          .addTo(lg);
        if (onSelectWard) {
          poly.on("click", () => onSelectWard(w));
        }
      }
    });

    // Complaints with distinct category markers
    complaints.forEach((c) => {
      const style = CATEGORY_COLORS[c.category] || { color: "#475569", symbol: "?" };
      const marker = L.marker([c.latitude, c.longitude], {
        icon: makeMarkerIcon(style.symbol, style.color, c.severity_level === "Critical" ? 30 : 25),
      }).addTo(lg);
      marker.bindPopup(
        `<div style="min-width:180px"><strong>${c.tracking_code}</strong><br/>${c.title}<br/><small>${c.category} • ${c.severity_level} • ${c.status}</small></div>`
      );
      if (onSelectComplaint) {
        marker.on("click", () => onSelectComplaint(c));
      }
    });

    // Q-Waste IoT Bins
    wasteBins.forEach((b) => {
      const bg = b.fill_level_pct >= 85 ? "#dc2626" : b.fill_level_pct >= 65 ? "#d97706" : "#059669";
      L.marker([b.latitude, b.longitude], {
        icon: makeMarkerIcon(`${Math.round(b.fill_level_pct)}%`, bg, 26),
      })
        .bindPopup(`<strong>${b.bin_code}</strong><br/>${b.location_name}<br/>Fill: ${b.fill_level_pct}% (${b.waste_category})`)
        .addTo(lg);
    });

    // Vehicles
    vehicles.forEach((v) => {
      L.marker([v.current_lat, v.current_lng], {
        icon: makeMarkerIcon("V", "#0f172a", 24),
      })
        .bindPopup(`<strong>${v.registration_no}</strong><br/>${v.vehicle_type}`)
        .addTo(lg);
    });

    // Workers spotted on map
    workers.forEach((w) => {
      const bg = w.is_available ? "#0891b2" : "#64748b";
      L.marker([w.current_lat, w.current_lng], {
        icon: makeMarkerIcon("WK", bg, 25),
      })
        .bindPopup(
          `<div style="min-width:160px"><strong>${w.name}</strong><br/>${w.role_title}${w.department_code ? ` (${w.department_code})` : ""}<br/><small>${w.is_available ? "Available Nearby" : "On Duty"}${typeof w.distance_km === "number" ? ` • ${w.distance_km} km away` : ""}</small></div>`
        )
        .addTo(lg);
    });

    // Road-network / OSRM Route polylines
    routePolylines.forEach((rp) => {
      if (rp.coords && rp.coords.length >= 2) {
        const line = L.polyline(rp.coords as L.LatLngExpression[], {
          color: rp.color || "#2563eb",
          weight: 4,
          opacity: 0.85,
        }).addTo(lg);
        if (rp.label) line.bindTooltip(rp.label);
      }
    });

    // Citizen manual/GPS selected pin
    if (selectedPin) {
      L.marker(selectedPin, {
        icon: makeMarkerIcon("PIN", "#ef4444", 30),
      })
        .bindTooltip("Selected Issue Location")
        .addTo(lg);
    }
  }, [complaints, wasteBins, wards, vehicles, workers, routePolylines, selectedPin, selectedWardId, onSelectComplaint, onSelectWard]);

  return (
    <div className="space-y-2">
      <div
        ref={containerRef}
        className={`w-full ${heightClass} rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden shadow-sm`}
      />
      <div className="flex flex-wrap gap-3 text-xs text-slate-600 dark:text-slate-400">
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-orange-600 inline-block" /> Pothole (P)</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-green-600 inline-block" /> Waste (W)</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-violet-600 inline-block" /> Drainage (D)</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-sky-600 inline-block" /> Water (H2O)</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-pink-600 inline-block" /> Animal (A)</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-green-700 inline-block" /> Tree (T)</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-cyan-600 inline-block" /> Worker (WK)</span>
        <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-slate-900 inline-block" /> Vehicle (V)</span>
      </div>
    </div>
  );
};
