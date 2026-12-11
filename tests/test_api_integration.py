"""
tests/test_api_integration.py — API auth, validation, CORS, and audit manifest tests.
"""

from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from rcaground.audit.manifest import get_git_info

from pre.main import _cors_origins, app

os.environ.setdefault("VERIFY_WAIT_SECONDS", "0")


@pytest.mark.asyncio
async def test_api_key_auth_enforced_and_query_param_supported(monkeypatch) -> None:
    monkeypatch.setenv("API_KEY", "super-secret-key")
    monkeypatch.delenv("PROM_URL", raising=False)
    monkeypatch.delenv("A13_VERIFY_SLI", raising=False)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        async with app.router.lifespan_context(app):
            # Missing key -> 401
            r_missing = await client.get("/incidents")
            assert r_missing.status_code == 401

            # Wrong key -> 401
            r_wrong = await client.get("/incidents", headers={"X-API-Key": "wrong"})
            assert r_wrong.status_code == 401

            # Valid header -> 200
            r_header = await client.get("/incidents", headers={"X-API-Key": "super-secret-key"})
            assert r_header.status_code == 200

            # Valid query param (SSE pattern) -> 200
            r_query = await client.get("/stats", params={"api_key": "super-secret-key"})
            assert r_query.status_code == 200


@pytest.mark.asyncio
async def test_auth_required_fails_closed_when_key_missing(monkeypatch) -> None:
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.setenv("AUTH_REQUIRED", "true")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        async with app.router.lifespan_context(app):
            r = await client.get("/incidents")
            assert r.status_code == 503


@pytest.mark.asyncio
async def test_trigger_rejects_empty_alert_text(monkeypatch) -> None:
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        async with app.router.lifespan_context(app):
            r = await client.post("/trigger", json={"alert_text": "   ", "source": "test"})
            assert r.status_code == 422


def test_cors_origins_defaults_and_override(monkeypatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    defaults = _cors_origins()
    assert "*" not in defaults
    assert "http://localhost:5173" in defaults

    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com, https://admin.example.com")
    assert _cors_origins() == ["https://app.example.com", "https://admin.example.com"]


def test_get_git_info_returns_real_commit() -> None:
    commit, branch = get_git_info()
    assert commit != "unknown_commit"
    assert len(commit) == 40
    assert branch != "unknown_branch"


@pytest.mark.asyncio
async def test_health_starts_without_triage_artifact_and_triage_raises(monkeypatch, tmp_path) -> None:
    """API and /health must start without a persisted triage model; calling triage raises."""
    from pre.agents.triage import get_triage_model, reset_triage_model_cache

    reset_triage_model_cache()
    monkeypatch.setattr(
        "pre.agents.triage.DEFAULT_TRIAGE_MODEL_PATHS",
        (tmp_path / "missing_triage.joblib",),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        async with app.router.lifespan_context(app):
            resp = await client.get("/health")
            assert resp.status_code == 200
            assert resp.json()["status"] == "ok"

    with pytest.raises(FileNotFoundError, match="train_triage_model.py"):
        get_triage_model()
