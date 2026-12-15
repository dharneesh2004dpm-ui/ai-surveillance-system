import { useEffect, useState } from "react";
import api, { ENGINE_STREAM_URL } from "../services/api";
import { StateMessage, StatusBadge } from "../components/StatusBadge";

export default function LiveMonitoringPage() {
  const [cameras, setCameras] = useState([]);
  const [selectedId, setSelectedId] = useState("0");
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get("/api/cameras/").then((res) => {
      const list = res.data.results || res.data;
      setCameras(list);
      if (list.length > 0) setSelectedId(String(Math.max(0, list[0].id - 1)));
    }).finally(() => setLoading(false));

    const timer = setInterval(() => {
      fetch(`${ENGINE_STREAM_URL}/health`)
        .then((r) => r.json())
        .then(setHealth)
        .catch(() => setHealth(null));
    }, 3000);
    return () => clearInterval(timer);
  }, []);

  if (loading) return <StateMessage loading={true} />;

  const camHealth = health?.cameras?.[selectedId];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold">Live Monitoring</h1>
        <div className="flex items-center gap-3 text-xs">
          <StatusBadge status={camHealth?.status || "offline"} />
          <span className="text-slate-400">Cap FPS: {camHealth?.capture_fps ?? "--"}</span>
          <span className="text-slate-400">Inf FPS: {health?.inference_fps ?? "--"}</span>
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="bg-[#111827] border border-slate-700 rounded px-2 py-1 text-slate-200"
          >
            <option value="0">Primary Webcam (0)</option>
            {cameras.map((c, idx) => (
              <option key={c.id} value={String(idx)}>{c.camera_name}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="bg-[#111827] border border-slate-800 rounded-xl p-3">
        <img
          src={`${ENGINE_STREAM_URL}/stream/${selectedId}`}
          alt="Live MJPEG Stream"
          className="w-full max-h-[72vh] object-contain rounded bg-black"
        />
      </div>
    </div>
  );
}
