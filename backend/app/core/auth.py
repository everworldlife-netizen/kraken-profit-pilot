"""
Optional bearer-token authentication for the API.

When API_SECRET_KEY is set in .env, every mutating endpoint (POST/PUT/DELETE)
and the WebSocket require:
    Authorization: Bearer <API_SECRET_KEY>

Read-only GET endpoints are left unauthenticated so dashboards and health
checks work without credentials.

When API_SECRET_KEY is empty (default), all requests pass through — suitable
for localhost-only deployments behind a firewall or reverse proxy that handles
auth upstream.
"""

from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, WebSocket, status

from app.config import get_settings


def _configured_key() -> str:
    return get_settings().api_secret_key


def require_write_token(authorization: str = Header(default="")) -> None:
    """FastAPI dependency — enforce bearer token on mutating endpoints."""
    key = _configured_key()
    if not key:
        return  # auth disabled — localhost / firewall-protected deployment
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(token, key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API token. Set Authorization: Bearer <API_SECRET_KEY>.",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def ws_require_token(websocket: WebSocket) -> bool:
    """
    Check bearer token for WebSocket connections.

    Clients pass the token as a query parameter: /ws?token=<API_SECRET_KEY>
    Returns True if authorized (or auth is disabled), False otherwise.
    WebSocket must be accepted before calling this — send a 403 close frame
    and return False on failure.
    """
    key = _configured_key()
    if not key:
        return True
    token = websocket.query_params.get("token", "")
    if not secrets.compare_digest(token, key):
        await websocket.close(code=4403, reason="Unauthorized")
        return False
    return True
