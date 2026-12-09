"""
tests/test_verification_stub.py — Tests for deterministic verification and
monitor metric polling via pre.telemetry.metrics_client.

Verifies:
  - Without PROM_URL / A13_VERIFY_SLI, verify() returns status="unverified"
    (simulated=False) rather than fabricating "resolved" or crashing.
  - Without PROM_URL, monitor live checks return False cleanly.
  - With PROM_URL set (mocked Prometheus API), verify() returns "resolved"
    when the metric is below threshold and "unresolved" when breaching.
  - POST /trigger succeeds end-to-end (HTTP 200) and records status="unverified"
    when no live Prometheus backend is configured.
"""

from __future__ import annotations

import os

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from pre.main import app
from pre.telemetry.metrics_client import PrometheusMetricsClient

# Skip verify()'s wait so this test suite runs fast.
os.environ.setdefault("VERIFY_WAIT_SECONDS", "0")


@pytest.mark.asyncio
async def test_verify_unconfigured_returns_unverified(monkeypatch) -> None:
    from pre.verification import verify

    monkeypatch.delenv("A13_VERIFY_SLI", raising=False)
    monkeypatch.delenv("PROM_URL", raising=False)

    result = await verify(category="cpu", severity="SEV-2", alert_text="cpu high")
    assert result["status"] == "unverified"
    assert result["simulated"] is False
    assert "PROM_URL" in result["details"]


@pytest.mark.asyncio
async def test_verify_with_prometheus_resolved_and_unresolved(monkeypatch) -> None:
    from pre.verification import verify

    monkeypatch.delenv("A13_VERIFY_SLI", raising=False)
    monkeypatch.setenv("PROM_URL", "http://prometheus.local:9090")

    def _mock_ok(url: str, params: dict, timeout: float) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "success", "data": {"result": [{"value": [1700000000, "0.25"]}]}},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", _mock_ok)
    resolved = await verify(category="cpu", severity="SEV-2", alert_text="cpu high")
    assert resolved["status"] == "resolved"
    assert resolved["simulated"] is False

    def _mock_breach(url: str, params: dict, timeout: float) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "success", "data": {"result": [{"value": [1700000000, "0.95"]}]}},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", _mock_breach)
    unresolved = await verify(category="cpu", severity="SEV-2", alert_text="cpu high")
    assert unresolved["status"] == "unresolved"
    assert unresolved["simulated"] is False


def test_monitor_check_unconfigured_returns_false(monkeypatch) -> None:
    from pre.monitor import _check_live_metric

    monkeypatch.delenv("PROM_URL", raising=False)
    assert _check_live_metric({"name": "test_check", "threshold": 1.0}) is False


def test_prometheus_client_breach_detection(monkeypatch) -> None:
    def _mock_get(url: str, params: dict, timeout: float) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "success", "data": {"result": [{"value": [1700000000, "92.5"]}]}},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", _mock_get)
    client = PrometheusMetricsClient("http://prometheus.local:9090")
    reading = client.check_breach({"name": "cpu_high", "promql": "up", "threshold": 80.0})
    assert reading.verified is True
    assert reading.breached is True
    assert reading.value == 92.5


@pytest.mark.asyncio
async def test_trigger_endpoint_succeeds_end_to_end_when_unconfigured(monkeypatch) -> None:
    monkeypatch.delenv("A13_VERIFY_SLI", raising=False)
    monkeypatch.delenv("PROM_URL", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        async with app.router.lifespan_context(app):
            response = await client.post(
                "/trigger",
                json={"alert_text": "cpu utilization 99% payment nodes", "source": "test"},
            )

    assert response.status_code == 200
    body = response.json()
    assert body["verification"]["status"] == "unverified"
    assert body["verification"]["simulated"] is False
    assert body["classification"]["category"]
