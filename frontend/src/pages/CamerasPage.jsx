import { useEffect, useState } from "react";
import api from "../services/api";
import { StateMessage, StatusBadge } from "../components/StatusBadge";

export default function CamerasPage() {
  const [cameras, setCameras] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [type, setType] = useState("webcam");
  const [url, setUrl] = useState("0");
  const [location, setLocation] = useState("");

  const load = () => {
    setError("");
    api
      .get("/api/cameras/")
      .then((r) => setCameras(r.data.results || r.data))
      .catch(() => setError("Failed to load cameras."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const addCamera = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api.post("/api/cameras/", {
        camera_name: name.trim(),
        camera_type: type,
        stream_url: url.trim() || "0",
        location: location.trim(),
      });
      setName("");
      setLocation("");
      load();
    } catch (ex) {
      setError(ex.response?.data?.error?.message || ex.message || "Failed to add camera.");
    } finally {
      setSaving(false);
    }
  };

  const toggleCamera = async (cam) => {
    await api.patch(`/api/cameras/${cam.id}/`, { enabled: !cam.enabled });
    load();
  };

  const deleteCamera = async (id) => {
    await api.delete(`/api/cameras/${id}/`);
    load();
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">Camera Management</h1>
      {error && <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 text-sm">{error}</div>}
      <form onSubmit={addCamera} className="bg-[#111827] border border-slate-800 rounded-xl p-4 grid grid-cols-1 md:grid-cols-5 gap-3">
        <input required placeholder="Camera Name" value={name} onChange={(e) => setName(e.target.value)} className="px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm" />
        <select value={type} onChange={(e) => setType(e.target.value)} className="px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm">
          <option value="webcam">Webcam</option>
          <option value="http">HTTP/MJPEG</option>
          <option value="rtsp">RTSP</option>
        </select>
        <input required placeholder="Index or Stream URL" value={url} onChange={(e) => setUrl(e.target.value)} className="px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm" />
        <input placeholder="Location" value={location} onChange={(e) => setLocation(e.target.value)} className="px-3 py-2 rounded bg-slate-900 border border-slate-700 text-sm" />
        <button type="submit" disabled={saving} className="px-4 py-2 rounded bg-emerald-600 hover:bg-emerald-500 text-sm font-medium disabled:opacity-50">
          {saving ? "Adding..." : "Add Camera"}
        </button>
      </form>

      <StateMessage loading={loading} empty={!loading && cameras.length === 0} emptyText="No cameras configured." />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {cameras.map((cam) => (
          <div key={cam.id} className="bg-[#111827] border border-slate-800 rounded-xl p-4 flex items-center justify-between">
            <div>
              <div className="font-semibold">{cam.camera_name}</div>
              <div className="text-xs text-slate-400">{cam.camera_type} • {cam.location || "No location"}</div>
              <div className="mt-1"><StatusBadge status={cam.connection_status} /></div>
            </div>
            <div className="flex gap-2 text-xs">
              <button onClick={() => toggleCamera(cam)} className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700">
                {cam.enabled ? "Disable" : "Enable"}
              </button>
              <button onClick={() => deleteCamera(cam.id)} className="px-3 py-1.5 rounded bg-rose-600/20 text-rose-300 hover:bg-rose-600/40">
                Delete
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}