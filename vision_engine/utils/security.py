from __future__ import annotations

from urllib.parse import urlparse, urlunparse


def sanitize_url(url: str) -> str:
    """Mask username and password in HTTP/RTSP stream URLs before logging or API exposure."""
    if not url or "://" not in url:
        return url
    parsed = urlparse(url)
    if parsed.username is None and parsed.password is None:
        return url

    host = parsed.hostname or ""
    if parsed.port is not None:
        host = f"{host}:{parsed.port}"

    netloc = f"***:***@{host}"
    return urlunparse(parsed._replace(netloc=netloc))