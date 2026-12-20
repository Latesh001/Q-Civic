import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { UserPlus } from "lucide-react";
import { apiRequest } from "../services/api";

const ROLE_PRESETS = [
  { id: "citizen", label: "Common User (Citizen)", role: "citizen", department_code: "" },
  { id: "dept_roads", label: "Roads & Civil Engineering Department", role: "department_admin", department_code: "roads" },
  { id: "dept_sanitation", label: "Sanitation & Waste (Q-Waste) Department", role: "department_admin", department_code: "sanitation" },
  { id: "dept_drainage", label: "Drainage & Sewage Department", role: "department_admin", department_code: "drainage" },
  { id: "dept_water", label: "Water Supply Department", role: "department_admin", department_code: "water" },
  { id: "dept_animal", label: "Animal Welfare & Veterinary Department", role: "department_admin", department_code: "animal_welfare" },
  { id: "dept_tree", label: "Municipal Horticulture & Tree Department", role: "department_admin", department_code: "horticulture" },
  { id: "inspector", label: "Field Inspection Officer", role: "inspection_officer", department_code: "roads" },
  { id: "worker", label: "Field Worker / Vehicle Driver", role: "field_worker", department_code: "sanitation" },
  { id: "super_admin", label: "Municipal Super Administrator", role: "super_admin", department_code: "" },
];

export const RegisterPage: React.FC = () => {
  const navigate = useNavigate();
  const [presetId, setPresetId] = useState("citizen");
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    mobile_number: "",
    role: "citizen",
    department_code: "",
    preferred_language: "en",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handlePresetChange = (id: string) => {
    setPresetId(id);
    const found = ROLE_PRESETS.find((p) => p.id === id);
    if (found) {
      setForm({ ...form, role: found.role, department_code: found.department_code });
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const payload: any = {
        full_name: form.full_name,
        email: form.email,
        mobile_number: form.mobile_number,
        role: form.role,
        preferred_language: form.preferred_language,
      };
      if (form.role !== "citizen" && form.role !== "super_admin") {
        payload.department_code = form.department_code || "roads";
      }
      try {
        const savedLoc = localStorage.getItem("qcivic_exact_location");
        if (savedLoc) {
          const parsed = JSON.parse(savedLoc);
          if (typeof parsed.lat === "number" && typeof parsed.lng === "number") {
            payload.latitude = parsed.lat;
            payload.longitude = parsed.lng;
          }
        }
      } catch {}
      const res = await apiRequest<{ email_delivery?: string; dev_otp_preview?: string }>("/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      // Redirect directly to Login OTP step so the user only verifies OTP ONCE
      const params = new URLSearchParams({
        email: form.email,
        otp_sent: "1",
        delivery: res.email_delivery || "smtp_sent",
      });
      if (res.dev_otp_preview) {
        params.set("preview", res.dev_otp_preview);
      }
      navigate(`/login?${params.toString()}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50 to-indigo-100 dark:from-slate-950 dark:via-slate-900 dark:to-indigo-950 p-4">
      <div className="max-w-lg w-full bg-white dark:bg-slate-900 rounded-2xl p-8 border border-slate-200 dark:border-slate-800 shadow-xl space-y-5">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-civic-600 text-white flex items-center justify-center">
            <UserPlus className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold">Q-Civic Role-Based Registration</h1>
            <p className="text-xs text-slate-500 mt-0.5">
              Select your role. An OTP will be sent to your email, and you will be redirected to Login to enter it once.
            </p>
          </div>
        </div>

        <form onSubmit={handleRegister} className="space-y-3">
          <div>
            <label className="block text-xs font-semibold mb-1">Account Role / Sector</label>
            <select
              value={presetId}
              onChange={(e) => handlePresetChange(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm font-medium"
            >
              {ROLE_PRESETS.map((p) => (
                <option key={p.id} value={p.id}>{p.label}</option>
              ))}
            </select>
          </div>

          {(form.role === "inspection_officer" || form.role === "field_worker") && (
            <div>
              <label className="block text-xs font-semibold mb-1">Assigned Department</label>
              <select
                value={form.department_code}
                onChange={(e) => setForm({ ...form, department_code: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
              >
                <option value="sanitation">Sanitation & Waste Management</option>
                <option value="roads">Roads & Civil Engineering</option>
                <option value="drainage">Drainage & Sewage</option>
                <option value="water">Water Supply</option>
                <option value="animal_welfare">Animal Welfare & Veterinary</option>
                <option value="horticulture">Municipal Horticulture & Trees</option>
              </select>
            </div>
          )}

          <input
            required
            placeholder="Full Name"
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
          />
          <input
            required
            type="email"
            placeholder="Registered Email Address (receives OTP & status updates)"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
          />
          <input
            required
            placeholder="Mobile Number"
            value={form.mobile_number}
            onChange={(e) => setForm({ ...form, mobile_number: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
          />
          <select
            value={form.preferred_language}
            onChange={(e) => setForm({ ...form, preferred_language: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
          >
            <option value="en">English</option>
            <option value="te">తెలుగు (Telugu)</option>
            <option value="hi">हिन्दी (Hindi)</option>
          </select>

          {error && <p className="text-xs text-red-600">{error}</p>}

          <button
            type="submit"
            disabled={busy}
            className="w-full py-2.5 rounded-lg bg-civic-600 hover:bg-civic-700 text-white font-semibold text-sm transition"
          >
            {busy ? "Sending OTP to Email..." : "Register & Proceed to OTP Login"}
          </button>
        </form>

        <div className="text-xs text-center pt-1">
          Already registered?{" "}
          <Link to="/login" className="text-civic-600 font-semibold hover:underline">
            Sign In with Email OTP
          </Link>
        </div>
      </div>
    </div>
  );
};
