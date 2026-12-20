import React, { useEffect, useState } from "react";
import { CheckCircle2, ClipboardCheck, HandHeart, LocateFixed, Navigation, Shuffle, Upload } from "lucide-react";
import { Layout } from "../components/Layout";
import { MapView } from "../components/MapView";
import { SeverityBadge } from "../components/SeverityBadge";
import { ComplaintDetailModal } from "../components/ComplaintDetailModal";
import { useAuth } from "../context/AuthContext";
import { useExactLocation } from "../hooks/useExactLocation";
import { apiRequest } from "../services/api";
import { Complaint } from "../types";

export const FieldDashboard: React.FC = () => {
  const { user } = useAuth();
  const isFieldWorkerOnly = user?.role === "field_worker";
  const { location: exactLoc, detectGps, setManualLocation } = useExactLocation(true);
  const [inspectionQueue, setInspectionQueue] = useState<Complaint[]>([]);
  const [assignments, setAssignments] = useState<any[]>([]);
  const [nearbyOpenIssues, setNearbyOpenIssues] = useState<Complaint[]>([]);
  const [spottedWorkers, setSpottedWorkers] = useState<any[]>([]);
  const [selectedComplaint, setSelectedComplaint] = useState<Complaint | null>(null);
  const [completionFiles, setCompletionFiles] = useState<Record<number, File | null>>({});
  const [completionNotes, setCompletionNotes] = useState<Record<number, string>>({});
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const activeLat = exactLoc.lat ?? 17.385;
  const activeLng = exactLoc.lng ?? 78.4867;

  const loadFieldData = async () => {
    try {
      const locParams =
        exactLoc.lat !== null && exactLoc.lng !== null
          ? `&lat=${exactLoc.lat}&lng=${exactLoc.lng}&radius_km=15`
          : "";
      const [assigns, insp, nearbyRes] = await Promise.all([
        apiRequest<any[]>(`/field/assignments${locParams ? `?${locParams.slice(1)}` : ""}`),
        isFieldWorkerOnly
          ? Promise.resolve([])
          : apiRequest<Complaint[]>(`/field/inspection-queue?include_synthetic=false${locParams}`).catch(() => []),
        apiRequest<{ issues: Complaint[]; spotted_workers: any[] }>(
          `/field/nearby-open-issues?lat=${activeLat}&lng=${activeLng}&radius_km=15`
        ).catch(() => ({ issues: [], spotted_workers: [] })),
      ]);
      setAssignments(assigns);
      setInspectionQueue(insp);
      setNearbyOpenIssues(nearbyRes.issues || []);
      setSpottedWorkers(nearbyRes.spotted_workers || []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadFieldData();
  }, [exactLoc.lat, exactLoc.lng]);

  const spotMeRandomly = async () => {
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append("lat", String(activeLat));
      fd.append("lng", String(activeLng));
      fd.append("randomize_nearby", "true");
      const res = await apiRequest<any>("/field/worker-location", { method: "POST", body: fd });
      setManualLocation(res.current_lat, res.current_lng);
      setStatusMsg(`Spotted ${res.name} on map at ${res.current_lat}, ${res.current_lng}.`);
      loadFieldData();
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  };

  const claimNearbyIssue = async (complaintId: number) => {
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append("lat", String(activeLat));
      fd.append("lng", String(activeLng));
      fd.append("notes", "Nearby responder took responsibility via cross-sector map dispatch");
      const res = await apiRequest<any>(`/field/issues/${complaintId}/claim`, { method: "POST", body: fd });
      setStatusMsg(
        `You took responsibility for ${res.tracking_code} (${res.distance_km} km away, ETA ${res.eta_min} min). Citizen notified by email.`
      );
      loadFieldData();
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  };

  const updateAssignment = async (id: number, status: string) => {
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append("status", status);
      fd.append("notes", completionNotes[id] || `Updated to ${status}`);
      if (completionFiles[id]) {
        fd.append("completion_image", completionFiles[id] as File);
      }
      await apiRequest(`/field/assignments/${id}/update`, { method: "POST", body: fd });
      setStatusMsg(`Assignment #${id} updated to ${status}. Return email sent to citizen.`);
      loadFieldData();
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  };

  const navPolylines = assignments
    .filter((a) => a.navigation_route?.polyline || a.navigation_route?.geometry)
    .map((a) => ({
      coords: a.navigation_route.polyline || a.navigation_route.geometry,
      color: "#0284c7",
      label: `Task #${a.id} (${a.navigation_route.total_distance_km || a.navigation_route.distance_km} km)`,
    }));

  const assignedComplaints = assignments.filter((a) => a.complaint).map((a) => a.complaint);

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">
              {isFieldWorkerOnly ? "Field Worker & Driver Dispatch" : "Field Inspection & Verification Operations"}
            </h1>
            <p className="text-sm text-slate-500">
              {isFieldWorkerOnly
                ? "View your approved field tasks, follow road-network routes, and upload completion evidence."
                : "Inspect complaints on-site, verify/update status with automatic citizen return emails, and track field crew routes."}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={spotMeRandomly}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-semibold"
            >
              <Shuffle className="w-3.5 h-3.5" /> Spot Me Randomly on Map
            </button>
            <button
              type="button"
              onClick={detectGps}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 dark:bg-slate-700 text-white text-xs font-medium"
            >
              <LocateFixed className="w-3.5 h-3.5" /> Use Exact GPS
            </button>
          </div>
        </div>

        {statusMsg && (
          <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-900/30 border border-emerald-200 text-sm text-emerald-800 dark:text-emerald-200">
            {statusMsg}
          </div>
        )}

        <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
          <h2 className="font-bold text-base flex items-center gap-2">
            <Navigation className="w-4 h-4 text-civic-600" /> Field Route, Spotted Workers & Nearby Open Issues Map
          </h2>
          <div className="text-xs text-slate-500 font-mono truncate">{exactLoc.statusText}</div>
          <MapView
            center={exactLoc.lat !== null && exactLoc.lng !== null ? [exactLoc.lat, exactLoc.lng] : [20.5937, 78.9629]}
            zoom={exactLoc.lat !== null ? 14 : 5}
            wards={[]}
            selectedPin={exactLoc.lat !== null && exactLoc.lng !== null ? [exactLoc.lat, exactLoc.lng] : null}
            onSelectLocation={(la, ln) => setManualLocation(la, ln)}
            complaints={[...inspectionQueue.slice(0, 15), ...assignedComplaints, ...nearbyOpenIssues]}
            workers={spottedWorkers}
            routePolylines={navPolylines}
            onSelectComplaint={(c) => setSelectedComplaint(c)}
            heightClass="h-80"
          />
        </div>

        {/* Nearby Open Issues Across ALL Sectors (Take Responsibility) */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-cyan-200 dark:border-cyan-900/60 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-bold text-base flex items-center gap-2">
              <HandHeart className="w-4 h-4 text-cyan-600" /> Nearby Open Issues Across Any Sector ({nearbyOpenIssues.length})
            </h2>
            <span className="text-xs text-slate-500">
              Any nearby worker or officer spotted on the map can take responsibility to resolve nearby issues.
            </span>
          </div>
          {nearbyOpenIssues.length === 0 ? (
            <p className="text-xs text-slate-500">No unclaimed open civic issues within 15 km right now.</p>
          ) : (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {nearbyOpenIssues.map((c: any) => (
                <div key={c.id} className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 space-y-2 text-xs">
                  <div className="flex justify-between items-center">
                    <span className="font-mono font-semibold">{c.tracking_code}</span>
                    <SeverityBadge level={c.severity_level} score={c.priority_score} />
                  </div>
                  <div className="font-semibold line-clamp-1">{c.title}</div>
                  <div className="text-slate-500">
                    Sector: <strong className="capitalize">{c.sector_name || c.category}</strong> • {c.distance_km} km away (ETA {c.eta_min} min)
                  </div>
                  <div className="flex gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => claimNearbyIssue(c.id)}
                      className="flex-1 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-700 text-white font-semibold"
                    >
                      Take Responsibility
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedComplaint(c)}
                      className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700"
                    >
                      Details
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Field Worker / Driver Assignments */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-4">
          <h2 className="font-bold text-base flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" /> Approved Field Assignments ({assignments.length})
          </h2>
          {assignments.length === 0 ? (
            <p className="text-sm text-slate-500">No active assignments assigned for this location yet.</p>
          ) : (
            <div className="grid md:grid-cols-2 gap-4">
              {assignments.map((a) => (
                <div key={a.id} className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 space-y-3 text-xs">
                  <div className="flex justify-between items-center">
                    <span className="font-mono font-semibold">Assignment #{a.id}</span>
                    <SeverityBadge level={a.complaint?.severity_level || "Medium"} score={a.priority_score} />
                  </div>
                  <div className="font-semibold text-sm">
                    {a.complaint ? `${a.complaint.tracking_code}: ${a.complaint.title}` : `Q-Waste Bin ${a.waste_bin?.bin_code}: ${a.waste_bin?.location_name}`}
                  </div>
                  <div className="text-slate-500 space-y-0.5">
                    <div>Status: <strong className="uppercase">{a.status}</strong></div>
                    {a.vehicle && (
                      <div>
                        Vehicle: <strong>{a.vehicle.registration_no}</strong> ({a.vehicle.vehicle_type}, {a.vehicle.remaining_capacity_kg} kg remaining)
                      </div>
                    )}
                    {a.equipment_list?.length > 0 && <div>Equipment: {a.equipment_list.join(", ")}</div>}
                    {a.navigation_route && (
                      <div>
                        Road Distance: {a.navigation_route.total_distance_km || a.navigation_route.distance_km} km • ETA:{" "}
                        {a.navigation_route.estimated_duration_min || a.navigation_route.duration_min} min
                      </div>
                    )}
                  </div>

                  <div className="space-y-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                    <input
                      type="text"
                      placeholder="Field work / resolution note..."
                      value={completionNotes[a.id] || ""}
                      onChange={(e) => setCompletionNotes({ ...completionNotes, [a.id]: e.target.value })}
                      className="w-full px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                    />
                    <label className="inline-flex items-center gap-1.5 cursor-pointer text-civic-600 font-medium">
                      <Upload className="w-3.5 h-3.5" />
                      <span>{completionFiles[a.id] ? completionFiles[a.id]?.name : "Attach completion photo"}</span>
                      <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => setCompletionFiles({ ...completionFiles, [a.id]: e.target.files?.[0] || null })}
                      />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button onClick={() => updateAssignment(a.id, "in_progress")} className="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-semibold">
                        Start Work
                      </button>
                      <button onClick={() => updateAssignment(a.id, "completed")} className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-semibold">
                        Submit Completion
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Inspection Officer Verification Queue */}
        {!isFieldWorkerOnly && (
          <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
            <h2 className="font-bold text-base flex items-center gap-2">
              <ClipboardCheck className="w-4 h-4 text-civic-600" /> Field Inspection Verification Queue ({inspectionQueue.length})
            </h2>
            {inspectionQueue.length === 0 ? (
              <p className="text-xs text-slate-500">No pending real-location complaints in this area.</p>
            ) : (
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {inspectionQueue.slice(0, 12).map((c) => (
                  <div
                    key={c.id}
                    onClick={() => setSelectedComplaint(c)}
                    className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 hover:border-civic-500 cursor-pointer space-y-1.5 text-xs"
                  >
                    <div className="flex justify-between">
                      <span className="font-mono">{c.tracking_code}</span>
                      <SeverityBadge level={c.severity_level} score={c.priority_score} />
                    </div>
                    <div className="font-semibold line-clamp-1">{c.title}</div>
                    <div className="text-slate-500">{c.ward_name || c.city} • {c.status}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {selectedComplaint && (
          <ComplaintDetailModal
            complaint={selectedComplaint}
            allowOfficerActions={!isFieldWorkerOnly}
            onClose={() => setSelectedComplaint(null)}
            onUpdated={() => {
              loadFieldData();
              setSelectedComplaint(null);
            }}
          />
        )}
      </div>
    </Layout>
  );
};
