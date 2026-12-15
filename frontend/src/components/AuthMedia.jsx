import { useEffect, useState } from "react";
import api from "../services/api";

export default function AuthMedia({ type = "image", path, alt = "Evidence", className = "" }) {
  const [blobUrl, setBlobUrl] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!path) return;
    let active = true;
    let objectUrl = null;
    setFailed(false);

    api
      .get(path, { responseType: "blob" })
      .then((res) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(res.data);
        setBlobUrl(objectUrl);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);

  if (!path) return <div className="text-xs text-slate-500">No media attached</div>;
  if (failed) return <div className="text-xs text-rose-400">Unable to load media</div>;
  if (!blobUrl) return <div className="text-xs text-slate-400">Loading media...</div>;

  if (type === "video") {
    return <video src={blobUrl} controls className={className} />;
  }
  return <img src={blobUrl} alt={alt} className={className} />;
}
