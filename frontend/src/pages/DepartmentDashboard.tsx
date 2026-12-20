import React, { useEffect, useState } from "react";
import { Atom, LocateFixed, Plus, Radio, Shuffle, Truck, Users, Wrench } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Layout } from "../components/Layout";
import { MapView } from "../components/MapView";
import { SeverityBadge } from "../components/SeverityBadge";
import { ComplaintDetailModal } from "../components/ComplaintDetailModal";
import { useAuth } from "../context/AuthContext";
import { useExactLocation } from "../hooks/useExactLocation";
import { apiRequest } from "../services/api";
import { Complaint, Department, WasteBin } from "../types";

export const DepartmentDashboard: React.FC = () => {
  const { user } = useAuth();
  const { location: exactLoc, detectGps, setManualLocation } = useExactLocation(true);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [selectedDeptCode, setSelectedDeptCode] = useState<string>("sanitation");
  const [dashboard, setDashboard] = useState<any>(null);
  const [wasteBins, setWasteBins] = useState<WasteBin[]>([]);
  const [selectedComplaint, setSelectedComplaint] = useState<Complaint | null>(null);
  const [assignComplaintId, setAssignComplaintId] = useState<number | null>(null);
  const [assignWorkerId, setAssignWorkerId] = useState<number | "">("");
  const [assignVehicleId, setAssignVehicleId] = useState<number | "">("");
  const [allowCrossSector, setAllowCrossSector] = useState<boolean>(true);
  const [quantumMsg, setQuantumMsg] = useState<string | null>(null);
  const [routes, setRoutes] = useState<Array<{ coords: number[][]; color?: string; label?: string }>>([]);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [busy, setBusy] = useState(false);

  // Real-resource creation forms (at exact GPS/map location)
  const [showAddResources, setShowAddResources] = useState(false);
  const [vehReg, setVehReg] = useState("");
  const [vehType, setVehType] = useState("pothole_patcher");
  const [workerName, setWorkerName] = useState("");
  const [workerCode, setWorkerCode] = useState("");
  const [binCode, setBinCode] = useState("");
  const [binLocation, setBinLocation] = useState("");
  const [binFill, setBinFill] = useState(88);

  useEffect(() => {
    apiRequest<Department[]>("/departments").then((depts) => {
      setDepartments(depts);
      if (user?.department_id) {
        const match = depts.find((d) => d.id === user.department_id);
        if (match) setSelectedDeptCode(match.code);
      }
    });
  }, [user]);

  const loadDepartment = async (code: string, stFilter: string = statusFilter) => {
    try {
      const params = new URLSearchParams();
      params.set("include_synthetic", "false");
      if (stFilter) params.set("status_filter", stFilter);
      if (exactLoc.lat !== null && exactLoc.lng !== null) {
        params.set("lat", String(exactLoc.lat));
        params.set("lng", String(exactLoc.lng));
        params.set("radius_km", "15");
      }
      const qs = `?${params.toString()}`;
      const data = await apiRequest(`/departments/dashboard/${code}${qs}`);
      setDashboard(data);
      if (code === "sanitation") {
        const bins = await apiRequest<WasteBin[]>(`/waste-iot/bins?include_synthetic=false`);
        setWasteBins(bins);
      } else {
        setWasteBins([]);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (selectedDeptCode) loadDepartment(selectedDeptCode, statusFilter);
  }, [selectedDeptCode, statusFilter, exactLoc.lat, exactLoc.lng]);

  const quickUpdateStatus = async (complaintId: number, status: string) => {
    try {
      const fd = new FormData();
      fd.append("status", status);
      fd.append("notes", `Department marked issue as ${status}.`);
      await apiRequest(`/departments/complaints/${complaintId}/status`, { method: "POST", body: fd });
      setQuantumMsg(`Complaint #${complaintId} updated to "${status}" and return email sent to citizen.`);
      loadDepartment(selectedDeptCode, statusFilter);
    } catch (e: any) {
      setQuantumMsg(e.message);
    }
  };

  const runQuantumOpt = async (
    problemType:
      | "qaoa_routing"
      | "quantum_knapsack"
      | "graph_partition"
      | "quantum_annealing"
      | "quantum_multi_dept_allocation"
      | "quantum_emergency_routing"
  ) => {
    setBusy(true);
    setQuantumMsg(null);
    try {
      const res = await apiRequest<any>("/quantum/optimize", {
        method: "POST",
        body: JSON.stringify({ problem_type: problemType, department_code: selectedDeptCode, shots: 256 }),
      });
      setQuantumMsg(
        `Quantum Job #${res.id} (${res.solver_used}) completed in ${res.execution_time_ms} ms • Qubits: ${res.qubit_count} • Depth: ${res.circuit_depth} • Objective: ${res.objective_value}`
      );
      if (res.solution_decoded?.vehicle_routes) {
        const polylines = res.solution_decoded.vehicle_routes.map((vr: any) => ({
          coords: [[vr.start_lat, vr.start_lng], ...vr.ordered_stops.map((s: any) => [s.lat, s.lng])],
          color: "#2563eb",
          label: `${vr.registration_no} (${vr.total_distance_km} km)`,
        }));
        setRoutes(polylines);
      }
    } catch (e: any) {
      setQuantumMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const runQWasteDispatch = async () => {
    setBusy(true);
    setQuantumMsg(null);
    try {
      const res = await apiRequest<any>("/waste-iot/dispatch-quantum?max_bins=4", { method: "POST" });
      setQuantumMsg(
        `Q-Waste Quantum Dispatch Job #${res.quantum_job_id}: Selected ${res.knapsack_summary.selected_count} priority bins, generated ${res.routes.length} road-network routes.`
      );
      setRoutes(
        res.routes.map((r: any) => ({
          coords: r.polyline,
          color: "#059669",
          label: `${r.vehicle} (${r.total_distance_km} km, ${r.estimated_duration_min} min)`,
        }))
      );
      loadDepartment(selectedDeptCode);
    } catch (e: any) {
      setQuantumMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const registerVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("registration_no", vehReg);
    fd.append("vehicle_type", vehType);
    fd.append("current_lat", String(exactLoc.lat ?? 17.385));
    fd.append("current_lng", String(exactLoc.lng ?? 78.4867));
    fd.append("department_code", selectedDeptCode);
    try {
      await apiRequest("/departments/resources/vehicle", { method: "POST", body: fd });
      setQuantumMsg(`Vehicle ${vehReg} registered at your exact location.`);
      setVehReg("");
      loadDepartment(selectedDeptCode);
    } catch (err: any) {
      setQuantumMsg(err.message);
    }
  };

  const registerWorker = async (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("name", workerName);
    fd.append("employee_code", workerCode);
    fd.append("current_lat", String(exactLoc.lat ?? 17.385));
    fd.append("current_lng", String(exactLoc.lng ?? 78.4867));
    fd.append("department_code", selectedDeptCode);
    try {
      await apiRequest("/departments/resources/worker", { method: "POST", body: fd });
      setQuantumMsg(`Worker ${workerName} registered for ${selectedDeptCode}.`);
      setWorkerName("");
      setWorkerCode("");
      loadDepartment(selectedDeptCode);
    } catch (err: any) {
      setQuantumMsg(err.message);
    }
  };

  const registerBin = async (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("bin_code", binCode);
    fd.append("location_name", binLocation || exactLoc.address || "Exact Location Bin");
    fd.append("latitude", String(exactLoc.lat ?? 17.385));
    fd.append("longitude", String(exactLoc.lng ?? 78.4867));
    fd.append("fill_level_pct", String(binFill));
    try {
      await apiRequest("/waste-iot/bins", { method: "POST", body: fd });
      setQuantumMsg(`Smart Waste Bin ${binCode} registered at your exact location.`);
      setBinCode("");
      setBinLocation("");
      loadDepartment("sanitation");
    } catch (err: any) {
      setQuantumMsg(err.message);
    }
  };

  const spotResourcesOnMap = async () => {
    setBusy(true);
    setQuantumMsg(null);
    try {
      const res = await apiRequest<any>("/departments/resources/spot-map", {
        method: "POST",
        body: JSON.stringify({
          lat: exactLoc.lat ?? 17.385,
          lng: exactLoc.lng ?? 78.4867,
          radius_km: 3.5,
          department_code: selectedDeptCode,
          include_all_sectors: allowCrossSector,
        }),
      });
      setQuantumMsg(
        `Randomly spotted ${res.workers_spotted} workers and ${res.vehicles_spotted} vehicles around (${res.center.lat.toFixed(4)}, ${res.center.lng.toFixed(4)}) on the map.`
      );
      loadDepartment(selectedDeptCode, statusFilter);
    } catch (err: any) {
      setQuantumMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleAssign = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignComplaintId || !assignWorkerId) return;
    try {
      await apiRequest("/departments/assign", {
        method: "POST",
        body: JSON.stringify({
          complaint_id: assignComplaintId,
          worker_id: Number(assignWorkerId),
          vehicle_id: assignVehicleId ? Number(assignVehicleId) : null,
          equipment_list: ["Standard Safety & Repair Kit"],
          notes: "Assigned from Department Hub",
          allow_cross_sector: allowCrossSector,
        }),
      });
      setAssignComplaintId(null);
      setQuantumMsg("Worker & vehicle dispatched from spotted map coordinates.");
      loadDepartment(selectedDeptCode);
    } catch (err: any) {
      setQuantumMsg(err.message);
    }
  };

  const sevChartData = dashboard
    ? Object.entries(dashboard.analytics.severity_distribution).map(([name, count]) => ({ name, count }))
    : [];

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">{dashboard?.department?.name || "Department Hub"}</h1>
            <p className="text-sm text-slate-500">{dashboard?.department?.description}</p>
          </div>

          <div className="flex flex-wrap gap-2 items-center">
            <button
              type="button"
              onClick={() => setShowAddResources(!showAddResources)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
            >
              <Plus className="w-3.5 h-3.5" /> Register Real Vehicles / Crew {selectedDeptCode === "sanitation" ? "/ Bins" : ""}
            </button>
            {user?.role === "super_admin" && (
              <select
                value={selectedDeptCode}
                onChange={(e) => setSelectedDeptCode(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-sm font-medium"
              >
                {departments.map((d) => (
                  <option key={d.id} value={d.code}>{d.name}</option>
                ))}
              </select>
            )}
          </div>
        </div>

        {/* Real Resource Registration Panel */}
        {showAddResources && (
          <div className="grid md:grid-cols-3 gap-4 bg-white dark:bg-slate-900 rounded-2xl p-5 border border-emerald-200 dark:border-emerald-800">
            <form onSubmit={registerVehicle} className="space-y-2 text-xs">
              <div className="font-bold">Add Department Vehicle (at Map Pin)</div>
              <input required value={vehReg} onChange={(e) => setVehReg(e.target.value)} placeholder="Registration No" className="w-full px-2.5 py-1.5 rounded border dark:border-slate-700 bg-white dark:bg-slate-800" />
              <select value={vehType} onChange={(e) => setVehType(e.target.value)} className="w-full px-2.5 py-1.5 rounded border dark:border-slate-700 bg-white dark:bg-slate-800">
                <option value="pothole_patcher">Pothole Patcher</option>
                <option value="compactor_truck">Compactor Truck</option>
                <option value="jetting_suction">Jetting & Suction</option>
                <option value="water_tanker">Water Tanker</option>
                <option value="animal_ambulance">Animal Ambulance</option>
                <option value="tree_crane">Tree Crane</option>
              </select>
              <button type="submit" className="px-3 py-1.5 rounded bg-emerald-600 text-white font-semibold">Save Vehicle</button>
            </form>

            <form onSubmit={registerWorker} className="space-y-2 text-xs">
              <div className="font-bold">Add Field Worker / Driver</div>
              <input required value={workerName} onChange={(e) => setWorkerName(e.target.value)} placeholder="Worker Full Name" className="w-full px-2.5 py-1.5 rounded border dark:border-slate-700 bg-white dark:bg-slate-800" />
              <input required value={workerCode} onChange={(e) => setWorkerCode(e.target.value)} placeholder="Employee Code (e.g. WRK-01)" className="w-full px-2.5 py-1.5 rounded border dark:border-slate-700 bg-white dark:bg-slate-800" />
              <button type="submit" className="px-3 py-1.5 rounded bg-civic-600 text-white font-semibold">Save Worker</button>
            </form>

            {selectedDeptCode === "sanitation" && (
              <form onSubmit={registerBin} className="space-y-2 text-xs">
                <div className="font-bold">Add Q-Waste Smart Bin (at Map Pin)</div>
                <input required value={binCode} onChange={(e) => setBinCode(e.target.value)} placeholder="Bin Code (e.g. BIN-101)" className="w-full px-2.5 py-1.5 rounded border dark:border-slate-700 bg-white dark:bg-slate-800" />
                <input value={binLocation} onChange={(e) => setBinLocation(e.target.value)} placeholder="Landmark / Street" className="w-full px-2.5 py-1.5 rounded border dark:border-slate-700 bg-white dark:bg-slate-800" />
                <input type="number" min={0} max={100} value={binFill} onChange={(e) => setBinFill(Number(e.target.value))} placeholder="Initial Fill %" className="w-full px-2.5 py-1.5 rounded border dark:border-slate-700 bg-white dark:bg-slate-800" />
                <button type="submit" className="px-3 py-1.5 rounded bg-indigo-600 text-white font-semibold">Save Smart Bin</button>
              </form>
            )}
          </div>
        )}

        {/* Role/Sector-Specific Operational Focus */}
        <div className="p-4 rounded-2xl bg-civic-50/70 dark:bg-civic-900/20 border border-civic-200 dark:border-civic-800 text-xs flex flex-wrap items-center justify-between gap-2">
          <div>
            <strong>Sector Workflow ({selectedDeptCode.replace("_", " ").toUpperCase()}):</strong>{" "}
            {selectedDeptCode === "roads" && "Pothole & Asphalt Engineering — analyzes road category, lane position, damage extent, and generates bitumen/compactor mitigation plans + QAOA repair routing."}
            {selectedDeptCode === "sanitation" && "Q-Waste Smart Sanitation — monitors ESP32 ultrasonic & load-cell bins, routes compatible compactor trucks via Quantum Knapsack + QAOA to MRF/recycling centers."}
            {selectedDeptCode === "drainage" && "Drainage & Sewage Control — prioritizes flood risk & drinking water proximity, schedules jetting/suction crews and safety gas checks."}
            {selectedDeptCode === "water" && "Water Supply & Quality — escalates suspected drinking water contamination immediately for lab testing; routes tankers & HDPE pipe repairs."}
            {selectedDeptCode === "animal_welfare" && "Animal Welfare & Veterinary Services — dispatches humane rescue ambulances, tracks bite incidents with medical PEP guidance."}
            {selectedDeptCode === "horticulture" && "Municipal Horticulture & Tree Care — escalates electrical line & imminent collapse hazards, dispatches crane/pruning teams."}
          </div>
          <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-white dark:bg-slate-800 border border-civic-200 dark:border-slate-700">
            Live Exact-Location Data
          </span>
        </div>

        {/* KPI Cards */}
        {dashboard && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Department Complaints</div>
              <div className="text-2xl font-bold mt-1">{dashboard.analytics.total_complaints}</div>
            </div>
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500 flex items-center gap-1"><Users className="w-3.5 h-3.5" /> Available Workers</div>
              <div className="text-2xl font-bold mt-1">{dashboard.analytics.available_workers} / {dashboard.workers.length}</div>
            </div>
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500 flex items-center gap-1"><Truck className="w-3.5 h-3.5" /> Available Vehicles</div>
              <div className="text-2xl font-bold mt-1">{dashboard.analytics.available_vehicles} / {dashboard.vehicles.length}</div>
            </div>
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Budget Utilized</div>
              <div className="text-2xl font-bold mt-1">₹{Math.round(dashboard.department.budget_used).toLocaleString()}</div>
            </div>
          </div>
        )}

        {/* Quantum Optimization Controls */}
        <div className="bg-gradient-to-r from-indigo-950 to-slate-900 text-white rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-bold">
              <Atom className="w-5 h-5 text-cyan-400" />
              Department Quantum Resource Optimization (Live Qiskit Aer)
            </div>
            <div className="flex flex-wrap gap-2">
              <button disabled={busy} onClick={() => runQuantumOpt("qaoa_routing")} className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-xs font-semibold">
                QAOA Route & Vehicle Dispatch
              </button>
              <button disabled={busy} onClick={() => runQuantumOpt("quantum_knapsack")} className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold">
                Quantum Knapsack (Budget/Cap)
              </button>
              <button disabled={busy} onClick={() => runQuantumOpt("graph_partition")} className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-semibold">
                Graph Partition Zones
              </button>
              <button disabled={busy} onClick={() => runQuantumOpt("quantum_annealing")} className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-semibold">
                Trotterized Quantum Annealing Crew
              </button>
              <button disabled={busy} onClick={() => runQuantumOpt("quantum_multi_dept_allocation")} className="px-3 py-1.5 rounded-lg bg-fuchsia-600 hover:bg-fuchsia-500 text-xs font-semibold">
                Multi-Dept Joint Budget QAOA
              </button>
              <button disabled={busy} onClick={() => runQuantumOpt("quantum_emergency_routing")} className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-xs font-semibold">
                Critical Hazard Emergency QAOA
              </button>
              {selectedDeptCode === "sanitation" && (
                <button disabled={busy} onClick={runQWasteDispatch} className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold">
                  Q-Waste IoT Quantum Dispatch
                </button>
              )}
            </div>
          </div>
          {quantumMsg && <div className="text-xs bg-white/10 px-3 py-2 rounded-lg font-mono">{quantumMsg}</div>}
        </div>

        {/* Map & Severity Analytics */}
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-bold text-base">Interactive Operations Map, Spotted Crew & Road Routes</h2>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={spotResourcesOnMap}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-semibold"
                >
                  <Shuffle className="w-3.5 h-3.5" /> Spot Workers & Vehicles on Map
                </button>
                <button
                  type="button"
                  onClick={detectGps}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-slate-700 text-white text-xs font-medium"
                >
                  <LocateFixed className="w-3.5 h-3.5" /> Use Exact GPS
                </button>
              </div>
            </div>
            <div className="text-xs text-slate-500 font-mono truncate">{exactLoc.statusText}</div>
            <MapView
              center={exactLoc.lat !== null && exactLoc.lng !== null ? [exactLoc.lat, exactLoc.lng] : [20.5937, 78.9629]}
              zoom={exactLoc.lat !== null ? 14 : 5}
              wards={[]}
              selectedPin={exactLoc.lat !== null && exactLoc.lng !== null ? [exactLoc.lat, exactLoc.lng] : null}
              onSelectLocation={(la, ln) => setManualLocation(la, ln)}
              complaints={dashboard?.complaints || []}
              wasteBins={wasteBins}
              vehicles={(dashboard?.vehicles || []).filter((v: any) => !v.is_synthetic)}
              workers={
                allowCrossSector
                  ? (dashboard?.nearby_cross_sector_workers || [])
                  : (dashboard?.workers || [])
              }
              routePolylines={routes}
              onSelectComplaint={(c) => setSelectedComplaint(c)}
              heightClass="h-80"
            />
          </div>
          <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 flex flex-col">
            <h2 className="font-bold text-base mb-3">Severity Distribution</h2>
            <div className="flex-1 min-h-[260px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={sevChartData}>
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Q-Waste IoT Smart Bins Panel (when Sanitation selected) */}
        {selectedDeptCode === "sanitation" && wasteBins.length > 0 && (
          <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-base flex items-center gap-2">
                <Radio className="w-4 h-4 text-emerald-600" />
                Q-Waste Smart Bins (ESP32 Ultrasonic + Load Cell Telemetry)
              </h2>
              <span className="text-xs text-slate-500">{wasteBins.length} registered bins</span>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {wasteBins.map((b) => (
                <div key={b.id} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 text-xs space-y-1.5">
                  <div className="flex justify-between font-semibold">
                    <span>{b.bin_code}</span>
                    <span className={b.fill_level_pct >= 85 ? "text-red-600" : "text-emerald-600"}>
                      {b.fill_level_pct}% ({b.current_weight_kg} kg)
                    </span>
                  </div>
                  <div className="text-slate-500 truncate">{b.location_name}</div>
                  <div className="flex justify-between items-center pt-1">
                    <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 capitalize">{b.waste_category}</span>
                    <span className="text-[11px] font-mono text-slate-400">{b.iot_device_id}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Complaints Table & Quick Assignment */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-bold text-base">Department Complaint Queue</h2>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs"
            >
              <option value="">All Statuses</option>
              {["Submitted", "Under Review", "Verified", "Prioritized", "Assigned", "In Progress", "Resolved", "Closed", "Escalated", "Rejected", "Awaiting Evidence"].map((st) => (
                <option key={st} value={st}>{st === "In Progress" ? "In Progress (Under Work)" : st}</option>
              ))}
            </select>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Tracking</th>
                  <th className="py-2 pr-3">Title & Location</th>
                  <th className="py-2 pr-3">Severity</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">AI/QML</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(dashboard?.complaints || []).length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-slate-500">
                      No real complaints found in this department for your current exact location.
                    </td>
                  </tr>
                ) : (
                  (dashboard?.complaints || []).slice(0, 25).map((c: Complaint) => (
                    <tr key={c.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                      <td className="py-2.5 pr-3 font-mono">{c.tracking_code}</td>
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold">{c.title}</div>
                        <div className="text-slate-500">{c.ward_name || c.city}</div>
                      </td>
                      <td className="py-2.5 pr-3"><SeverityBadge level={c.severity_level} score={c.priority_score} /></td>
                      <td className="py-2.5 pr-3 font-medium">
                        {c.status === "In Progress" ? "Under Work" : c.status}
                      </td>
                      <td className="py-2.5 pr-3">{c.verification?.recommended_status || "Pending"}</td>
                      <td className="py-2.5 flex flex-wrap gap-1.5">
                        <button onClick={() => setSelectedComplaint(c)} className="px-2.5 py-1 rounded bg-civic-600 text-white font-medium">
                          Review
                        </button>
                        {c.status !== "In Progress" && c.status !== "Resolved" && c.status !== "Closed" && (
                          <button onClick={() => quickUpdateStatus(c.id, "In Progress")} className="px-2.5 py-1 rounded bg-amber-500 text-white font-medium">
                            Under Work
                          </button>
                        )}
                        {c.status !== "Resolved" && c.status !== "Closed" && (
                          <button onClick={() => quickUpdateStatus(c.id, "Resolved")} className="px-2.5 py-1 rounded bg-emerald-600 text-white font-medium">
                            Resolve
                          </button>
                        )}
                        <button
                          onClick={() => setAssignComplaintId(c.id)}
                          className="px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 inline-flex items-center gap-1"
                        >
                          <Wrench className="w-3 h-3" /> Assign
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {assignComplaintId && (
            <form onSubmit={handleAssign} className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800 flex flex-wrap gap-3 items-center text-xs">
              <span className="font-semibold">Assign Complaint #{assignComplaintId}:</span>
              <label className="inline-flex items-center gap-1.5 px-2 py-1 rounded bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={allowCrossSector}
                  onChange={(e) => setAllowCrossSector(e.target.checked)}
                />
                <span>Include Nearby Workers Across Any Sector</span>
              </label>
              <select
                required
                value={assignWorkerId}
                onChange={(e) => setAssignWorkerId(Number(e.target.value))}
                className="px-3 py-1.5 rounded-lg border bg-white dark:bg-slate-900"
              >
                <option value="">Select Available Spotted Worker</option>
                {(allowCrossSector
                  ? (dashboard?.nearby_cross_sector_workers || [])
                  : (dashboard?.workers || []).filter((w: any) => w.is_available)
                ).map((w: any) => (
                  <option key={w.id} value={w.id}>
                    {w.name} ({w.role_title}{w.department_code ? ` • ${w.department_code}` : ""}{typeof w.distance_km === "number" ? ` • ${w.distance_km} km` : ""})
                  </option>
                ))}
              </select>
              <select
                value={assignVehicleId}
                onChange={(e) => setAssignVehicleId(e.target.value ? Number(e.target.value) : "")}
                className="px-3 py-1.5 rounded-lg border bg-white dark:bg-slate-900"
              >
                <option value="">Optional Vehicle</option>
                {dashboard?.vehicles.filter((v: any) => v.is_available).map((v: any) => (
                  <option key={v.id} value={v.id}>{v.registration_no} ({v.remaining_capacity_kg} kg free)</option>
                ))}
              </select>
              <button type="submit" className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-semibold">Confirm Dispatch</button>
              <button type="button" onClick={() => setAssignComplaintId(null)} className="px-3 py-1.5 rounded-lg border">Cancel</button>
            </form>
          )}
        </div>

        {selectedComplaint && (
          <ComplaintDetailModal
            complaint={selectedComplaint}
            allowOfficerActions={true}
            onClose={() => setSelectedComplaint(null)}
            onUpdated={() => {
              loadDepartment(selectedDeptCode, statusFilter);
              setSelectedComplaint(null);
            }}
          />
        )}
      </div>
    </Layout>
  );
};
