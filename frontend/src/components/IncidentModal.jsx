import { useState } from "react";
import { X } from "lucide-react";
import api from "../services/api";
import AuthMedia from "./AuthMedia";
import { RiskBadge, StatusBadge } from "./StatusBadge";

export default function IncidentModal({ incident, onClose, onUpdated }) {
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  if (!incident) return null;

  const updateStatus = async (status) => {
    setSaving(true);
    setErr("");
    try {
      const res = await api.patch(`/api/alerts/${incident.id}/`, { verification_status: status });
      onUpdated(res.data);
    } catch (e) {
      setErr(e.response?.data?.error?.message || "Failed to update verification status.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
      <div className="bg-[#111827] border border-slate-700 rounded-xl max-w-3xl w-full max-h-[90vh] overflow-y-auto p-5 space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">{incident.threat_type}</h2>
            <p className="text-xs text-slate-400">
              {incident.camera_name} • {new Date(incident.timestamp).toLocaleString()}
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-slate-800 text-slate-400">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex flex-wrap gap-2 items-center">
          <RiskBadge level={incident.risk_level} score={incident.risk_score} />
          <StatusBadge status={incident.verification_status} />
          <span className="text-xs text-slate-400">Confidence: {(incident.confidence * 100).toFixed(0)}%</span>
        </div>

        {err && <div className="text-xs text-rose-400">{err}</div>}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-slate-900 rounded-lg p-2">
            <div className="text-xs text-slate-400 mb-1">Annotated Snapshot</div>
            <AuthMedia type="image" path={incident.image_url} className="w-full rounded object-cover max-h-64" />
          </div>
          <div className="bg-slate-900 rounded-lg p-2">
            <div className="text-xs text-slate-400 mb-1">Evidence Video Clip</div>
            <AuthMedia type="video" path={incident.video_url} className="w-full rounded max-h-64" />
          </div>
        </div>

        <div className="bg-slate-900/70 rounded-lg p-3 space-y-1">
          <div className="text-xs font-semibold text-slate-300">Description & Contributing Signals</div>
          <p className="text-sm text-slate-200">{incident.description || "Candidate event recorded."}</p>
          <ul className="text-xs text-slate-400 space-y-1 pt-1">
            {(incident.contributing_signals || []).map((sig, idx) => (
              <li key={idx}>
                • <span className="text-slate-200">{sig.name}</span> (+{sig.weight}) — {sig.detail}
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-wrap justify-end gap-2 pt-2 border-t border-slate-800">
          <button
            disabled={saving}
            onClick={() => updateStatus("False Alarm")}
            className="px-4 py-2 rounded-lg text-sm bg-slate-700 hover:bg-slate-600 disabled:opacity-50"
          >
            Mark False Alarm
          </button>
          <button
            disabled={saving}
            onClick={() => updateStatus("Verified")}
            className="px-4 py-2 rounded-lg text-sm bg-rose-600 hover:bg-rose-500 text-white disabled:opacity-50"
          >
            Verify Threat
          </button>
        </div>
      </div>
    </div>
  );
}
