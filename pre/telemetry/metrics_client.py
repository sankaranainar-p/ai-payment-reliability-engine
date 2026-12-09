"""
pre/telemetry/metrics_client.py — Deterministic live metrics client.

Provides a clean MetricsClient interface for pre/verification.py and
pre/monitor.py so neither module fabricates outcomes with random draws
nor crashes the API with NotImplementedError when no live Prometheus
instance is configured.

Backends:
  - PrometheusMetricsClient: queries `{PROM_URL}/api/v1/query` over HTTP
    when PROM_URL is set.
  - UnconfiguredMetricsClient: returns verified=False / breached=False so
    verification reports status="unverified" (never fabricating "resolved")
    and monitor polling degrades cleanly without error spam.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

# Default PromQL probes keyed by fault_class for post-remediation verification
# when PROM_URL is configured without an explicit check-level promql query.
DEFAULT_CATEGORY_QUERIES: dict[str, tuple[str, float]] = {
    "cpu": ('avg(rate(container_cpu_usage_seconds_total[1m]))', 0.85),
    "memory": ('avg(container_memory_working_set_bytes / container_spec_memory_limit_bytes)', 0.90),
    "delay": ('histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket[1m])) by (le))', 2.0),
    "loss": ('sum(rate(http_requests_total{status=~"5.."}[1m])) / sum(rate(http_requests_total[1m]))', 0.05),
    "disk": ('1 - (node_filesystem_avail_bytes / node_filesystem_size_bytes)', 0.90),
    "socket": ('sum(rate(node_netstat_Tcp_RetransSegs[1m]))', 100.0),
}


@dataclass(frozen=True)
class MetricReading:
    """Result of evaluating a single live metric check."""

    name: str
    value: float | None
    threshold: float
    breached: bool
    source: str
    verified: bool
    detail: str


class MetricsClient(Protocol):
    """Protocol implemented by live and unconfigured metrics backends."""

    def check_breach(self, check: dict[str, Any]) -> MetricReading: ...

    def check_recovery(self, category: str, severity: str, alert_text: str) -> MetricReading: ...


class UnconfiguredMetricsClient:
    """Safe no-op backend used when no live metrics server (PROM_URL) is configured.

    Never fabricates a 'resolved' or 'breached' outcome; callers receive
    verified=False so verification reports 'unverified' instead of guessing.
    """

    def check_breach(self, check: dict[str, Any]) -> MetricReading:
        name = str(check.get("name", "unknown"))
        threshold = float(check.get("threshold", 1.0))
        return MetricReading(
            name=name,
            value=None,
            threshold=threshold,
            breached=False,
            source="unconfigured",
            verified=False,
            detail="No live metrics backend configured (set PROM_URL to enable live polling).",
        )

    def check_recovery(self, category: str, severity: str, alert_text: str) -> MetricReading:
        return MetricReading(
            name=category,
            value=None,
            threshold=0.0,
            breached=False,
            source="unconfigured",
            verified=False,
            detail=(
                f"Live verification skipped for {category}: no metrics backend configured "
                "(set PROM_URL or A13_VERIFY_SLI to enable live SLI verification)."
            ),
        )


class PrometheusMetricsClient:
    """Queries a Prometheus HTTP API (`/api/v1/query`) for live SLI values."""

    def __init__(self, prom_url: str, timeout: float = 5.0) -> None:
        self.prom_url = prom_url.rstrip("/")
        self.timeout = timeout

    def _instant_query(self, promql: str) -> float | None:
        resp = httpx.get(
            f"{self.prom_url}/api/v1/query",
            params={"query": promql},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != "success":
            return None
        results = payload.get("data", {}).get("result", [])
        if not results:
            return None
        raw_value = results[0].get("value", [None, None])[1]
        return float(raw_value) if raw_value is not None else None

    def check_breach(self, check: dict[str, Any]) -> MetricReading:
        name = str(check.get("name", "unknown"))
        threshold = float(check.get("threshold", 1.0))
        promql = check.get("promql")
        if not promql:
            return MetricReading(
                name=name,
                value=None,
                threshold=threshold,
                breached=False,
                source="prometheus",
                verified=False,
                detail=f"Check '{name}' has no 'promql' query configured.",
            )

        try:
            value = self._instant_query(str(promql))
        except Exception as exc:
            return MetricReading(
                name=name,
                value=None,
                threshold=threshold,
                breached=False,
                source="prometheus",
                verified=False,
                detail=f"Prometheus query failed for '{name}': {exc}",
            )

        if value is None:
            return MetricReading(
                name=name,
                value=None,
                threshold=threshold,
                breached=False,
                source="prometheus",
                verified=False,
                detail=f"Prometheus returned no series for '{name}'.",
            )

        breached = value >= threshold
        return MetricReading(
            name=name,
            value=value,
            threshold=threshold,
            breached=breached,
            source="prometheus",
            verified=True,
            detail=f"Prometheus '{name}'={value:.4f} (threshold={threshold:.4f}, breached={breached}).",
        )

    def check_recovery(self, category: str, severity: str, alert_text: str) -> MetricReading:
        query_spec = DEFAULT_CATEGORY_QUERIES.get(category)
        if query_spec is None:
            return MetricReading(
                name=category,
                value=None,
                threshold=0.0,
                breached=False,
                source="prometheus",
                verified=False,
                detail=f"No default PromQL recovery probe defined for category '{category}'.",
            )

        promql, threshold = query_spec
        reading = self.check_breach({"name": category, "promql": promql, "threshold": threshold})
        return reading


def get_metrics_client() -> MetricsClient:
    """Return PrometheusMetricsClient when PROM_URL is set, else UnconfiguredMetricsClient."""
    prom_url = os.getenv("PROM_URL", "").strip()
    if prom_url:
        return PrometheusMetricsClient(prom_url=prom_url)
    return UnconfiguredMetricsClient()
