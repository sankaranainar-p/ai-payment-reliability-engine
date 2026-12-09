"""
pre/verification.py — Post-remediation incident verification.

Waits VERIFY_WAIT_SECONDS (env, default 10) then re-polls live metrics via
pre.telemetry.metrics_client (or A13's pre.verify.kpi_verifier when
A13_VERIFY_SLI is set) to determine whether the incident has resolved.

When no live metrics backend is configured, returns status="unverified"
explicitly rather than fabricating "resolved" or crashing with HTTP 500.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from pre.telemetry.metrics_client import get_metrics_client


def _wait_seconds() -> float:
    return float(os.getenv("VERIFY_WAIT_SECONDS", "10"))


def _check_resolution(category: str, severity: str, alert_text: str) -> tuple[str, str]:
    """Re-poll the real SLI to determine whether the incident has resolved.

    Returns (status, details) where status is one of:
      - "resolved"   — live SLI confirmed back within objective
      - "unresolved" — live SLI still breaching objective
      - "unverified" — no live metrics backend configured or query returned no data
    """
    sli = os.getenv("A13_VERIFY_SLI")
    if sli:
        from pre.verify.kpi_verifier import wait_for_recovery

        recovered = wait_for_recovery(sli).recovered
        if recovered:
            return "resolved", f"SLI '{sli}' recovered within objective for {category}."
        return "unresolved", f"SLI '{sli}' still breaching after remediation for {category}."

    client = get_metrics_client()
    reading = client.check_recovery(category=category, severity=severity, alert_text=alert_text)
    if not reading.verified:
        return "unverified", reading.detail
    if not reading.breached:
        return "resolved", f"Metrics returned to normal after remediation for {category}. ({reading.detail})"
    return "unresolved", f"Metrics still anomalous after remediation for {category}. ({reading.detail})"


async def verify(
    category: str,
    severity: str,
    alert_text: str,
    remediation_details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Wait, then re-poll metrics for the given incident.

    Returns a dict with keys:
        status          "resolved" | "unresolved" | "unverified"
        category        echoed back
        severity        echoed back
        wait_seconds    how long we waited
        simulated       False (no random/simulated outcomes)
        details         human-readable outcome description
    """
    wait = _wait_seconds()
    await asyncio.sleep(wait)

    status, details = _check_resolution(category, severity, alert_text)

    return {
        "status": status,
        "category": category,
        "severity": severity,
        "wait_seconds": wait,
        "simulated": False,
        "details": details,
    }
