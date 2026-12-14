"""HTTP hardening: security headers, CSRF origin check, auth rate limiting."""

import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from . import config

# The SPA bundles its own JS/CSS/fonts; Plotly needs inline styles and
# blob: workers off; KaTeX fonts are bundled. WebSockets go to the same origin.
APP_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data: https://fonts.gstatic.com; "
    "connect-src 'self' ws: wss:; "
    "frame-src 'self'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
)

# Exported reports are standalone documents that load Plotly and KaTeX from
# pinned CDNs. They are sandboxed (no same-origin access to the app's cookies
# or API) so stored report HTML can never act as the signed-in user.
REPORT_CSP = (
    "sandbox allow-scripts allow-popups allow-modals; "
    "default-src 'none'; "
    "script-src 'unsafe-inline' https://cdn.plot.ly https://cdnjs.cloudflare.com; "
    "style-src 'unsafe-inline' https://cdnjs.cloudflare.com; "
    "font-src https://cdnjs.cloudflare.com data:; "
    "img-src data: blob:; "
    "connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _origin_allowed(request: Request) -> bool:
    source = request.headers.get("origin") or request.headers.get("referer")
    if not source:
        # Non-browser clients (curl, tests) send neither; browsers always send
        # Origin on cross-site POSTs, so absence is not a CSRF vector.
        return True
    parts = urlsplit(source)
    origin = f"{parts.scheme}://{parts.netloc}".rstrip("/")
    if origin in config.PUBLIC_ORIGINS:
        return True
    host = request.headers.get("host", "")
    return parts.netloc == host


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if (
            request.method in UNSAFE_METHODS
            and request.url.path.startswith("/api/")
            and not _origin_allowed(request)
        ):
            return JSONResponse({"detail": "cross-origin request rejected"}, status_code=403)
        response = await call_next(request)
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if "/versions/" in request.url.path and request.url.path.endswith("/html"):
            headers["Content-Security-Policy"] = REPORT_CSP
        else:
            headers.setdefault("Content-Security-Policy", APP_CSP)
            headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        if config.IS_PRODUCTION:
            headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


class RateLimiter:
    """Fixed-window-ish sliding log per key. In-process (single worker by design)."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                retry = int(self.window - (now - hits[0])) + 1
                raise HTTPException(
                    429, "too many attempts; try again shortly", headers={"Retry-After": str(retry)}
                )
            hits.append(now)
            if len(self._hits) > 10000:  # bound memory under abuse
                for k in [k for k, v in self._hits.items() if not v][:5000]:
                    self._hits.pop(k, None)


auth_limiter = RateLimiter(config.AUTH_RATE_LIMIT, config.AUTH_RATE_WINDOW_SECONDS)


def client_ip(request: Request) -> str:
    # Behind Caddy, the real client is the first X-Forwarded-For hop; uvicorn's
    # --proxy-headers (trusted proxy only) already rewrites request.client.
    return request.client.host if request.client else "unknown"
