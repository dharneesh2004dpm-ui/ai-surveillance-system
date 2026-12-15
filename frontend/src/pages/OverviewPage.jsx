import { useEffect, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../services/api";
import { RiskBadge, StateMessage, StatusBadge } from "../components/StatusBadge";

export default function OverviewPage() {
  const [data, setData] = useState({ config: null, cameras: [], summary: null, hourly: [], recent: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api.get("/api/config/"),
      api.get("/api/cameras/"),
      api.get("/api/analytics/summary/"),
      api.get("/api/analytics/hourly/"),
      api.get("/api/alerts/?page=1"),
    ])
      .then(([cfg, cams, sum, hr, al]) => {
        setData({
          config: cfg.data,
          cameras: cams.data.results || cams.data,
          summary: sum.data,
          hourly: hr.data,
          recent: (al.data.results || []).slice(0, 5),
        });
      })
      .catch(() => setError("Failed to load overview metrics."))
      .finally(() => setLoading(false));
  }, []);

  if (loading || error) return <StateMessage loading={loading} error={error} />;

  const onlineCount = data.cameras.filter((c) => c.connection_status === "online").length;

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">Security Overview</h1>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">System State</div>
          <div className="text-xl font-bold text-emerald-400 mt-1">{data.config?.armed_status}</div>
        </div>
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Cameras Online</div>
          <div className="text-xl font-bold mt-1">{onlineCount} / {data.cameras.length}</div>
        </div>
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Total Incidents</div>
          <div className="text-xl font-bold mt-1">{data.summary?.total_incidents ?? 0}</div>
        </div>
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">High-Risk Events</div>
          <div className="text-xl font-bold text-rose-400 mt-1">{data.summary?.high_risk_count ?? 0}</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <h2 className="text-sm font-semibold mb-3">Hourly Candidate Events (24h)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.hourly}>
                <XAxis dataKey="hour" tick={{ fontSize: 10, fill: "#94a3b8" }} tickFormatter={(v) => v.slice(11, 16)} />
                <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <h2 className="text-sm font-semibold mb-3">Recent Candidate Events</h2>
          <StateMessage empty={data.recent.length === 0} emptyText="No recent incidents." />
          <div className="space-y-2">
            {data.recent.map((inc) => (
              <div key={inc.id} className="flex items-center justify-between p-2.5 rounded-lg bg-slate-900/70 text-xs">
                <div>
                  <div className="font-medium text-slate-200">{inc.threat_type}</div>
                  <div className="text-slate-400">{inc.camera_name} • {new Date(inc.timestamp).toLocaleTimeString()}</div>
                </div>
                <div className="flex items-center gap-2">
                  <RiskBadge level={inc.risk_level} score={inc.risk_score} />
                  <StatusBadge status={inc.verification_status} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
