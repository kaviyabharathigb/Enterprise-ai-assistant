import time
from collections import defaultdict, deque
from threading import Lock

from starlette.responses import JSONResponse


class RequestRateLimitMiddleware:
    """Small per-process request limiter; use a shared gateway for multi-replica deployments."""

    def __init__(self, app, limit: int = 120, window_seconds: int = 60, login_limit: int = 10) -> None:
        self.app = app
        self.limit = limit
        self.window_seconds = window_seconds
        self.login_limit = login_limit
        self._events: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        address = client[0] if client else "unknown"
        path = scope.get("path", "")
        key = (address, "login" if path.endswith("/auth/login") else "api")
        now = time.monotonic()
        limited = False
        with self._lock:
            events = self._events[key]
            while events and now - events[0] >= self.window_seconds:
                events.popleft()
            maximum = self.login_limit if key[1] == "login" else self.limit
            if len(events) >= maximum:
                limited = True
            else:
                events.append(now)
            if len(self._events) > 5000:
                expired_before = now - self.window_seconds
                for stale_key in [item for item, values in self._events.items() if not values or values[-1] < expired_before]:
                    self._events.pop(stale_key, None)
        if limited:
            response = JSONResponse(status_code=429, content={"detail": "Too many requests. Please retry later."}, headers={"Retry-After": str(self.window_seconds)})
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    def __init__(self, app, enable_hsts: bool = False) -> None:
        self.app = app
        self.enable_hsts = enable_hsts

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing = {key.lower() for key, _ in headers}
                additions = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                ]
                if self.enable_hsts and scope.get("scheme") == "https" and b"strict-transport-security" not in existing:
                    additions.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                message["headers"] = headers + [item for item in additions if item[0] not in existing]
            await send(message)

        await self.app(scope, receive, send_with_headers)
