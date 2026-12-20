import React, { useEffect, useState } from "react";
import { Activity, Database, Download, LocateFixed, Plus, ShieldCheck, Shuffle, Users } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Layout } from "../components/Layout";
import { MapView } from "../components/MapView";
import { useExactLocation } from "../hooks/useExactLocation";
import { apiRequest } from "../services/api";
import { Department, User } from "../types";

export const SuperAdminDashboard: React.FC = () => {
  const { location: exactLoc, detectGps, setManualLocation } = useExactLocation(true);
  const [overview, setOverview] = useState<any>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [dbSummary, setDbSummary] = useState<any>(null);
  const [spotMsg, setSpotMsg] = useState<string | null>(null);
  const [deptFilter, setDeptFilter] = useState("");
  const [sevFilter, setSevFilter] = useState("");
  const [staffForm, setStaffForm] = useState({
    full_name: "",
    email: "",
    mobile_number: "",
    password: "Qcivic@123",
    role: "department_admin",
    department_id: 1,
  });
  const [staffMsg, setStaffMsg] = useState<string | null>(null);
  const [vehForm, setVehForm] = useState({ registration_no: "", vehicle_type: "pothole_patcher", department_id: 2, capacity_kg: 2000 });
  const [vehMsg, setVehMsg] = useState<string | null>(null);

  const loadAll = async () => {
    const params = new URLSearchParams();
    params.set("include_synthetic", "false");
    if (deptFilter) params.set("department_code", deptFilter);
    if (sevFilter) params.set("severity", sevFilter);
    if (exactLoc.lat !== null && exactLoc.lng !== null) {
      params.set("lat", String(exactLoc.lat));
      params.set("lng", String(exactLoc.lng));
      params.set("radius_km", "20");
    }
    const qs = `?${params.toString()}`;

    try {
      const [ov, depts, usr, logs, dbs] = await Promise.all([
        apiRequest(`/admin/overview${qs}`),
        apiRequest<Department[]>("/departments"),
        apiRequest<User[]>("/admin/users"),
        apiRequest<any[]>("/admin/audit-logs?limit=30"),
        apiRequest<any>("/admin/database-summary").catch(() => null),
      ]);
      setOverview(ov);
      setDepartments(depts);
      setUsers(usr);
      setAuditLogs(logs);
      setDbSummary(dbs);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadAll();
  }, [deptFilter, sevFilter, exactLoc.lat, exactLoc.lng]);

  const spotAllWorkersOnMap = async () => {
    setSpotMsg(null);
    try {
      const res = await apiRequest<any>("/departments/resources/spot-map", {
        method: "POST",
        body: JSON.stringify({
          lat: exactLoc.lat ?? 17.385,
          lng: exactLoc.lng ?? 78.4867,
          radius_km: 4.5,
          include_all_sectors: true,
        }),
      });
      setSpotMsg(`Randomly spotted ${res.workers_spotted} workers & ${res.vehicles_spotted} vehicles over the map.`);
      loadAll();
    } catch (err: any) {
      setSpotMsg(err.message);
    }
  };

  const toggleUserApproval = async (u: User) => {
    try {
      await apiRequest(`/admin/users/${u.id}/approve?approved=${!u.is_approved}&active=true`, { method: "POST" });
      loadAll();
    } catch {
      // ignore
    }
  };

  const createVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    setVehMsg(null);
    try {
      await apiRequest("/admin/vehicles", {
        method: "POST",
        body: JSON.stringify({
          ...vehForm,
          current_lat: exactLoc.lat ?? 17.385,
          current_lng: exactLoc.lng ?? 78.4867,
        }),
      });
      setVehMsg(`Vehicle ${vehForm.registration_no} registered at exact coordinates.`);
      setVehForm({ ...vehForm, registration_no: "" });
      loadAll();
    } catch (err: any) {
      setVehMsg(err.message);
    }
  };

  const downloadReport = async () => {
    const report = await apiRequest("/admin/report");
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `qcivic-municipal-report-${Date.now()}.json`;
    a.click();
  };

  const createStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    setStaffMsg(null);
    try {
      await apiRequest("/admin/staff", { method: "POST", body: JSON.stringify(staffForm) });
      setStaffMsg("Staff account created and approved.");
      setStaffForm({ ...staffForm, full_name: "", email: "", mobile_number: "" });
      loadAll();
    } catch (err: any) {
      setStaffMsg(err.message);
    }
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <ShieldCheck className="w-6 h-6 text-civic-600" /> Municipal Super Admin Command Center
            </h1>
            <p className="text-sm text-slate-500">Live municipal analytics, exact-location issue mapping, staff & fleet management, and audit logs.</p>
          </div>
          <div className="flex flex-wrap gap-2 items-center">
            <select
              value={deptFilter}
              onChange={(e) => setDeptFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
            >
              <option value="">All Departments</option>
              {departments.map((d) => (
                <option key={d.id} value={d.code}>{d.name}</option>
              ))}
            </select>
            <select
              value={sevFilter}
              onChange={(e) => setSevFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
            >
              <option value="">All Severities</option>
              {["Low", "Medium", "High", "Critical"].map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <button onClick={downloadReport} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-slate-700 text-white text-xs font-semibold">
              <Download className="w-3.5 h-3.5" /> Export Report
            </button>
          </div>
        </div>

        {/* KPI Grid */}
        {overview && (
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-4">
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Total Complaints</div>
              <div className="text-2xl font-bold mt-1">{overview.kpis.total_complaints}</div>
            </div>
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-red-200 dark:border-red-900/50">
              <div className="text-xs text-red-600">Unresolved Critical</div>
              <div className="text-2xl font-bold text-red-600 mt-1">{overview.kpis.unresolved_critical}</div>
            </div>
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Workers Available</div>
              <div className="text-2xl font-bold mt-1">{overview.kpis.available_workers}/{overview.kpis.total_workers}</div>
            </div>
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Overflowing Bins</div>
              <div className="text-2xl font-bold mt-1">{overview.kpis.overflowing_bins}</div>
            </div>
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Quantum Runs</div>
              <div className="text-2xl font-bold mt-1">{overview.kpis.quantum_runs}</div>
            </div>
          </div>
        )}

        {/* Exact Area Map & Department Performance */}
        {overview && (
          <div className="grid lg:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-bold text-base">Live Area, Spotted Crew & Civic Issues Map</h2>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={spotAllWorkersOnMap}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-semibold"
                  >
                    <Shuffle className="w-3.5 h-3.5" /> Spot Crew on Map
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
              {spotMsg && <div className="text-xs text-emerald-600 font-medium">{spotMsg}</div>}
              <div className="text-xs text-slate-500 font-mono truncate">{exactLoc.statusText}</div>
              <MapView
                center={exactLoc.lat !== null && exactLoc.lng !== null ? [exactLoc.lat, exactLoc.lng] : [20.5937, 78.9629]}
                zoom={exactLoc.lat !== null ? 14 : 5}
                wards={[]}
                complaints={overview.complaints || []}
                workers={overview.workers || []}
                vehicles={overview.vehicles || []}
                selectedPin={exactLoc.lat !== null && exactLoc.lng !== null ? [exactLoc.lat, exactLoc.lng] : null}
                onSelectLocation={(la, ln) => setManualLocation(la, ln)}
                heightClass="h-72"
              />
            </div>

            <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 flex flex-col">
              <h2 className="font-bold text-base mb-3">Department Volume & Resolution</h2>
              <div className="flex-1 min-h-[280px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview.department_performance}>
                    <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="total" name="Total" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="resolved" name="Resolved" fill="#10b981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        )}

        {/* Staff Creation, Vehicle Registration & Audit Log */}
        <div className="grid lg:grid-cols-2 gap-6">
          <form onSubmit={createStaff} className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
            <h2 className="font-bold text-base flex items-center gap-2">
              <Plus className="w-4 h-4 text-civic-600" /> Provision Department Admin / Officer / Field Worker
            </h2>
            <div className="grid sm:grid-cols-2 gap-2 text-xs">
              <input required placeholder="Full Name" value={staffForm.full_name} onChange={(e) => setStaffForm({ ...staffForm, full_name: e.target.value })} className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800" />
              <input required type="email" placeholder="Official Email" value={staffForm.email} onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })} className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800" />
              <input required placeholder="Mobile Number" value={staffForm.mobile_number} onChange={(e) => setStaffForm({ ...staffForm, mobile_number: e.target.value })} className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800" />
              <select value={staffForm.role} onChange={(e) => setStaffForm({ ...staffForm, role: e.target.value })} className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800">
                <option value="department_admin">Department Admin</option>
                <option value="inspection_officer">Field Inspection Officer</option>
                <option value="field_worker">Field Worker / Driver</option>
              </select>
              <select value={staffForm.department_id} onChange={(e) => setStaffForm({ ...staffForm, department_id: Number(e.target.value) })} className="sm:col-span-2 px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800">
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
            </div>
            <button type="submit" className="px-4 py-2 rounded-lg bg-civic-600 text-white text-xs font-semibold">Create & Approve Staff</button>
            {staffMsg && <p className="text-xs text-emerald-600">{staffMsg}</p>}
          </form>

          <form onSubmit={createVehicle} className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
            <h2 className="font-bold text-base flex items-center gap-2">
              <Plus className="w-4 h-4 text-emerald-600" /> Register Municipal Vehicle (Exact Location)
            </h2>
            <div className="grid sm:grid-cols-2 gap-2 text-xs">
              <input required placeholder="Registration No" value={vehForm.registration_no} onChange={(e) => setVehForm({ ...vehForm, registration_no: e.target.value })} className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800" />
              <select value={vehForm.vehicle_type} onChange={(e) => setVehForm({ ...vehForm, vehicle_type: e.target.value })} className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800">
                <option value="compactor_truck">Compactor Truck</option>
                <option value="pothole_patcher">Pothole Patcher</option>
                <option value="jetting_suction">Jetting & Suction</option>
                <option value="water_tanker">Water Tanker</option>
                <option value="animal_ambulance">Animal Ambulance</option>
                <option value="tree_crane">Tree Crane</option>
              </select>
              <select value={vehForm.department_id} onChange={(e) => setVehForm({ ...vehForm, department_id: Number(e.target.value) })} className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800">
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
              <input type="number" min={100} value={vehForm.capacity_kg} onChange={(e) => setVehForm({ ...vehForm, capacity_kg: Number(e.target.value) })} placeholder="Capacity (kg)" className="px-3 py-2 rounded-lg border dark:border-slate-700 bg-white dark:bg-slate-800" />
            </div>
            <button type="submit" className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-semibold">Add Vehicle</button>
            {vehMsg && <p className="text-xs text-emerald-600">{vehMsg}</p>}
          </form>

          <div className="lg:col-span-2 bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
            <h2 className="font-bold text-base flex items-center gap-2">
              <Activity className="w-4 h-4 text-civic-600" /> System Audit Log (Latest Decisions)
            </h2>
            <div className="max-h-56 overflow-y-auto space-y-1.5 text-xs">
              {auditLogs.map((l) => (
                <div key={l.id} className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800 flex justify-between gap-2">
                  <span><strong>{l.action}</strong> ({l.entity_type} #{l.entity_id})</span>
                  <span className="text-slate-500">{l.actor_role}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* User Directory */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-3">
          <h2 className="font-bold text-base flex items-center gap-2"><Users className="w-4 h-4" /> Registered Users ({users.length})</h2>
          <div className="overflow-x-auto max-h-64">
            <table className="w-full text-left text-xs">
              <thead className="border-b dark:border-slate-800 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {users.slice(0, 25).map((u) => (
                  <tr key={u.id}>
                    <td className="py-2 pr-3 font-medium">{u.full_name}</td>
                    <td className="py-2 pr-3 font-mono">{u.email}</td>
                    <td className="py-2 pr-3 uppercase">{u.role}</td>
                    <td className="py-2 pr-3">{u.is_approved ? "Approved" : "Pending"}</td>
                    <td className="py-2">
                      <button
                        type="button"
                        onClick={() => toggleUserApproval(u)}
                        className="px-2 py-0.5 rounded border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        {u.is_approved ? "Suspend" : "Approve"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Database Persistence & Schema Inspector */}
        {dbSummary && (
          <div className="bg-white dark:bg-slate-900 rounded-2xl p-5 border border-slate-200 dark:border-slate-800 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-bold text-base flex items-center gap-2">
                <Database className="w-4 h-4 text-indigo-600" /> Integrated Database Storage & Live Records
              </h2>
              <span className="text-xs font-mono px-2.5 py-1 rounded bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-200">
                Engine: {dbSummary.database_engine}
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5 text-xs">
              {Object.entries(dbSummary.table_counts || {}).map(([table, count]) => (
                <div key={table} className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                  <div className="font-mono text-[11px] text-slate-500 truncate">{table}</div>
                  <div className="text-lg font-bold mt-0.5">{String(count)}</div>
                </div>
              ))}
            </div>
            <div className="grid md:grid-cols-2 gap-4 text-xs">
              <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 space-y-1.5">
                <div className="font-semibold">Recent Stored Workers (Map Spotted)</div>
                {(dbSummary.recent_records?.workers || []).length === 0 ? (
                  <p className="text-slate-500">No workers stored yet.</p>
                ) : (
                  dbSummary.recent_records.workers.slice(0, 5).map((w: any) => (
                    <div key={w.id} className="flex justify-between font-mono text-[11px]">
                      <span>{w.name} ({w.department_code})</span>
                      <span>{w.current_lat?.toFixed(4)}, {w.current_lng?.toFixed(4)}</span>
                    </div>
                  ))
                )}
              </div>
              <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 space-y-1.5">
                <div className="font-semibold">Recent Assignments & Quantum Jobs</div>
                {(dbSummary.recent_records?.assignments || []).slice(0, 3).map((a: any) => (
                  <div key={a.id} className="flex justify-between font-mono text-[11px]">
                    <span>Assignment #{a.id} (Worker #{a.worker_id})</span>
                    <span>{a.status}</span>
                  </div>
                ))}
                {(dbSummary.recent_records?.quantum_jobs || []).slice(0, 3).map((q: any) => (
                  <div key={q.id} className="flex justify-between font-mono text-[11px] text-cyan-700 dark:text-cyan-300">
                    <span>Quantum #{q.id}: {q.job_type}</span>
                    <span>{q.qubit_count}q • {q.execution_time_ms}ms</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
};
