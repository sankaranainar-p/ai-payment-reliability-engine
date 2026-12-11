"""
pre/agents/triage.py — Calibrated triage agent with abstention.

Combines ML (TF-IDF + logistic regression + isotonic calibration) with
structured LLM votes to classify payment incidents with abstention.

Features:
- TF-IDF over synthesised alert text
- KPI shape features: breach magnitude, slope, co-breaching count, SLI id
- Per-class LLM reliability weights learned on validation
- Isotonic calibration on validation split
- Abstention when max posterior < tau (tuned for 95% precision)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import joblib
import numpy as np
from rcaground.signals.alert_synth import Alert
from rcaground.signals.types import FailureCase
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from pre.classifier.llm import classify_with_llm
from pre.classifier.taxonomy import all_categories


@dataclass(frozen=True)
class TriageResult:
    """Result of triage classification with optional abstention."""

    fault_class: str
    sli: Optional[str]
    severity: str  # SEV-1..SEV-4
    posterior: float  # max class probability
    abstain: bool  # True if posterior < tau


class KPIFeatures:
    """Extract KPI shape features from a FailureCase and Alert."""

    @staticmethod
    def breach_magnitude(alert: Alert, case: FailureCase) -> float:
        """How far the metric exceeded its threshold (as z-score)."""
        return alert.z_score if alert.z_score else 0.0

    @staticmethod
    def slope_60s(case: FailureCase, metric_key: Optional[str]) -> float:
        """Rate of change over the 60 seconds before breach."""
        if not metric_key or metric_key not in case.metrics:
            return 0.0

        series = case.metrics[metric_key]
        if len(series) < 2:
            return 0.0

        # Find breach time and compute slope from 60s before to breach
        times = np.array(series.times)
        values = np.array(series.values)

        # Last value is near breach time; look back 60 seconds
        if len(times) < 2:
            return 0.0

        window_start = times[-1] - 60
        mask = times >= window_start
        if mask.sum() < 2:
            return 0.0

        window_times = times[mask]
        window_values = values[mask]

        # Slope: (last - first) / (last_time - first_time)
        if window_times[-1] == window_times[0]:
            return 0.0

        slope = (window_values[-1] - window_values[0]) / (
            window_times[-1] - window_times[0]
        )
        return float(slope)

    @staticmethod
    def co_breaching_services(alert: Alert, case: FailureCase) -> int:
        """Count how many services have metrics breaching at same time."""
        if not alert.breach_time:
            return 0

        breached = set()
        for series in case.metrics.values():
            # Find if any metric for this service breached around breach_time
            # (within 30s window for synchronization tolerance)
            for i, time in enumerate(series.times):
                if abs(time - alert.breach_time) <= 30 and series.values[i] > 0:
                    service = series.key.split(":")[0]
                    breached.add(service)

        return len(breached)

    @staticmethod
    def sli_embedding(sli: Optional[str]) -> np.ndarray:
        """One-hot encode the SLI ID."""
        slis = ["availability", "latency", "error_rate", "throughput", "consistency"]
        vec = np.zeros(len(slis), dtype=np.float32)
        if sli and sli in slis:
            vec[slis.index(sli)] = 1.0
        return vec


class TriageModel:
    """Triage classifier combining ML and LLM with calibration."""

    def __init__(
        self,
        ml_model: Optional[LogisticRegression] = None,
        scaler: Optional[StandardScaler] = None,
        isotonic: Optional[IsotonicRegression] = None,
        llm_reliability: Optional[dict[str, float]] = None,
        abstention_tau: float = 0.5,
    ):
        self.ml_model = ml_model
        self.scaler = scaler
        self.isotonic = isotonic
        self.llm_reliability = llm_reliability or {}
        self.abstention_tau = abstention_tau
        self.categories = all_categories()

    def predict(
        self,
        case: FailureCase,
        alert: Alert,
        use_llm: bool = True,
    ) -> TriageResult:
        """Classify a failure case into fault_class with optional abstention.

        Args:
            case: FailureCase with metrics, logs, traces
            alert: Synthesised alert
            use_llm: Whether to include LLM vote in ensemble

        Returns:
            TriageResult with fault_class, sli, severity, posterior, abstain
        """
        if not alert.text or alert.silent:
            return TriageResult("unknown", None, "SEV-3", 0.5, True)

        # ML prediction
        ml_posterior, ml_class = self._ml_predict(case, alert)

        # LLM prediction
        llm_posterior, llm_class = (0.0, "unknown")
        if use_llm:
            llm_result = classify_with_llm(alert.text, "triage")
            if llm_result:
                llm_class = llm_result.category
                llm_posterior = self._get_llm_posterior(llm_class)

        # Ensemble: weighted average of ML and LLM
        max_posterior = self._ensemble_posteriors(
            ml_posterior, ml_class, llm_posterior, llm_class
        )
        final_class = max(
            self.categories,
            key=lambda c: self._ensemble_probability(c, ml_class, llm_class),
        )

        # Abstention
        abstain = max_posterior < self.abstention_tau

        # Severity from category (simplified; would use rules in production)
        severity = self._severity_for_class(final_class)

        return TriageResult(
            fault_class=final_class,
            sli=alert.sli,
            severity=severity,
            posterior=max_posterior,
            abstain=abstain,
        )

    def _ml_predict(self, case: FailureCase, alert: Alert) -> tuple[float, str]:
        """ML-only prediction using KPI features (and optional isotonic calibrator)."""
        if not self.ml_model or not self.scaler:
            return (0.0, "unknown")

        sli_vec = KPIFeatures.sli_embedding(alert.sli)
        features = np.array(
            [
                [
                    KPIFeatures.breach_magnitude(alert, case),
                    float(KPIFeatures.co_breaching_services(alert, case)),
                    KPIFeatures.slope_60s(case, alert.metric_key),
                    *sli_vec,
                ]
            ],
            dtype=np.float64,
        )
        expected_n = getattr(self.scaler, "n_features_in_", features.shape[1])
        if features.shape[1] != expected_n:
            return (0.0, "unknown")

        x_scaled = self.scaler.transform(features)
        probs = self.ml_model.predict_proba(x_scaled)[0]
        best_idx = int(np.argmax(probs))
        raw_prob = float(probs[best_idx])
        pred_class = str(self.ml_model.classes_[best_idx])

        if self.isotonic is not None:
            calibrated = float(np.clip(self.isotonic.predict([raw_prob])[0], 0.0, 1.0))
            return (calibrated, pred_class)
        return (raw_prob, pred_class)

    def _get_llm_posterior(self, llm_class: str) -> float:
        """Get reliability-weighted posterior for LLM prediction."""
        reliability = self.llm_reliability.get(llm_class, 0.5)
        return reliability

    def _ensemble_probability(self, cls: str, ml_class: str, llm_class: str) -> float:
        """Compute ensemble probability for a class."""
        ml_score = 0.6 if cls == ml_class else 0.2
        llm_score = 0.4 if cls == llm_class else 0.1
        return ml_score + llm_score

    def _ensemble_posteriors(
        self,
        ml_posterior: float,
        ml_class: str,
        llm_posterior: float,
        llm_class: str,
    ) -> float:
        """Combine ML and LLM posteriors."""
        if llm_class == "unknown":
            return ml_posterior
        if ml_class == "unknown":
            return llm_posterior
        return 0.6 * ml_posterior + 0.4 * llm_posterior

    def _severity_for_class(self, fault_class: str) -> str:
        """Map fault class to severity level."""
        severity_map = {
            "cpu": "SEV-2",
            "memory": "SEV-2",
            "disk": "SEV-2",
            "socket": "SEV-2",
            "delay": "SEV-2",
            "loss": "SEV-3",
            "logic_error": "SEV-1",
            "concurrency_issue": "SEV-2",
            "api_compatibility_issue": "SEV-2",
            "performance_bottleneck": "SEV-3",
            "exception_handling_error": "SEV-1",
            "configuration_error": "SEV-2",
            "dependency_failure": "SEV-1",
        }
        return severity_map.get(fault_class, "SEV-3")

    def save(self, path: str | Path) -> None:
        """Save model to disk."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "ml_model": self.ml_model,
                "scaler": self.scaler,
                "isotonic": self.isotonic,
                "llm_reliability": self.llm_reliability,
                "abstention_tau": self.abstention_tau,
            },
            path,
        )

    @classmethod
    def load(cls, path: str | Path) -> "TriageModel":
        """Load persisted calibrated triage model and tau from disk.

        Supports both `TriageModel.save()` artifacts (`ml_model` / `abstention_tau`)
        and `tools/train_triage_model.py` artifacts (`lr` / `tau`).
        """
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(
                f"Persisted calibrated triage model not found at '{path}'. "
                "Run `python tools/train_triage_model.py` to train and persist a calibrated model and tau."
            )
        data = joblib.load(path)
        if not isinstance(data, dict):
            raise ValueError(f"Invalid triage model artifact at '{path}': expected dict, got {type(data).__name__}")

        tau = data.get("abstention_tau") if "abstention_tau" in data else data.get("tau")
        if tau is None:
            raise ValueError(
                f"Persisted triage model at '{path}' is missing calibrated threshold ('abstention_tau' or 'tau')."
            )

        ml_model = data.get("ml_model") if "ml_model" in data else data.get("lr")
        return cls(
            ml_model=ml_model,
            scaler=data.get("scaler"),
            isotonic=data.get("isotonic"),
            llm_reliability=data.get("llm_reliability") or {},
            abstention_tau=float(tau),
        )


