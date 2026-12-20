import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../services/api";

export interface ExactLocationState {
  lat: number | null;
  lng: number | null;
  accuracy: number | null;
  address: string;
  source: "gps" | "manual" | "uninitialized";
  statusText: string;
}

const STORAGE_KEY = "qcivic_exact_location";

export function useExactLocation(autoDetectOnMount = true) {
  const [loc, setLoc] = useState<ExactLocationState>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (typeof parsed.lat === "number" && typeof parsed.lng === "number") {
          return {
            lat: parsed.lat,
            lng: parsed.lng,
            accuracy: parsed.accuracy ?? null,
            address: parsed.address || `${parsed.lat}, ${parsed.lng}`,
            source: parsed.source || "gps",
            statusText: `Exact location active: ${parsed.address || `${parsed.lat}, ${parsed.lng}`}`,
          };
        }
      }
    } catch {
      // ignore
    }
    return {
      lat: null,
      lng: null,
      accuracy: null,
      address: "",
      source: "uninitialized",
      statusText: "Detecting your precise GPS location...",
    };
  });

  const persistAndReverseGeocode = useCallback(
    async (lat: number, lng: number, source: "gps" | "manual", accuracy: number | null) => {
      let address = `${lat}, ${lng}`;
      try {
        const geo = await apiRequest<{ display_name?: string; locality?: string; city?: string }>(
          `/gis/reverse-geocode?lat=${lat}&lng=${lng}`
        );
        if (geo?.display_name) {
          address = geo.display_name;
        }
      } catch {
        // fallback to coordinates
      }
      const next: ExactLocationState = {
        lat,
        lng,
        accuracy,
        address,
        source,
        statusText:
          source === "gps"
            ? `Exact GPS (${lat}, ${lng}${accuracy ? `, ±${accuracy}m` : ""}) • ${address}`
            : `Selected Map Location (${lat}, ${lng}) • ${address}`,
      };
      setLoc(next);
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ lat, lng, accuracy, address, source })
      );
      return next;
    },
    []
  );

  const detectGps = useCallback(() => {
    if (!navigator.geolocation) {
      setLoc((prev) => ({
        ...prev,
        statusText: "Browser geolocation unavailable; click anywhere on the map to set your exact location.",
      }));
      return;
    }
    setLoc((prev) => ({ ...prev, statusText: "Acquiring precise GPS coordinates..." }));
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const la = Number(pos.coords.latitude.toFixed(6));
        const ln = Number(pos.coords.longitude.toFixed(6));
        persistAndReverseGeocode(la, ln, "gps", Math.round(pos.coords.accuracy));
      },
      () => {
        setLoc((prev) => ({
          ...prev,
          statusText:
            prev.lat !== null
              ? prev.statusText
              : "GPS permission denied or unavailable. Click anywhere on the map to pinpoint your exact location.",
        }));
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  }, [persistAndReverseGeocode]);

  const setManualLocation = useCallback(
    (lat: number, lng: number) => {
      persistAndReverseGeocode(lat, lng, "manual", null);
    },
    [persistAndReverseGeocode]
  );

  useEffect(() => {
    if (autoDetectOnMount && loc.lat === null) {
      detectGps();
    }
  }, [autoDetectOnMount, loc.lat, detectGps]);

  return {
    location: loc,
    detectGps,
    setManualLocation,
  };
}
