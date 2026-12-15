import { useEffect, useState } from "react";
import api from "../services/api";
import { StateMessage } from "../components/StatusBadge";

export default function SettingsPage() {
  const [cfg, setCfg] = useState(null);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    api.get("/api/config/").then((r) => setCfg(r.data)).catch(() => setErr("Failed to load config.")).finally(() => setLoading(false));
  }, []);

  const saveConfig = async (e) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    try {
      const r = await api.patch("/api/config/", cfg);
      setCfg(r.data);
      setMsg("Settings saved.");
    } catch (ex) {
      setErr(ex.response?.data?.error?.message || "Only admins can modify system settings.");
    }
  };

  if (loading) return <StateMessage loading={true} />;

  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="text-xl font-bold">System Settings & Arming</h1>
      {msg && <div className="p-2 rounded bg-emerald-500/15 text-emerald-300 text-xs">{msg}</div>}
      {err && <div className="p-2 rounded bg-rose-500/15 text-rose-300 text-xs">{err}</div>}
      {cfg && (
        <form onSubmit={saveConfig} className="bg-[#111827] border border-slate-800 rounded-xl p-5 space-y-4 text-sm">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Armed Status</label>
            <select
              value={cfg.armed_status}
              onChange={(e) => setCfg({ ...cfg, armed_status: e.target.value })}
              className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700"
            >
              <option value="Armed">Armed</option>
              <option value="Disarmed">Disarmed</option>
              <option value="Scheduled">Scheduled</option>
              <option value="Offline">Offline</option>
            </select>
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={cfg.night_schedule_enabled} onChange={(e) => setCfg({ ...cfg, night_schedule_enabled: e.target.checked })} />
            Enable Night Schedule
          </label>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Schedule Start</label>
              <input type="time" value={cfg.schedule_start?.slice(0, 5)} onChange={(e) => setCfg({ ...cfg, schedule_start: e.target.value })} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Schedule End</label>
              <input type="time" value={cfg.schedule_end?.slice(0, 5)} onChange={(e) => setCfg({ ...cfg, schedule_end: e.target.value })} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700" />
            </div>
          </div>
          <div className="flex gap-6">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={cfg.siren_enabled} onChange={(e) => setCfg({ ...cfg, siren_enabled: e.target.checked })} />
              Siren Enabled
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={cfg.telegram_enabled} onChange={(e) => setCfg({ ...cfg, telegram_enabled: e.target.checked })} />
              Telegram Enabled
            </label>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Risk Threshold</label>
              <input type="number" value={cfg.risk_threshold} onChange={(e) => setCfg({ ...cfg, risk_threshold: Number(e.target.value) })} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Cooldown (s)</label>
              <input type="number" value={cfg.notification_cooldown} onChange={(e) => setCfg({ ...cfg, notification_cooldown: Number(e.target.value) })} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700" />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Retention (days)</label>
              <input type="number" value={cfg.evidence_retention_days} onChange={(e) => setCfg({ ...cfg, evidence_retention_days: Number(e.target.value) })} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700" />
            </div>
          </div>
          <button className="px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 font-medium">Save Settings</button>
        </form>
      )}
    </div>
  );
}
