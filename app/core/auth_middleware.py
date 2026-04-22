"""
app/core/auth_middleware.py
FastAPI dependency for session-based authentication.
Set DISABLE_AUTH=true to bypass for local development and tests.
"""
from __future__ import annotations

import os

from fastapi import HTTPException, Request


async def require_auth(request: Request) -> str:
    """Return authenticated email from session, or raise 401. Bypassed when DISABLE_AUTH=true."""
    if os.getenv("DISABLE_AUTH", "false").lower() == "true":
        return "test@test.com"

    email = request.session.get("email")
    if not email:
        raise HTTPException(status_code=401, detail="Authentication required")
    return email
