"""Small, process-local HTTP safeguards shared by REST and Streamable HTTP."""

import time
from collections import OrderedDict, deque

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

MAX_BODY = 65536
LIMITS = {"/api/login": 12, "/api/signup": 10, "/api/eval/token": 240}
POLICY = (
    "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; connect-src 'self'"
)


class RateWindow:
    """One ASGI worker, no caller-provided forwarding headers or stored credentials."""

    def __init__(self):
        self.buckets = OrderedDict()

    def allow(self, path, host):
        key = (path, host)
        now = time.monotonic()
        bucket = self.buckets.setdefault(key, deque())
        self.buckets.move_to_end(key)
        if len(self.buckets) > 4096:
            self.buckets.popitem(last=False)
        while bucket and bucket[0] <= now - 60:
            bucket.popleft()
        if len(bucket) >= LIMITS[path]:
            return False
        bucket.append(now)
        return True


class Boundary:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.window = RateWindow()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.endpoint(scope, receive, send)
        path = scope["path"].rstrip("/")
        private = path.startswith("/api/") or path == "/mcp"

        async def secured(event):
            if event["type"] == "http.response.start":
                headers = MutableHeaders(scope=event)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "no-referrer"
                headers["X-Frame-Options"] = "DENY"
                headers["Permissions-Policy"] = (
                    "microphone=(self), geolocation=(self), camera=()"
                )
                if private:
                    headers["Cache-Control"] = "private, no-store"
                if "text/html" in headers.get("content-type", "") and path not in (
                    "/docs",
                    "/redoc",
                    "/docs/oauth2-redirect",
                ):
                    headers["Content-Security-Policy"] = POLICY
            await send(event)

        async def reject(status, reason):
            headers = {"Retry-After": "60"} if status == 429 else {}
            await JSONResponse({"detail": reason}, status, headers)(
                scope, receive, secured
            )

        if private and len(Headers(scope=scope).getlist("authorization")) > 1:
            return await reject(400, "Use one authorization header.")
        if private and scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}:
            host = (scope.get("client") or ("unknown",))[0]
            if path in LIMITS and not self.window.allow(path, host):
                return await reject(
                    429, "Too many requests. Wait one minute and retry."
                )
            # Bound actual bytes including chunked bodies, then replay once. Leave
            # subsequent receive() calls available for SSE disconnect handling.
            data = bytearray()
            while True:
                part = await receive()
                if part["type"] == "http.disconnect":
                    return
                chunk = part.get("body", b"")
                if len(data) + len(chunk) > MAX_BODY:
                    return await reject(413, "Request exceeds 64 KiB.")
                data.extend(chunk)
                if not part.get("more_body", False):
                    break
            sent = False

            async def replay():
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": bytes(data), "more_body": False}

            return await self.endpoint(scope, replay, secured)
        await self.endpoint(scope, receive, secured)
