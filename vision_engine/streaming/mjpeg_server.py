from __future__ import annotations

import json
import logging
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse

import cv2
import numpy as np

logger = logging.getLogger("vision_engine.streaming.mjpeg")


class MJPEGPreviewServer:
    """Lightweight threaded MJPEG server exposing live annotated frames, snapshots, and health."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8081,
        stream_token: str = "",
        health_provider: Callable[[], dict] | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._stream_token = stream_token
        self._health_provider = health_provider or (lambda: {})
        self._lock = threading.Lock()
        self._latest_jpegs: dict[str, bytes] = {}
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def update_frame(self, camera_id: str, frame: np.ndarray) -> None:
        ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            return
        with self._lock:
            self._latest_jpegs[camera_id] = encoded.tobytes()

    def get_jpeg(self, camera_id: str) -> bytes | None:
        with self._lock:
            return self._latest_jpegs.get(camera_id)

    def start(self) -> None:
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                return

            def _is_authorized(self, query_params: dict[str, list[str]]) -> bool:
                if not parent._stream_token:
                    return True
                return query_params.get("token", [""])[0] == parent._stream_token

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                params = parse_qs(parsed.query)

                if parsed.path == "/health":
                    payload = json.dumps(parent._health_provider()).encode("utf-8")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return

                if not self._is_authorized(params):
                    self.send_error(HTTPStatus.UNAUTHORIZED, "Invalid stream token")
                    return

                parts = [p for p in parsed.path.split("/") if p]
                if len(parts) == 3 and parts[0] == "stream" and parts[2] == "snapshot.jpg":
                    jpeg = parent.get_jpeg(parts[1])
                    if jpeg is None:
                        self.send_error(HTTPStatus.NOT_FOUND, "No frame available")
                        return
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(jpeg)))
                    self.end_headers()
                    self.wfile.write(jpeg)
                    return

                if len(parts) == 2 and parts[0] == "stream":
                    cam_id = parts[1]
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Age", "0")
                    self.send_header("Cache-Control", "no-cache, private")
                    self.send_header("Pragma", "no-cache")
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.end_headers()

                    try:
                        while True:
                            jpeg = parent.get_jpeg(cam_id)
                            if jpeg is not None:
                                self.wfile.write(b"--frame\r\n")
                                self.wfile.write(b"Content-Type: image/jpeg\r\n")
                                self.wfile.write(f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii"))
                                self.wfile.write(jpeg)
                                self.wfile.write(b"\r\n")
                            time.sleep(0.066)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        return

                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

        self._server = ThreadingHTTPServer((self._host, self._port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, name="mjpeg-server", daemon=True)
        self._thread.start()
        logger.info("MJPEG preview server listening on http://%s:%d", self._host, self._port)

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
