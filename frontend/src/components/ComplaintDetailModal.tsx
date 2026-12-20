import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Mail, ShieldAlert, Upload, Wrench, X } from "lucide-react";
import { Complaint, Department } from "../types";
import { SeverityBadge } from "./SeverityBadge";
import { apiRequest } from "../services/api";

interface ComplaintDetailModalProps {
  complaint: Complaint;
  onClose: () => void;
  onUpdated?: () => void;
  allowCitizenActions?: boolean;
  allowOfficerActions?: boolean;
}

const LIFECYCLE = [
  "Submitted",
  "Under Review",
  "Verified",
  "Prioritized",
  "Assigned",
  "In Progress",
  "Resolved",
  "Closed",
];

export const ComplaintDetailModal: React.FC<ComplaintDetailModalProps> = ({
  complaint,
  onClose,
  onUpdated,
  allowCitizenActions = false,
  allowOfficerActions = false,
}) => {
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [reconsiderNote, setReconsiderNote] = useState("");
  const [extraNote, setExtraNote] = useState("");
  const [extraFile, setExtraFile] = useState<File | null>(null);

  const [officerNotes, setOfficerNotes] = useState("");
  const [overrideScore, setOverrideScore] = useState<string>("");
  const [overrideReason, setOverrideReason] = useState("");
  const [workEvidenceFile, setWorkEvidenceFile] = useState<File | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [routedDeptId, setRoutedDeptId] = useState<string>(complaint.department_id ? String(complaint.department_id) : "");

  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [emailLogs, setEmailLogs] = useState<any[]>([]);

  const loadEmailLogs = () => {
    apiRequest<any[]>(`/notifications/emails?complaint_id=${complaint.id}`)
      .then(setEmailLogs)
      .catch(() => {});
  };

  useEffect(() => {
    loadEmailLogs();
    if (allowOfficerActions) {
      apiRequest<Department[]>("/departments").then(setDepartments).catch(() => {});
    }
  }, [complaint.id, complaint.status]);

  const handleFeedback = async () => {
    setBusy(true);
    try {
      await apiRequest(`/complaints/${complaint.id}/feedback`, {
        method: "POST",
        body: JSON.stringify({ rating, comment }),
      });
      setMsg("Feedback recorded and return email sent.");
      loadEmailLogs();
      onUpdated?.();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleReconsider = async () => {
    if (!reconsiderNote.trim()) return;
    setBusy(true);
    try {
      await apiRequest(`/complaints/${complaint.id}/reconsider`, {
        method: "POST",
        body: JSON.stringify({ note: reconsiderNote }),
      });
      setMsg("Reconsideration request submitted.");
      loadEmailLogs();
      onUpdated?.();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleAdditionalEvidence = async () => {
    if (!extraNote.trim() && !extraFile) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("note", extraNote);
      if (extraFile) fd.append("image", extraFile);
      await apiRequest(`/complaints/${complaint.id}/evidence`, { method: "POST", body: fd });
      setMsg("Additional evidence uploaded and routed back to Under Review.");
      setExtraNote("");
      setExtraFile(null);
      loadEmailLogs();
      onUpdated?.();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleOfficerDecision = async (decision: "approved" | "rejected" | "needs_evidence" | "duplicate") => {
    setBusy(true);
    try {
      await apiRequest(`/departments/complaints/${complaint.id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          notes: officerNotes || `Officer ${decision}`,
          rejection_reason: decision === "rejected" ? officerNotes || "Insufficient proof" : null,
          confirmed_department_id: routedDeptId ? Number(routedDeptId) : null,
          override_severity_score: overrideScore ? Number(overrideScore) : null,
          override_reason: overrideReason || null,
        }),
      });
      setMsg(`Verification updated (${decision}). Return email dispatched to citizen.`);
      loadEmailLogs();
      onUpdated?.();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleWorkflowStatus = async (newStatus: string) => {
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("status", newStatus);
      fd.append("notes", officerNotes || `Department updated status to ${newStatus}`);
      if (routedDeptId) fd.append("confirmed_department_id", routedDeptId);
      if (workEvidenceFile) fd.append("evidence_image", workEvidenceFile);
      await apiRequest(`/departments/complaints/${complaint.id}/status`, {
        method: "POST",
        body: fd,
      });
      setMsg(`Status updated to "${newStatus}". Return email sent to citizen.`);
      setWorkEvidenceFile(null);
      loadEmailLogs();
      onUpdated?.();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleMitigationDecision = async (status: "approved" | "rejected") => {
    setBusy(true);
    try {
      await apiRequest(`/departments/mitigation/${complaint.id}/decision`, {
        method: "POST",
        body: JSON.stringify({ status }),
      });
      setMsg(`Mitigation plan ${status}. Return email sent to citizen.`);
      loadEmailLogs();
      onUpdated?.();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white dark:bg-slate-900 rounded-2xl max-w-3xl w-full max-h-[90vh] overflow-y-auto border border-slate-200 dark:border-slate-800 shadow-2xl p-6 space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-mono px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">
                {complaint.tracking_code}
              </span>
              <SeverityBadge level={complaint.severity_level} score={complaint.priority_score} />
              <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-civic-100 text-civic-800 dark:bg-civic-900/50 dark:text-blue-300">
                {complaint.status === "In Progress" ? "In Progress (Under Work)" : complaint.status}
              </span>
              {complaint.needs_manual_routing && (
                <span className="text-[10px] px-2 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold">
                  NEEDS MANUAL ROUTING
                </span>
              )}
              {complaint.is_synthetic && (
                <span className="text-[10px] px-2 py-0.5 rounded bg-purple-100 text-purple-800">SYNTHETIC</span>
              )}
            </div>
            <h3 className="text-lg font-bold mt-2">{complaint.title}</h3>
            <p className="text-xs text-slate-500 mt-0.5">
              {complaint.department_name || complaint.category} • {complaint.ward_name || complaint.city} ({complaint.latitude}, {complaint.longitude})
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X className="w-5 h-5" />
          </button>
        </div>

        {complaint.is_critical_hazard && (
          <div className="p-3 rounded-xl bg-red-50 dark:bg-red-900/30 border border-red-200 dark:border-red-800 flex items-start gap-2 text-xs text-red-800 dark:text-red-200">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <strong>Immediate Safety Escalation:</strong> {complaint.escalation_reason}
            </div>
          </div>
        )}

        {/* Lifecycle Timeline */}
        <div className="flex flex-wrap gap-1.5">
          {LIFECYCLE.map((st) => {
            const active = complaint.status === st;
            return (
              <span
                key={st}
                className={`text-[11px] px-2 py-0.5 rounded border ${
                  active
                    ? "bg-civic-600 text-white border-civic-600 font-semibold"
                    : "border-slate-200 dark:border-slate-700 text-slate-500"
                }`}
              >
                {st === "In Progress" ? "In Progress (Under Work)" : st}
              </span>
            );
          })}
        </div>

        <p className="text-sm text-slate-700 dark:text-slate-300 whitespace-pre-line">{complaint.description}</p>

        {/* Images */}
        {complaint.images && complaint.images.length > 0 && (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {complaint.images.map((img) => (
              <div key={img.id} className="rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700">
                <img src={img.file_url} alt={img.evidence_stage} className="w-full h-32 object-cover" />
                <div className="px-2 py-1 text-[10px] bg-slate-50 dark:bg-slate-800 capitalize">
                  {img.evidence_stage} evidence
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Verification & QML Section */}
        {complaint.verification && (
          <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 space-y-2 text-xs">
            <div className="font-semibold flex items-center gap-1.5">
              <ShieldAlert className="w-4 h-4 text-civic-600" />
              AI & Quantum-Assisted Evidence Verification (Advisory)
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <div>Recommended: <strong>{complaint.verification.recommended_status}</strong></div>
              <div>Confidence: <strong>{Math.round(complaint.verification.confidence * 100)}%</strong></div>
              <div>Image Quality: <strong>{Math.round(complaint.verification.quality_score * 100)}%</strong></div>
              <div>QML (QSVC): <strong>{complaint.verification.qml_label} ({Math.round((complaint.verification.qml_confidence || 0) * 100)}%)</strong></div>
            </div>
            {complaint.verification.detected_inconsistencies?.length > 0 && (
              <ul className="list-disc pl-4 text-amber-700 dark:text-amber-300">
                {complaint.verification.detected_inconsistencies.map((inc, i) => (
                  <li key={i}>{inc}</li>
                ))}
              </ul>
            )}
            <p className="text-[11px] text-slate-500">
              Note: Final acceptance or rejection is performed strictly by an authorized departmental officer.
            </p>
          </div>
        )}

        {/* Mitigation Plan */}
        {complaint.mitigation_plan && (
          <div className="p-4 rounded-xl bg-emerald-50/70 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold flex items-center gap-1.5 text-emerald-800 dark:text-emerald-300">
                <CheckCircle2 className="w-4 h-4" />
                Mitigation Plan ({complaint.mitigation_plan.status})
              </div>
              {allowOfficerActions && complaint.mitigation_plan.status === "proposed" && (
                <div className="flex gap-2">
                  <button
                    disabled={busy}
                    onClick={() => handleMitigationDecision("approved")}
                    className="px-2.5 py-1 rounded bg-emerald-600 text-white font-semibold"
                  >
                    Approve Plan & Prioritize
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => handleMitigationDecision("rejected")}
                    className="px-2.5 py-1 rounded bg-red-600 text-white font-semibold"
                  >
                    Reject Plan
                  </button>
                </div>
              )}
            </div>
            <div className="grid sm:grid-cols-2 gap-2">
              <div><strong>Materials:</strong> {complaint.mitigation_plan.required_materials.join(", ")}</div>
              <div><strong>Equipment:</strong> {complaint.mitigation_plan.required_equipment.join(", ")}</div>
              <div><strong>Estimated Cost:</strong> ₹{complaint.mitigation_plan.estimated_cost.toLocaleString()}</div>
              <div><strong>Expected Time:</strong> {complaint.mitigation_plan.expected_completion_hours} hrs ({complaint.mitigation_plan.recommended_workers_count} crew)</div>
            </div>
            <div><strong>Safety Measures:</strong> {complaint.mitigation_plan.safety_measures.join(" • ")}</div>
          </div>
        )}

        {/* Officer Verification & Direct Department Work/Resolution Controls */}
        {allowOfficerActions && (
          <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-700 space-y-3">
            <div className="font-semibold text-sm flex items-center gap-2">
              <Wrench className="w-4 h-4 text-civic-600" />
              Department Inspection, Work Progress & Return Email Controls
            </div>
            <div className="grid sm:grid-cols-2 gap-2">
              <input
                type="text"
                value={officerNotes}
                onChange={(e) => setOfficerNotes(e.target.value)}
                placeholder="Work/inspection notes or reason (emailed to citizen)..."
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              {departments.length > 0 && (
                <select
                  value={routedDeptId}
                  onChange={(e) => setRoutedDeptId(e.target.value)}
                  className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                >
                  <option value="">Keep Current Department</option>
                  {departments.map((d) => (
                    <option key={d.id} value={String(d.id)}>Route to: {d.name}</option>
                  ))}
                </select>
              )}
            </div>
            <div className="flex flex-wrap gap-2 items-center">
              <input
                type="number"
                min={0}
                max={100}
                value={overrideScore}
                onChange={(e) => setOverrideScore(e.target.value)}
                placeholder="Override score (0-100)"
                className="w-44 px-3 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <input
                type="text"
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
                placeholder="Override reason"
                className="flex-1 min-w-[160px] px-3 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <label className="inline-flex items-center gap-1.5 text-xs text-civic-600 cursor-pointer font-medium">
                <Upload className="w-3.5 h-3.5" />
                <span>{workEvidenceFile ? workEvidenceFile.name : "Attach completion/work photo"}</span>
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => setWorkEvidenceFile(e.target.files?.[0] || null)}
                />
              </label>
            </div>

            <div className="space-y-2">
              <div className="text-[11px] font-semibold text-slate-500 uppercase">Step 1: Inspection & Verification</div>
              <div className="flex flex-wrap gap-2">
                <button disabled={busy} onClick={() => handleOfficerDecision("approved")} className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold">
                  Verify & Generate Mitigation
                </button>
                <button disabled={busy} onClick={() => handleOfficerDecision("needs_evidence")} className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold">
                  Request Additional Evidence
                </button>
                <button disabled={busy} onClick={() => handleOfficerDecision("duplicate")} className="px-3 py-1.5 rounded-lg bg-slate-600 hover:bg-slate-700 text-white text-xs font-semibold">
                  Mark Duplicate
                </button>
                <button disabled={busy} onClick={() => handleOfficerDecision("rejected")} className="px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold">
                  Reject
                </button>
              </div>
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-100 dark:border-slate-800">
              <div className="text-[11px] font-semibold text-slate-500 uppercase">Step 2: Direct Field Work & Resolution Status</div>
              <div className="flex flex-wrap gap-2">
                <button disabled={busy} onClick={() => handleWorkflowStatus("Prioritized")} className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold">
                  Prioritize
                </button>
                <button disabled={busy} onClick={() => handleWorkflowStatus("In Progress")} className="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold">
                  Mark Under Work (In Progress)
                </button>
                <button disabled={busy} onClick={() => handleWorkflowStatus("Resolved")} className="px-3 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold">
                  Mark Resolved
                </button>
                <button disabled={busy} onClick={() => handleWorkflowStatus("Escalated")} className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold">
                  Escalate Hazard
                </button>
                <button disabled={busy} onClick={() => handleWorkflowStatus("Closed")} className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold">
                  Close Issue
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Citizen Actions: Upload Additional Evidence, Reconsider, or Feedback */}
        {allowCitizenActions && (complaint.status === "Awaiting Evidence" || complaint.status === "Under Review" || complaint.status === "Reopened") && (
          <div className="p-4 rounded-xl border border-blue-200 dark:border-blue-800 space-y-2">
            <div className="text-sm font-semibold">Submit Additional Evidence</div>
            <div className="flex flex-wrap gap-2 items-center">
              <input
                type="text"
                value={extraNote}
                onChange={(e) => setExtraNote(e.target.value)}
                placeholder="Add additional location or issue details..."
                className="flex-1 min-w-[200px] px-3 py-2 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <label className="inline-flex items-center gap-1.5 text-xs text-civic-600 cursor-pointer font-medium">
                <Upload className="w-3.5 h-3.5" />
                <span>{extraFile ? extraFile.name : "Attach Photo"}</span>
                <input type="file" accept="image/*" className="hidden" onChange={(e) => setExtraFile(e.target.files?.[0] || null)} />
              </label>
              <button disabled={busy} onClick={handleAdditionalEvidence} className="px-4 py-2 rounded-lg bg-civic-600 text-white text-xs font-semibold">
                Upload Evidence
              </button>
            </div>
          </div>
        )}

        {allowCitizenActions && (complaint.status === "Rejected" || complaint.status === "Duplicate") && (
          <div className="p-4 rounded-xl border border-amber-200 dark:border-amber-800 space-y-2">
            <div className="text-sm font-semibold">Request Reconsideration</div>
            {complaint.rejection_reason && <p className="text-xs text-red-600">Reason: {complaint.rejection_reason}</p>}
            <div className="flex gap-2">
              <input
                type="text"
                value={reconsiderNote}
                onChange={(e) => setReconsiderNote(e.target.value)}
                placeholder="Explain why this complaint should be reconsidered..."
                className="flex-1 px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <button disabled={busy} onClick={handleReconsider} className="px-4 py-2 rounded-lg bg-civic-600 text-white text-xs font-semibold">
                Reopen
              </button>
            </div>
          </div>
        )}

        {allowCitizenActions && (complaint.status === "Resolved" || complaint.status === "Closed") && !complaint.feedback && (
          <div className="p-4 rounded-xl border border-emerald-200 dark:border-emerald-800 space-y-2">
            <div className="text-sm font-semibold">Rate Resolution Quality</div>
            <div className="flex flex-wrap gap-2 items-center">
              <select
                value={rating}
                onChange={(e) => setRating(Number(e.target.value))}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                {[5, 4, 3, 2, 1].map((r) => (
                  <option key={r} value={r}>{r} Stars</option>
                ))}
              </select>
              <input
                type="text"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Share your feedback..."
                className="flex-1 px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <button disabled={busy} onClick={handleFeedback} className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-semibold">
                Submit Feedback
              </button>
            </div>
          </div>
        )}

        {emailLogs.length > 0 && (
          <div className="p-3 rounded-xl bg-blue-50/70 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 space-y-1.5 text-xs">
            <div className="font-semibold flex items-center gap-1.5 text-blue-800 dark:text-blue-200">
              <Mail className="w-3.5 h-3.5" /> Return Emails Sent to Citizen ({emailLogs.length})
            </div>
            <div className="space-y-1 max-h-32 overflow-y-auto">
              {emailLogs.map((em) => (
                <div key={em.id} className="flex justify-between gap-2 text-[11px] bg-white/80 dark:bg-slate-800 px-2 py-1 rounded">
                  <span className="truncate">
                    <strong>{em.complaint_status}</strong> → {em.recipient_email} ({em.subject})
                  </span>
                  <span className="shrink-0 font-mono text-emerald-700 dark:text-emerald-300">{em.delivery_mode}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {msg && <p className="text-xs text-civic-600 font-medium">{msg}</p>}
      </div>
    </div>
  );
};