DEFAULT_TRIAGE_MODEL_PATHS: tuple[Path, ...] = (
    Path("models/triage_multisystem.joblib"),
    Path("models/triage_model.joblib"),
)

_CACHED_TRIAGE_MODEL: Optional[TriageModel] = None


def reset_triage_model_cache() -> None:
    """Clear the lazily loaded triage model cache (for tests)."""
    global _CACHED_TRIAGE_MODEL
    _CACHED_TRIAGE_MODEL = None


def get_triage_model(model_path: str | Path | None = None) -> TriageModel:
    """Lazily load the persisted calibrated triage model and tau on demand.

    Does not run at API startup so `/health` and non-triage endpoints remain
    available without the artifact. Raises FileNotFoundError when called
    without a persisted calibrated artifact, rather than silently falling back
    to an untrained model or default tau.
    """
    global _CACHED_TRIAGE_MODEL
    if model_path is None and _CACHED_TRIAGE_MODEL is not None:
        return _CACHED_TRIAGE_MODEL

    candidates = (Path(model_path),) if model_path is not None else DEFAULT_TRIAGE_MODEL_PATHS
    for candidate in candidates:
        if candidate.is_file():
            loaded = TriageModel.load(candidate)
            if model_path is None:
                _CACHED_TRIAGE_MODEL = loaded
            return loaded

    searched = ", ".join(str(p) for p in candidates)
    raise FileNotFoundError(
        f"No persisted calibrated triage model found (searched: {searched}). "
        "Run `python tools/train_triage_model.py` to train and persist a calibrated model and tau."
    )
