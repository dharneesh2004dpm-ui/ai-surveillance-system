import { useEffect, useRef, useState } from "react";
import api, { ENGINE_STREAM_URL } from "../services/api";

const DEFAULT_POLY = [[0.25, 0.25], [0.75, 0.25], [0.75, 0.95], [0.25, 0.95]];

export default function ZonesPage() {
  const [cameras, setCameras] = useState([]);
  const [zones, setZones] = useState([]);
  const [cameraId, setCameraId] = useState("");
  const [zoneName, setZoneName] = useState("New Zone 1");
  const [dwell, setDwell] = useState(5.0);
  const [points, setPoints] = useState([]);
  const [dragStart, setDragStart] = useState(null);
  const [snapshotUrl, setSnapshotUrl] = useState(`${ENGINE_STREAM_URL}/stream/0/snapshot.jpg?t=${Date.now()}`);
  const canvasRef = useRef(null);
  const imgRef = useRef(new Image());

  const loadAll = () => {
    api.get("/api/cameras/").then((r) => {
      const list = r.data.results || r.data;
      setCameras(list);
      if (list.length && !cameraId) setCameraId(String(list[0].id));
    });
    api.get("/api/zones/").then((r) => {
      const list = r.data.results || r.data;
      setZones(list);
      setZoneName(`New Zone ${list.length + 1}`);
    });
  };

  useEffect(loadAll, []);

  const redraw = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const img = imgRef.current;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (img.complete && img.naturalWidth > 0) {
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    } else {
      ctx.fillStyle = "#0f172a";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }

    if (points.length >= 3) {
      ctx.strokeStyle = "#38bdf8";
      ctx.fillStyle = "rgba(56, 189, 248, 0.22)";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      points.forEach(([nx, ny], i) => {
        const x = nx * canvas.width;
        const y = ny * canvas.height;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
  };

  useEffect(() => {
    const img = imgRef.current;
    img.crossOrigin = "anonymous";
    img.onload = redraw;
    img.src = snapshotUrl;
  }, [snapshotUrl]);

  useEffect(redraw, [points]);

  const getNormCoords = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    const nx = Math.max(0, Math.min(1, Number(((e.clientX - rect.left) / rect.width).toFixed(3))));
    const ny = Math.max(0, Math.min(1, Number(((e.clientY - rect.top) / rect.height).toFixed(3))));
    return [nx, ny];
  };

  const handleMouseDown = (e) => setDragStart(getNormCoords(e));
  const handleMouseMove = (e) => {
    if (!dragStart) return;
    const [x2, y2] = getNormCoords(e);
    const [x1, y1] = dragStart;
    setPoints([[x1, y1], [x2, y1], [x2, y2], [x1, y2]]);
  };
  const handleMouseUp = () => setDragStart(null);

  const saveZone = async (e) => {
    e.preventDefault();
    if (points.length < 3 || !cameraId) return;
    await api.post("/api/zones/", {
      zone_name: zoneName.trim() || `New Zone ${zones.length + 1}`,
      camera: Number(cameraId),
      polygon_coordinates: points,
      dwell_threshold: Number(dwell),
      enabled: true,
    });
    setPoints([]);
    loadAll();
  };

  const toggleZone = async (z) => {
    await api.patch(`/api/zones/${z.id}/`, { enabled: !z.enabled });
    loadAll();
  };

  const deleteZone = async (id) => {
    await api.delete(`/api/zones/${id}/`);
    loadAll();
  };

  const defaultZone = zones.find((z) => z.zone_name === "Default Zone");
  const toggleDefaultZone = async () => {
    if (!cameraId) return;
    if (defaultZone) {
      await api.delete(`/api/zones/${defaultZone.id}/`);
    } else {
      await api.post("/api/zones/", {
        zone_name: "Default Zone",
        camera: Number(cameraId),
        polygon_coordinates: DEFAULT_POLY,
        dwell_threshold: 5.0,
        enabled: true,
      });
    }
    loadAll();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">Zone Management (Drag box & select active zones)</h1>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={toggleDefaultZone}
            className={`px-3 py-1.5 rounded text-xs font-medium ${
              defaultZone
                ? "bg-rose-600/20 text-rose-300 hover:bg-rose-600/40"
                : "bg-amber-600/20 text-amber-300 hover:bg-amber-600/40"
            }`}
          >
            {defaultZone ? "Remove Default Zone" : "Add Default Zone"}
          </button>
          <button
            type="button"
            onClick={() => setSnapshotUrl(`${ENGINE_STREAM_URL}/stream/0/snapshot.jpg?t=${Date.now()}`)}
            className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs"
          >
            Refresh Frame
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-[#111827] border border-slate-800 rounded-xl p-3">
          <canvas
            ref={canvasRef}
            width={640}
            height={360}
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
            className="w-full rounded border border-slate-700 cursor-crosshair bg-slate-900 select-none"
          />
          <div className="flex justify-between items-center mt-2 text-xs text-slate-400">
            <span>Drag mouse to draw new box ({points.length} pts)</span>
            <button type="button" onClick={() => setPoints([])} className="px-2 py-1 rounded bg-slate-800 text-slate-200">
              Clear Drawing
            </button>
          </div>
        </div>

        <form onSubmit={saveZone} className="bg-[#111827] border border-slate-800 rounded-xl p-4 space-y-3">
          <select value={cameraId} onChange={(e) => setCameraId(e.target.value)} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm">
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>{c.camera_name}</option>
            ))}
          </select>
          <input required value={zoneName} onChange={(e) => setZoneName(e.target.value)} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm" placeholder="Zone Name" />
          <input type="number" step="0.5" min="1" value={dwell} onChange={(e) => setDwell(e.target.value)} className="w-full px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm" placeholder="Dwell Threshold (s)" />
          <button disabled={points.length < 3} className="w-full py-2 rounded bg-emerald-600 hover:bg-emerald-500 text-sm font-medium disabled:opacity-50">
            Save Zone ({points.length} pts)
          </button>

          <div className="pt-3 border-t border-slate-800 space-y-2">
            <div className="text-xs font-semibold text-slate-400">Select Active Zones for Live Camera</div>
            {zones.length === 0 && <div className="text-xs text-slate-500">No zones saved yet.</div>}
            {zones.map((z) => (
              <div key={z.id} className="flex items-center justify-between text-xs bg-slate-900 p-2 rounded gap-2">
                <label className="flex items-center gap-2 cursor-pointer flex-1 truncate">
                  <input type="checkbox" checked={z.enabled} onChange={() => toggleZone(z)} />
                  <span className={z.enabled ? "text-emerald-300 font-medium" : "text-slate-500 line-through"}>
                    {z.zone_name} ({z.dwell_threshold}s)
                  </span>
                </label>
                <button type="button" onClick={() => deleteZone(z.id)} className="text-rose-400 hover:text-rose-300">
                  Delete
                </button>
              </div>
            ))}
          </div>
        </form>
      </div>
    </div>
  );
}