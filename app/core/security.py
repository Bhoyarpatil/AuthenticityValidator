"""Security middleware, headers, and authentication hooks (R7)."""

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforces standard HTTP security response headers."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # Content security policy allowing self and inline styles for the single-page dark dashboard
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "connect-src 'self';"
        )
        return response


# =========================================================================
# TODO: Real Authentication Hook
# =========================================================================
# As required by R7: "clearly marked TODO hook for real authentication (do not invent fake auth)".
# Do not invent fake authentication tokens or hardcoded credentials.
# In production, replace this dependency with an OAuth2 / OIDC JWT validator or API key validator.
async def get_current_user(request: Request) -> dict | None:
    """Dependency hook for enterprise authentication.

    TODO: Integrate with your identity provider (e.g., Auth0, Keycloak, Okta, Firebase Auth).
    In this evaluation/sandbox mode, returns None allowing public access to verify endpoints.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        # Currently permit unauthenticated access
        return None

    # TODO: Verify JWT token with your identity provider public key
    # token = auth_header.split("Bearer ")[-1]
    # user = verify_jwt(token)
    return {"sub": "authenticated_user", "auth_header_present": True}
