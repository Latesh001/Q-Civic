import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, LocateFixed, MapPin, Send, Sparkles } from "lucide-react";
import { Layout } from "../components/Layout";
import { MapView } from "../components/MapView";
import { CameraCapture } from "../components/CameraCapture";
import { VoiceInput } from "../components/VoiceInput";
import { SeverityBadge } from "../components/SeverityBadge";
import { ComplaintDetailModal } from "../components/ComplaintDetailModal";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";
import { Complaint, Ward } from "../types";

export const CitizenDashboard: React.FC = () => {
  const { language, t } = useAuth();
  const [myComplaints, setMyComplaints] = useState<Complaint[]>([]);
  const [nearbyComplaints, setNearbyComplaints] = useState<Complaint[]>([]);
  const [wards, setWards] = useState<Ward[]>([]);
  const [selectedWardId, setSelectedWardId] = useState<number | null>(null);
  const [areaSnapshot, setAreaSnapshot] = useState<any>(null);
  const [selectedComplaint, setSelectedComplaint] = useState<Complaint | null>(null);
  const [activeTab, setActiveTab] = useState<"raise" | "my" | "nearby">("raise");

  // Complaint Form State
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [voiceTranscript, setVoiceTranscript] = useState("");
  const [categoryHint, setCategoryHint] = useState<string>("");
  const [lat, setLat] = useState<number>(() => {
    try {
      const saved = localStorage.getItem("qcivic_exact_location");
      if (saved) {
        const p = JSON.parse(saved);
        if (typeof p.lat === "number") return p.lat;
      }
    } catch {}
    return 20.5937;
  });
  const [lng, setLng] = useState<number>(() => {
    try {
      const saved = localStorage.getItem("qcivic_exact_location");
      if (saved) {
        const p = JSON.parse(saved);
        if (typeof p.lng === "number") return p.lng;
      }
    } catch {}
    return 78.9629;
  });
  const [hasExactPin, setHasExactPin] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem("qcivic_exact_location");
      return Boolean(saved && typeof JSON.parse(saved).lat === "number");
    } catch {
      return false;
    }
  });
  const [gpsLat, setGpsLat] = useState<number | null>(null);
  const [gpsLng, setGpsLng] = useState<number | null>(null);
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const [manuallyCorrected, setManuallyCorrected] = useState(false);
  const [streetName, setStreetName] = useState("");
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [metadata, setMetadata] = useState<Record<string, any>>({});
  const [locStatus, setLocStatus] = useState<string>("Default city pin selected. Use GPS or click map to set exact issue spot.");
  const [previewCls, setPreviewCls] = useState<any>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const loadLocationData = async (targetLat: number, targetLng: number, wardId: number | null = null) => {
    try {
      const wardParam = wardId !== null ? `&ward_id=${wardId}` : "";
      const [near, snap] = await Promise.all([
        apiRequest<Complaint[]>(`/complaints/nearby?lat=${targetLat}&lng=${targetLng}&radius_km=5.0&include_synthetic=false${wardParam}`),
        apiRequest<any>(`/gis/area-snapshot?lat=${targetLat}&lng=${targetLng}&radius_km=5.0&include_synthetic=false${wardParam}`),
      ]);
      setNearbyComplaints(near);
      setAreaSnapshot(snap);
      localStorage.setItem("qcivic_exact_location", JSON.stringify({ lat: targetLat, lng: targetLng, wardId: snap?.ward?.id ?? wardId }));
      if (snap?.ward) {
        setSelectedWardId(snap.ward.id);
        localStorage.setItem("qcivic_selected_ward_id", String(snap.ward.id));
      } else {
        setSelectedWardId(null);
        localStorage.removeItem("qcivic_selected_ward_id");
      }
      if (snap?.location_address) {
        const addrText = snap.location_address.street_name || snap.location_address.locality || "";
        if (addrText) {
          setStreetName((prev) => prev || addrText);
        }
      }
    } catch {
      // ignore
    }
  };

  const loadData = async () => {
    try {
      const [mine, wList] = await Promise.all([
        apiRequest<Complaint[]>("/complaints/my"),
        apiRequest<Ward[]>("/gis/wards"),
      ]);
      setMyComplaints(mine);
      setWards(wList);
      const savedLocRaw = localStorage.getItem("qcivic_exact_location");
      if (savedLocRaw) {
        const savedLoc = JSON.parse(savedLocRaw);
        if (typeof savedLoc.lat === "number" && typeof savedLoc.lng === "number") {
          setLat(savedLoc.lat);
          setLng(savedLoc.lng);
          setSelectedWardId(savedLoc.wardId ?? null);
          await loadLocationData(savedLoc.lat, savedLoc.lng, savedLoc.wardId ?? null);
          return;
        }
      }
    } catch {
      // ignore
    }
    await loadLocationData(lat, lng, selectedWardId);
  };

  useEffect(() => {
    loadData();
    detectLocation();
  }, []);

  // Auto-classify preview when title/description changes
  useEffect(() => {
    if (title.trim().length < 4 && description.trim().length < 6) {
      setPreviewCls(null);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const fd = new FormData();
        fd.append("title", title || "Civic issue");
        fd.append("description", description || title);
        if (categoryHint) fd.append("category", categoryHint);
        fd.append("module_metadata", JSON.stringify(metadata));
        const res = await apiRequest("/complaints/preview-classification", { method: "POST", body: fd });
        setPreviewCls(res);
      } catch {
        // ignore
      }
    }, 450);
    return () => clearTimeout(timer);
  }, [title, description, categoryHint, metadata]);

  const detectLocation = () => {
    if (!navigator.geolocation) {
      setLocStatus("Browser geolocation unavailable; click the interactive map to place your pin.");
      return;
    }
    setLocStatus("Requesting location permission (only used for this complaint, never tracked in background)...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const la = Number(pos.coords.latitude.toFixed(6));
        const ln = Number(pos.coords.longitude.toFixed(6));
        setLat(la);
        setLng(ln);
        setHasExactPin(true);
        setGpsLat(la);
        setGpsLng(ln);
        setAccuracy(Math.round(pos.coords.accuracy));
        setManuallyCorrected(false);
        setStreetName("");
        setLocStatus(`Exact GPS captured (±${Math.round(pos.coords.accuracy)}m). Click map anytime if the issue is elsewhere.`);
        loadLocationData(la, ln, null);
      },
      () => {
        setLocStatus("Location permission denied or unavailable. Please click directly on the interactive map to set the issue pin.");
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  };

  const handleMapClick = (newLat: number, newLng: number) => {
    setLat(newLat);
    setLng(newLng);
    setHasExactPin(true);
    setSelectedWardId(null);
    setStreetName("");
    setManuallyCorrected(true);
    setLocStatus(`Exact pin positioned at (${newLat}, ${newLng}).`);
    loadLocationData(newLat, newLng, null);
  };

  const handleWardSelect = (ward: Ward) => {
    setSelectedWardId(ward.id);
    localStorage.setItem("qcivic_selected_ward_id", String(ward.id));
    setLat(ward.centroid_lat);
    setLng(ward.centroid_lng);
    setHasExactPin(true);
    setStreetName("");
    setManuallyCorrected(true);
    setLocStatus(`Selected area: ${ward.name} (${ward.zone}).`);
    loadLocationData(ward.centroid_lat, ward.centroid_lng, ward.id);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(null);
    try {
      const fd = new FormData();
      fd.append("title", title);
      fd.append("description", description);
      if (categoryHint) fd.append("category", categoryHint);
      if (voiceTranscript) fd.append("voice_transcript", voiceTranscript);
      fd.append("language", language);
      fd.append("latitude", String(lat));
      fd.append("longitude", String(lng));
      if (gpsLat !== null) fd.append("citizen_gps_lat", String(gpsLat));
      if (gpsLng !== null) fd.append("citizen_gps_lng", String(gpsLng));
      if (accuracy !== null) fd.append("location_accuracy_m", String(accuracy));
      fd.append("location_manually_corrected", String(manuallyCorrected));
      fd.append("street_name", streetName);
      fd.append("module_metadata", JSON.stringify(metadata));
      if (imageFile) fd.append("image", imageFile);

      const created = await apiRequest<Complaint>("/complaints", { method: "POST", body: fd });
      setSubmitSuccess(`Submitted! Tracking ID: ${created.tracking_code} • Routed to ${created.department_name}`);
      setTitle("");
      setDescription("");
      setVoiceTranscript("");
      setImageFile(null);
      await loadData();
      setActiveTab("my");
    } catch (err: any) {
      setSubmitError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">{t("appTitle")} Citizen Portal</h1>
            <p className="text-sm text-slate-500">Report civic issues with camera evidence, smart GIS pinpointing, and live quantum-routed tracking.</p>
          </div>
          <div className="flex gap-2 bg-white dark:bg-slate-900 p-1 rounded-xl border border-slate-200 dark:border-slate-800">
            {[
              { id: "raise", label: t("raiseComplaint") },
              { id: "my", label: `${t("myComplaints")} (${myComplaints.length})` },
              { id: "nearby", label: `${t("nearbyIssues")} (${nearbyComplaints.length})` },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  activeTab === tab.id ? "bg-civic-600 text-white" : "text-slate-600 dark:text-slate-300"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {submitSuccess && (
          <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-900/30 border border-emerald-200 text-emerald-800 dark:text-emerald-200 text-sm flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            {submitSuccess}
          </div>
        )}

        {activeTab === "raise" && (
          <div className="grid lg:grid-cols-2 gap-6">
            <form onSubmit={handleSubmit} className="bg-white dark:bg-slate-900 rounded-2xl p-6 border border-slate-200 dark:border-slate-800 shadow-sm space-y-4">
              <h2 className="font-bold text-lg">{t("raiseComplaint")}</h2>

              <div>
                <label className="block text-xs font-semibold mb-1">Issue Title</label>
                <input
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., Deep pothole on central lane near school"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="text-xs font-semibold">Description</label>
                  <VoiceInput
                    language={language}
                    label={t("voiceInput")}
                    onTranscript={(txt) => {
                      setVoiceTranscript(txt);
                      setDescription((prev) => (prev ? `${prev} ${txt}` : txt));
                    }}
                  />
                </div>
                <textarea
                  required
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Describe the civic hazard, road/site details, or urgency..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
                />
              </div>

              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold mb-1">Category (Optional Auto-Detect)</label>
                  <select
                    value={categoryHint}
                    onChange={(e) => setCategoryHint(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
                  >
                    <option value="">Auto-Identify via AI</option>
                    <option value="pothole">Road Pothole / Surface</option>
                    <option value="waste">Garbage / Smart Waste</option>
                    <option value="drainage">Drainage & Sewage</option>
                    <option value="water">Water Supply / Leak</option>
                    <option value="animal_welfare">Animal Welfare / Stray</option>
                    <option value="tree">Roadside Tree Hazard</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Street / Landmark</label>
                  <input
                    value={streetName}
                    onChange={(e) => setStreetName(e.target.value)}
                    placeholder="Street name or nearby school/hospital"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
                  />
                </div>
              </div>

              {/* Module-specific context selectors */}
              {(categoryHint === "pothole" || previewCls?.predicted_category === "pothole") && (
                <div className="grid grid-cols-3 gap-2 p-3 rounded-xl bg-orange-50/70 dark:bg-orange-900/20 border border-orange-200 dark:border-orange-800 text-xs">
                  <select
                    onChange={(e) => setMetadata({ ...metadata, road_category: e.target.value })}
                    className="px-2 py-1.5 rounded border bg-white dark:bg-slate-800"
                  >
                    <option value="residential">Residential Road</option>
                    <option value="main_road">Main Road</option>
                    <option value="highway">Highway</option>
                  </select>
                  <select
                    onChange={(e) => setMetadata({ ...metadata, pothole_position: e.target.value })}
                    className="px-2 py-1.5 rounded border bg-white dark:bg-slate-800"
                  >
                    <option value="roadside">Roadside</option>
                    <option value="central_lane">Central Traffic Lane</option>
                    <option value="shoulder">Road Shoulder</option>
                  </select>
                  <select
                    onChange={(e) => setMetadata({ ...metadata, damage_extent: e.target.value })}
                    className="px-2 py-1.5 rounded border bg-white dark:bg-slate-800"
                  >
                    <option value="small">Small</option>
                    <option value="moderate">Moderate</option>
                    <option value="large">Large / Deep</option>
                  </select>
                </div>
              )}

              {(categoryHint === "tree" || previewCls?.predicted_category === "tree") && (
                <div className="flex flex-wrap gap-3 p-3 rounded-xl bg-green-50/70 dark:bg-green-900/20 border border-green-200 text-xs">
                  <label className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      onChange={(e) => setMetadata({ ...metadata, near_electrical_line: e.target.checked })}
                    />
                    Near Electrical Lines
                  </label>
                  <label className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      onChange={(e) => setMetadata({ ...metadata, blocking_road: e.target.checked })}
                    />
                    Blocking Road Directly
                  </label>
                </div>
              )}

              {(categoryHint === "water" || previewCls?.predicted_category === "water") && (
                <label className="inline-flex items-center gap-2 text-xs text-red-700 dark:text-red-300">
                  <input
                    type="checkbox"
                    onChange={(e) => setMetadata({ ...metadata, suspected_contamination: e.target.checked })}
                  />
                  Suspected drinking water contamination (triggers immediate laboratory escalation)
                </label>
              )}

              {(categoryHint === "animal_welfare" || previewCls?.predicted_category === "animal_welfare") && (
                <div className="flex gap-4 text-xs">
                  <label className="inline-flex items-center gap-1.5">
                    <input type="checkbox" onChange={(e) => setMetadata({ ...metadata, bite_incident: e.target.checked })} />
                    Dog bite incident (displays emergency medical guidance)
                  </label>
                  <label className="inline-flex items-center gap-1.5">
                    <input type="checkbox" onChange={(e) => setMetadata({ ...metadata, injured_animal: e.target.checked })} />
                    Injured animal needs rescue
                  </label>
                </div>
              )}

              <CameraCapture
                captureLabel={t("capturePhoto")}
                uploadLabel={t("uploadPhoto")}
                onImageSelected={(file) => setImageFile(file)}
              />

              {previewCls && (
                <div className="p-3 rounded-xl bg-civic-50 dark:bg-civic-900/30 border border-civic-200 dark:border-civic-800 text-xs space-y-1">
                  <div className="font-semibold flex items-center gap-1.5 text-civic-700 dark:text-blue-300">
                    <Sparkles className="w-3.5 h-3.5" />
                    Intelligent Routing Preview ({Math.round(previewCls.classification_confidence * 100)}% confidence)
                  </div>
                  <div className="flex flex-wrap gap-3 items-center">
                    <span>{t("predictedCategory")}: <strong>{previewCls.predicted_category}</strong></span>
                    <span>{t("responsibleDept")}: <strong>{previewCls.department_name}</strong></span>
                    <span>{t("estimatedSeverity")}: <SeverityBadge level={previewCls.estimated_severity} score={previewCls.estimated_priority_score} /></span>
                  </div>
                </div>
              )}

              {submitError && (
                <div className="p-2.5 rounded-lg bg-red-50 text-red-700 text-xs flex items-center gap-1.5">
                  <AlertCircle className="w-4 h-4" /> {submitError}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 rounded-xl bg-civic-600 hover:bg-civic-700 text-white font-semibold text-sm inline-flex items-center justify-center gap-2 transition"
              >
                <Send className="w-4 h-4" />
                {submitting ? "Verifying & Submitting..." : t("submitComplaint")}
              </button>
            </form>

            {/* Interactive GIS Map */}
            <div className="bg-white dark:bg-slate-900 rounded-2xl p-6 border border-slate-200 dark:border-slate-800 shadow-sm space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-bold text-base flex items-center gap-1.5">
                  <MapPin className="w-4 h-4 text-red-600" /> Issue Geolocation & Map Pin
                </h2>
                <button
                  type="button"
                  onClick={detectLocation}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-slate-700 text-white text-xs font-medium"
                >
                  <LocateFixed className="w-3.5 h-3.5" /> {t("detectLocation")}
                </button>
              </div>
              <p className="text-xs text-slate-500">{locStatus} {t("manualPinHint")}</p>
              <div className="text-xs font-mono bg-slate-100 dark:bg-slate-800 px-3 py-1.5 rounded-lg flex flex-wrap justify-between gap-2">
                <span>Pin: {lat}, {lng} {manuallyCorrected ? "(Manual)" : "(GPS)"}</span>
                <span className="text-civic-600 font-semibold">
                  {areaSnapshot?.ward
                    ? `${areaSnapshot.ward.name} • ${areaSnapshot.ward.zone}`
                    : areaSnapshot?.location_address?.display_name || "Exact Location"}
                </span>
              </div>
              <MapView
                center={[lat, lng]}
                zoom={hasExactPin ? 15 : 5}
                wards={[]}
                selectedWardId={selectedWardId}
                complaints={nearbyComplaints}
                wasteBins={areaSnapshot?.waste_bins || []}
                selectedPin={hasExactPin ? [lat, lng] : null}
                onSelectLocation={handleMapClick}
                onSelectWard={handleWardSelect}
                heightClass="h-96"
              />
              {areaSnapshot?.sector_breakdown && (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 pt-1">
                  {areaSnapshot.sector_breakdown.map((sb: any) => (
                    <div key={sb.code} className="px-2.5 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-800 text-[11px] flex justify-between">
                      <span className="truncate">{sb.name.split("&")[0]}</span>
                      <strong>{sb.count}</strong>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === "my" && (
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
            {myComplaints.length === 0 ? (
              <div className="col-span-full p-8 text-center text-sm text-slate-500 bg-white dark:bg-slate-900 rounded-2xl border">
                {t("noData")}
              </div>
            ) : (
              myComplaints.map((c) => (
                <div
                  key={c.id}
                  onClick={() => setSelectedComplaint(c)}
                  className="bg-white dark:bg-slate-900 rounded-xl p-4 border border-slate-200 dark:border-slate-800 hover:border-civic-500 cursor-pointer shadow-sm space-y-2 transition"
                >
                  <div className="flex justify-between items-center">
                    <span className="text-xs font-mono text-slate-500">{c.tracking_code}</span>
                    <SeverityBadge level={c.severity_level} score={c.priority_score} />
                  </div>
                  <h3 className="font-semibold text-sm line-clamp-1">{c.title}</h3>
                  <p className="text-xs text-slate-500 line-clamp-2">{c.description}</p>
                  <div className="flex justify-between items-center pt-1 text-xs">
                    <span className="px-2 py-0.5 rounded bg-civic-50 text-civic-700 dark:bg-civic-900/40 dark:text-blue-300 font-medium">
                      {c.status}
                    </span>
                    <span className="text-slate-400">{c.ward_name}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "nearby" && (
          <div className="bg-white dark:bg-slate-900 rounded-2xl p-6 border border-slate-200 dark:border-slate-800 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-bold text-lg">{t("nearbyIssues")} — {areaSnapshot?.ward ? `${areaSnapshot.ward.name} (${areaSnapshot.ward.zone})` : "Selected Pin"}</h2>
                <p className="text-xs text-slate-500">Click any area on the map or pick a ward below to inspect issues & Q-Waste bins across all 6 sectors for that location.</p>
              </div>
              <div className="flex flex-wrap gap-2 items-center">
                <button
                  type="button"
                  onClick={detectLocation}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-slate-700 text-white text-xs font-medium"
                >
                  <LocateFixed className="w-3.5 h-3.5" /> {t("detectLocation")}
                </button>
              </div>
            </div>

            {areaSnapshot?.sector_breakdown && (
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
                {areaSnapshot.sector_breakdown.map((sb: any) => (
                  <div key={sb.code} className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs">
                    <div className="text-slate-500 truncate">{sb.name.split("&")[0]}</div>
                    <div className="font-bold text-base mt-0.5">{sb.count} issues</div>
                  </div>
                ))}
              </div>
            )}

            <MapView
              center={[lat, lng]}
              zoom={hasExactPin ? 15 : 5}
              wards={[]}
              selectedWardId={selectedWardId}
              selectedPin={hasExactPin ? [lat, lng] : null}
              complaints={nearbyComplaints}
              wasteBins={areaSnapshot?.waste_bins || []}
              vehicles={areaSnapshot?.vehicles || []}
              onSelectLocation={handleMapClick}
              onSelectWard={handleWardSelect}
              onSelectComplaint={(c) => setSelectedComplaint(c)}
              heightClass="h-[460px]"
            />
          </div>
        )}

        {selectedComplaint && (
          <ComplaintDetailModal
            complaint={selectedComplaint}
            allowCitizenActions={true}
            onClose={() => setSelectedComplaint(null)}
            onUpdated={() => {
              loadData();
              setSelectedComplaint(null);
            }}
          />
        )}
      </div>
    </Layout>
  );
};
