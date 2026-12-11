# Implementation Blockers & Open Items

*Audited against the current codebase.*

## Open Technical Items

### 1. A7 Calibrated Triage Artifact Not Committed (`pre/agents/triage.py`, `models/`)

- **Current state**: Training, isotonic calibration, and nested-CV threshold selection are implemented in `pre/agents/training/train_triage.py`, `tools/train_triage_model.py`, and `bench/experiments/nested_cv_threshold.py` (reports committed under `docs/a7_multisystem_*`).
- `pre/agents/triage.py` now runs real scaler/logistic-regression/isotonic inference when a fitted model is loaded, and `get_triage_model()` loads persisted `models/triage_multisystem.joblib` or `models/triage_model.joblib` — raising `FileNotFoundError` if neither is present (no silent default `tau`).
- **What is missing**: Only `models/ml_classifier_v1.joblib` (the live service TF-IDF + LinearSVC classifier) is committed under `models/`; no persisted calibrated `triage_multisystem.joblib` is shipped, and `llm_reliability` weights are not yet populated from validation runs.

### 2. A11 Orchestrator Live End-to-End Validation (`pre/agents/orchestrator.py`, `pre/llm/client.py`)

- **Current state**: `Orchestrator`, disk-cached `LLMClient` (Ollama + vLLM HTTP backends), and `Ledger` are implemented and unit-tested (`tests/test_orchestrator.py`, `tests/test_llm_client.py`).
- **What is missing**:
  - Live vLLM handshake and token-count field validation have not been run against a live vLLM server (`vllm` remains commented out in `requirements.txt`).
  - Full live end-to-end replay (alert → triage → RCA → evidence → propose → policy verify) has not been executed and ledger-diffed in cache-replay mode.

### 3. Online Evaluation Runs & A13 Testbed Executor (`pre/execute/flagd.py`, `PROTOCOL.md` RQ4/RQ5)

- **Current state**:
  - Live verification in `pre/verification.py` and `pre/monitor.py` is wired to `pre/telemetry/metrics_client.py` (`PrometheusMetricsClient` when `PROM_URL` is set; `UnconfiguredMetricsClient` returning `status="unverified"` when unset).
  - `pre/execute/flagd.py` references `pre.execute._kubectl` and `pre.execute.{ExecutionResult, ExecutorError, _now}`, which are not committed in this repository, and `pre.verify.kpi_verifier` (used when `A13_VERIFY_SLI` is set) is not committed in this repository.
- **What is missing**: No completed online evaluation run yet satisfies `PROTOCOL.md` stopping rules for RQ4/RQ5.

### 4. A9 Human-Rating Collection (`docs/human_rating_rubric.md`, `rcaground.bench.build_rating_harness`)

- **Current state**: Both stage-2 faithfulness judges are implemented and tested (chat-model judge `ollama:qwen3.8:27b` + NLI comparison judge `cross-encoder/nli-deberta-v3-base`), with canonical studies committed in `docs/faithfulness/` (RE1-OB) and `docs/faithfulness_task1.4/` (RE2-TT).
- **What is missing**: Human ratings have not yet been collected to compute Cohen's κ against the chat judge (74 combined production claims vs. N=88 pre-registration target).

---

## Paper Write-Up: V-B/VI-B Need Reframing Around Task 1.2

- **Issue**: V-B and VI-B (manuscript lives outside this repo) report the in-sample threshold result from `tools/train_triage_model.py` (validation ECE 0.000, precision 0.867), which is leak-inflated because the isotonic calibrator and tau sweep share the validation split. Task 1.2's nested-CV rerun (`bench/experiments/nested_cv_threshold.py`, tracked in `manifest.sha256`) establishes the out-of-sample numbers.
- **Required manuscript updates**:
  - **V-B**: Replace the in-sample result with the OOF operating point: `tau* = 0.7418`, precision `0.8684`, recall `0.1213`, coverage `13.97%` (explicitly noting that `0.8684` landing near `0.867` is coincidence while recall/coverage dropped).
  - **VI-B**: State that the one-time test-split check produced `1/2` correct (Wilson 95% CI `[0.0945, 0.9055]`), so the `0.95` target precision claim is neither confirmed nor refuted at deployment scale and usable coverage tops out near `14%`.

---

## Summary

| Component | Status | Notes |
|---|---|---|
| **A6 Dependency Graph** | Complete | Migrated to `rcaground.graph.*`, unit-tested |
| **A8 Evidence Agent** | Complete | Migrated to `rcaground.agents.evidence`, unit-tested |
| **A9 Faithfulness Checker** | Complete (automated) | Migrated to `rcaground.bench.faithfulness`; human-rating collection still open |
| **A10 Policy Verifier** | Complete | `pre/policy/action_catalog.py` & `pre/policy/verifier.py`, unit-tested |
| **Live API & Telemetry Client** | Complete | `pre/telemetry/metrics_client.py` (Prometheus + safe `unverified` fallback), constant-time auth, configurable CORS |
| **A7 Calibrated Triage** | Partial | Training & nested-CV complete; `get_triage_model()` requires persisted artifact (`models/triage_multisystem.joblib` not committed) |
| **A11 Orchestrator & vLLM** | Partial | Unit-tested; live vLLM validation & full cache-replay ledger diff open |
| **A13 Online Testbed / RQ4–RQ5** | Open | `pre/execute/_kubectl` & `pre/verify/kpi_verifier` not committed; no protocol-compliant online run yet |
| **Paper V-B/VI-B Reframing** | Open | Manuscript sections not yet updated with Task 1.2 nested-CV findings |
