import React, { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Atom, KeyRound, Mail, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";

export const LoginPage: React.FC = () => {
  const { loginWithOtp, loading } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const prefillEmail = searchParams.get("email") || "";
  const otpAlreadySent = searchParams.get("otp_sent") === "1";
  const deliveryParam = searchParams.get("delivery") || "";
  const previewParam = searchParams.get("preview") || "";

  const [identifier, setIdentifier] = useState(prefillEmail);
  const [otpSent, setOtpSent] = useState(otpAlreadySent);
  const [otpCode, setOtpCode] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(previewParam || null);
  const [otpMsg, setOtpMsg] = useState<string | null>(
    otpAlreadySent && prefillEmail
      ? `OTP sent to ${prefillEmail} (${deliveryParam || "smtp_sent"}). Enter it once below to enter your dashboard.`
      : null
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (prefillEmail) setIdentifier(prefillEmail);
    if (otpAlreadySent) setOtpSent(true);
  }, [prefillEmail, otpAlreadySent]);

  const routeForRole = (role: string) => {
    if (role === "super_admin") return "/admin";
    if (role === "department_admin") return "/department";
    if (role === "inspection_officer" || role === "field_worker") return "/field";
    return "/citizen";
  };

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setOtpMsg(null);
    try {
      const res = await apiRequest<{ message: string; email_delivery?: string; dev_otp_preview?: string }>("/auth/login-otp/request", {
        method: "POST",
        body: JSON.stringify({ target: identifier }),
      });
      setOtpSent(true);
      setDevOtp(res.dev_otp_preview || null);
      setOtpMsg(`${res.message} (${res.email_delivery || "sent"})`);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const u = await loginWithOtp(identifier, otpCode);
      navigate(routeForRole(u.role));
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50 to-indigo-100 dark:from-slate-950 dark:via-slate-900 dark:to-indigo-950 p-4">
      <div className="max-w-4xl w-full grid md:grid-cols-2 gap-6 bg-white dark:bg-slate-900 rounded-2xl shadow-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="p-8 bg-gradient-to-br from-civic-700 to-indigo-800 text-white flex flex-col justify-between space-y-6">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/15 text-xs font-semibold">
              <Atom className="w-4 h-4" /> Q-Civic Platform
            </div>
            <h1 className="text-2xl font-bold mt-4">Quantum-Enabled Smart Civic Issue Resolution</h1>
            <p className="text-sm text-blue-100 mt-2">
              Real-time municipal governance powered by Qiskit QAOA, Quantum Knapsack, Weighted Graph Partitioning, Trotterized Quantum Annealing, Fidelity Kernel QSVC, and OpenStreetMap GIS.
            </p>
          </div>

          <div className="space-y-2 text-xs text-blue-100 bg-white/10 p-4 rounded-xl">
            <div className="font-semibold flex items-center gap-1.5 text-white">
              <ShieldCheck className="w-4 h-4" /> Strict OTP-Verified Role Access
            </div>
            <p>
              Register your role (Common User, Roads, Sanitation/Q-Waste, Drainage, Water, Animal Welfare, Horticulture, Inspection Officer, Field Worker, or Super Admin) and sign in exclusively via Email OTP.
            </p>
          </div>
        </div>

        <div className="p-8 flex flex-col justify-center space-y-4">
          <div>
            <h2 className="text-xl font-bold">OTP Sign In — Q-Civic</h2>
            <p className="text-xs text-slate-500 mt-1">
              Enter your registered email and 6-digit OTP to open your role dashboard.
            </p>
          </div>

          {!otpSent ? (
            <form onSubmit={handleRequestOtp} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold mb-1">Registered Email or Mobile</label>
                <input
                  type="text"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="Enter your registered email"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
                />
              </div>
              {error && <p className="text-xs text-red-600 bg-red-50 dark:bg-red-900/20 p-2 rounded-lg">{error}</p>}
              <button
                type="submit"
                className="w-full py-2.5 rounded-lg bg-civic-600 hover:bg-civic-700 text-white font-semibold text-sm inline-flex items-center justify-center gap-2 transition"
              >
                <Mail className="w-4 h-4" /> Send OTP to Email
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyOtp} className="space-y-3">
              {otpMsg && (
                <div className="p-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-900/30 border border-emerald-200 text-xs text-emerald-800 dark:text-emerald-200">
                  {otpMsg}
                </div>
              )}
              {devOtp && (
                <div className="p-2 rounded-lg bg-blue-50 dark:bg-blue-900/30 text-xs font-mono text-blue-800 dark:text-blue-200">
                  Fallback OTP Preview (SMTP inactive): {devOtp}
                </div>
              )}
              <div>
                <label className="block text-xs font-semibold mb-1">Registered Email</label>
                <input
                  type="text"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold mb-1">6-Digit Email OTP</label>
                <input
                  required
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  placeholder="Enter 6-digit OTP from email"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm"
                />
              </div>
              {error && <p className="text-xs text-red-600 bg-red-50 dark:bg-red-900/20 p-2 rounded-lg">{error}</p>}
              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-sm inline-flex items-center justify-center gap-2 transition"
              >
                <KeyRound className="w-4 h-4" />
                {loading ? "Verifying OTP..." : "Verify OTP & Enter Dashboard"}
              </button>
              <div className="flex justify-between text-xs">
                <button type="button" onClick={handleRequestOtp} className="text-civic-600 hover:underline">
                  Resend OTP
                </button>
                <button type="button" onClick={() => setOtpSent(false)} className="text-slate-500 hover:underline">
                  Change Email
                </button>
              </div>
            </form>
          )}

          <div className="text-xs text-center pt-2">
            New user or department official?{" "}
            <Link to="/register" className="text-civic-600 font-semibold hover:underline">
              Register with Role & Email OTP
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
