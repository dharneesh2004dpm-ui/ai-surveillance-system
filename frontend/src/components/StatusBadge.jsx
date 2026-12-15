export function RiskBadge({ level, score }) {
  const styles = {
    Critical: "bg-rose-500/20 text-rose-300 border-rose-500/40",
    High: "bg-orange-500/20 text-orange-300 border-orange-500/40",
    Medium: "bg-amber-500/20 text-amber-300 border-amber-500/40",
    Low: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  };
  return (
    <span className={`px-2 py-0.5 text-xs rounded border ${styles[level] || styles.Low}`}>
      {level} {score !== undefined ? `(${score})` : ""}
    </span>
  );
}

export function StatusBadge({ status }) {
  const styles = {
    Pending: "bg-amber-500/15 text-amber-300",
    Verified: "bg-rose-500/20 text-rose-300",
    "False Alarm": "bg-slate-700 text-slate-300",
    online: "bg-emerald-500/20 text-emerald-300",
    reconnecting: "bg-amber-500/20 text-amber-300",
    offline: "bg-rose-500/20 text-rose-300",
  };
  return (
    <span className={`px-2 py-0.5 text-xs rounded ${styles[status] || "bg-slate-800 text-slate-300"}`}>
      {status}
    </span>
  );
}

export function StateMessage({ loading, error, empty, emptyText = "No records found." }) {
  if (loading) return <div className="p-6 text-center text-slate-400 text-sm">Loading...</div>;
  if (error) return <div className="p-4 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">{error}</div>;
  if (empty) return <div className="p-6 text-center text-slate-500 text-sm">{emptyText}</div>;
  return null;
}
