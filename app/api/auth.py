"""
app/api/auth.py
Google OAuth 2.0 routes. Requires GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET,
ALLOWED_EMAILS (comma-separated), and SESSION_SECRET_KEY env vars.
"""
from __future__ import annotations

import logging
import os

from authlib.integrations.httpx_client import AsyncOAuth2Client
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

logger = logging.getLogger(__name__)
auth_router = APIRouter()

_GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/auth"
_GOOGLE_TOKEN_URL = "https://accounts.google.com/o/oauth2/token"
_GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
_SCOPES = "openid email"


def _get_redirect_uri(request: Request) -> str:
    return str(request.base_url).rstrip("/") + "/auth/callback"


def _is_email_allowed(email: str) -> bool:
    raw = os.getenv("ALLOWED_EMAILS", "")
    if not raw.strip():
        return True  # no allowlist configured — open access
    entries = [e.strip().lower() for e in raw.split(",") if e.strip()]
    for entry in entries:
        if entry.startswith("@"):
            if email.endswith(entry):
                return True
        elif email == entry:
            return True
    return False


@auth_router.get("/auth/google")
async def google_login(request: Request):
    """Redirect to Google OAuth consent screen."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    if not client_id:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID not configured")

    client = AsyncOAuth2Client(client_id=client_id, scope=_SCOPES)
    redirect_uri = _get_redirect_uri(request)
    uri, state = client.create_authorization_url(_GOOGLE_AUTHORIZE_URL, redirect_uri=redirect_uri)
    request.session["oauth_state"] = state
    return RedirectResponse(uri)


@auth_router.get("/auth/callback")
async def google_callback(request: Request, code: str | None = None):
    """Handle OAuth callback, validate email, set session cookie."""
    if not code:
        raise HTTPException(status_code=400, detail="Missing authorization code")

    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
    redirect_uri = _get_redirect_uri(request)

    try:
        async with AsyncOAuth2Client(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
        ) as client:
            token = await client.fetch_token(_GOOGLE_TOKEN_URL, code=code)
            resp = await client.get(_GOOGLE_USERINFO_URL)
            userinfo = resp.json()
    except Exception as exc:
        logger.error("OAuth callback failed: %s", exc)
        raise HTTPException(status_code=400, detail="OAuth flow failed")

    email = (userinfo.get("email") or "").lower()

    if not _is_email_allowed(email):
        logger.warning("auth/callback: rejected email %s (not in ALLOWED_EMAILS)", email)
        raise HTTPException(status_code=401, detail="Email not authorized")

    request.session["email"] = email
    logger.info("auth/callback: authenticated %s", email)
    return RedirectResponse("/")


@auth_router.get("/auth/logout")
async def logout(request: Request):
    """Clear session and redirect to home."""
    request.session.clear()
    return RedirectResponse("/")


@auth_router.get("/auth/me")
async def me(request: Request):
    """Return authenticated user info or 401."""
    email = request.session.get("email")
    if not email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return JSONResponse({"email": email, "authenticated": True})
