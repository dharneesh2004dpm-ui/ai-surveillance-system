import { useEffect, useState } from "react";
import api from "../services/api";
import AuthMedia from "../components/AuthMedia";
import IncidentModal from "../components/IncidentModal";
import { RiskBadge, StateMessage, StatusBadge } from "../components/StatusBadge";

export default function IncidentsPage() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [selected, setSelected] = useState(null);

  const loadIncidents = () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (statusFilter) params.set("verification_status", statusFilter);
    if (riskFilter) params.set("risk_level", riskFilter);

    api
      .get(`/api/alerts/?${params.toString()}`)
      .then((res) => setItems(res.data.results || res.data))
      .catch(() => setError("Failed to load incidents."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadIncidents();
  }, [statusFilter, riskFilter]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold">Incident Gallery</h1>
        <div className="flex flex-wrap gap-2 text-sm">
          <input
            type="text"
            placeholder="Search keywords..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadIncidents()}
            className="px-3 py-1.5 rounded bg-[#111827] border border-slate-700"
          />
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2 py-1.5 rounded bg-[#111827] border border-slate-700"
          >
            <option value="">All Statuses</option>
            <option value="Pending">Pending</option>
            <option value="Verified">Verified</option>
            <option value="False Alarm">False Alarm</option>
          </select>
          <select
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
            className="px-2 py-1.5 rounded bg-[#111827] border border-slate-700"
          >
            <option value="">All Risk Levels</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
          <button onClick={loadIncidents} className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500">
            Filter
          </button>
        </div>
      </div>

      <StateMessage loading={loading} error={error} empty={!loading && items.length === 0} emptyText="No incidents match your filters." />

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {items.map((inc) => (
          <div
            key={inc.id}
            onClick={() => setSelected(inc)}
            className="bg-[#111827] border border-slate-800 hover:border-slate-600 rounded-xl overflow-hidden cursor-pointer transition"
          >
            <div className="h-44 bg-black flex items-center justify-center">
              <AuthMedia type="image" path={inc.image_url} className="w-full h-full object-cover" />
            </div>
            <div className="p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-sm truncate">{inc.threat_type}</span>
                <StatusBadge status={inc.verification_status} />
              </div>
              <div className="text-xs text-slate-400">
                {inc.camera_name} • {new Date(inc.timestamp).toLocaleString()}
              </div>
              <RiskBadge level={inc.risk_level} score={inc.risk_score} />
            </div>
          </div>
        ))}
      </div>

      <IncidentModal
        incident={selected}
        onClose={() => setSelected(null)}
        onUpdated={(updated) => {
          setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
          setSelected(updated);
        }}
      />
    </div>
  );
}
