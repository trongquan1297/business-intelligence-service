from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware


CSRF_EXCLUDE_PATHS = {"/api/auth/login", "/api/auth/sso", "/api/auth/refresh", "/ws", "/api/auth/logout", "/api/notify"}

class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.url.path in CSRF_EXCLUDE_PATHS:
                return await call_next(request)

            csrf_cookie = request.cookies.get("csrf_token")
            csrf_header = request.headers.get("x-csrf-token")

            if not csrf_cookie or not csrf_header:
                raise HTTPException(status_code=403, detail="CSRF token missing")

            if csrf_cookie != csrf_header:
                raise HTTPException(status_code=403, detail="CSRF token mismatch")

        response = await call_next(request)
        return response
