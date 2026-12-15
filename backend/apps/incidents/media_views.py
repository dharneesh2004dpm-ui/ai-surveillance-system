from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView


class ProtectedMediaView(APIView):
    """Serves authenticated evidence files with HTTP 206 Partial Content support for video seeking."""

    permission_classes = [IsAuthenticated]

    def get(self, request, file_path: str):
        media_root = Path(settings.MEDIA_ROOT).resolve()
        target = (media_root / file_path).resolve()

        if not target.is_relative_to(media_root) or not target.is_file():
            raise Http404("Media file not found.")

        content_type, _ = mimetypes.guess_type(str(target))
        content_type = content_type or "application/octet-stream"
        file_size = target.stat().st_size

        range_header = request.META.get("HTTP_RANGE", "").strip()
        range_match = re.match(r"bytes=(\d+)-(\d*)", range_header)
        if not range_match:
            resp = FileResponse(target.open("rb"), content_type=content_type)
            resp["Accept-Ranges"] = "bytes"
            resp["Content-Length"] = str(file_size)
            return resp

        start = int(range_match.group(1))
        end = int(range_match.group(2)) if range_match.group(2) else file_size - 1
        end = min(end, file_size - 1)
        if start > end or start >= file_size:
            return HttpResponse(status=416)

        length = end - start + 1
        with target.open("rb") as f:
            f.seek(start)
            data = f.read(length)

        resp = HttpResponse(data, status=206, content_type=content_type)
        resp["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        resp["Accept-Ranges"] = "bytes"
        resp["Content-Length"] = str(length)
        return resp
