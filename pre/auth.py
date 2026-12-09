"""
pre/auth.py — API key authentication dependency.

Accepts the key via:
  - X-API-Key request header  (all endpoints)
  - ?api_key= query parameter (SSE endpoint — browsers can't set headers on EventSource)

Behaviour:
  - API_KEY set, key matches (constant-time) → allow
  - API_KEY set, key missing or wrong        → HTTP 401
  - API_KEY unset and AUTH_REQUIRED=true     → HTTP 503 (fail closed)
  - API_KEY unset in local dev mode          → allow all requests
"""

from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException, Query


def _auth_required() -> bool:
    return os.getenv("AUTH_REQUIRED", "").strip().lower() in {"1", "true", "yes"}


async def verify_api_key(
    x_api_key: str | None = Header(None),
    api_key: str | None = Query(None),
) -> None:
    """FastAPI dependency that enforces constant-time API key authentication."""
    required = os.getenv("API_KEY")

    if not required:
        if _auth_required():
            raise HTTPException(
                status_code=503,
                detail="API authentication is required but API_KEY is not configured",
            )
        return  # Local dev mode — no key configured

    provided = x_api_key or api_key

    if provided is None or not hmac.compare_digest(provided, required):
        print(
            "[auth] Unauthorized request — "
            + ("missing API key" if provided is None else "invalid API key"),
            flush=True,
        )
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
