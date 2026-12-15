import { useEffect, useState } from "react";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../services/api";
import { StateMessage } from "../components/StatusBadge";

const COLORS = ["#10b981", "#f59e0b", "#f97316", "#ef4444"];

export default function AnalyticsPage() {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/api/analytics/summary/").then((r) => setSummary(r.data)).finally(() => setLoading(false));
  }, []);

  if (loading || !summary) return <StateMessage loading={loading} empty={!loading} />;

  const riskData = Object.entries(summary.risk_distribution || {}).map(([name, value]) => ({ name, value }));

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">Analytics & False-Alarm Rate</h1>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Total Events</div>
          <div className="text-2xl font-bold">{summary.total_incidents}</div>
        </div>
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">Verified Threats</div>
          <div className="text-2xl font-bold text-rose-400">{summary.verified_count}</div>
        </div>
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">False Alarms</div>
          <div className="text-2xl font-bold text-slate-300">{summary.false_alarm_count}</div>
        </div>
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4">
          <div className="text-xs text-slate-400">False Alarm Rate</div>
          <div className="text-2xl font-bold text-amber-400">{summary.false_alarm_rate}%</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4 h-72">
          <h2 className="text-sm font-semibold mb-2">Risk Level Distribution</h2>
          <ResponsiveContainer width="100%" height="90%">
            <PieChart>
              <Pie data={riskData} dataKey="value" nameKey="name" outerRadius={80} label>
                {riskData.map((_, idx) => <Cell key={idx} fill={COLORS[idx % COLORS.length]} />)}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-[#111827] border border-slate-800 rounded-xl p-4 h-72">
          <h2 className="text-sm font-semibold mb-2">Events by Category</h2>
          <ResponsiveContainer width="100%" height="90%">
            <BarChart data={summary.by_category || []}>
              <XAxis dataKey="threat_type" tick={{ fontSize: 10, fill: "#94a3b8" }} />
              <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="count" fill="#38bdf8" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
