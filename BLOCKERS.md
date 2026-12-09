# Implementation Blockers & Open Items

## Status Overview

### A7 (Calibrated Triage Agent) — TRAINING PIPELINE SHIPPED; LIVE RUNTIME WIRING OPEN

**Status**: Training, isotonic calibration, and nested-CV threshold selection are implemented in `pre/agents/training/train_triage.py`, `tools/train_triage_model.py`, and `bench/experiments/nested_cv_threshold.py` (reports in `docs/a7_multisystem_training_report.md`). However, the runtime class `pre/agents/triage.py` still defaults to an untuned `abstention_tau = 0.65` and a placeholder `_ml_predict()` when no fitted model artifact is loaded.

**What remains**:
1. Load persisted calibrated triage artifacts cleanly in `pre/agents/triage.py` (or fail explicitly if unloaded).
2. Wire LLM reliability weights from validation runs into the runtime ensemble.

---

### A9 (Faithfulness Checker) — RESOLVED IN `bench/faithfulness.py`

**Status**: Implemented and tested (`tests/test_faithfulness.py`). Both stage-2 judge backends are live in `bench/faithfulness.py`:
- **Primary chat-model judge**: `ollama:qwen3.8:27b` (family-separated from the `llama3.1` RCA generator) with truncation detection and 3x-budget retry.
- **NLI cross-encoder comparison backend**: `cross-encoder/nli-deberta-v3-base` via `sentence-transformers==3.0.1` (pinned in `requirements.txt`).
- Canonical study outputs are committed under `docs/faithfulness/` (RE1-OB) and `docs/faithfulness_task1.4/` (RE2-TT) and tracked in `manifest.sha256`.

**Remaining item**: Human-rating consensus study (`docs/human_rating_rubric.md`, `bench/build_rating_harness.py`) is still pending human ratings (74 combined production claims vs. N=88 pre-registration target).

---

### A11 (Orchestrator) — LIVE CALLS NEVER TESTED

**Issue**: LLM client and orchestrator are scaffolded with working test coverage, but the end-to-end pipeline has never been run.

**What exists**:
- `pre/llm/client.py` with HTTP calls to Ollama and vLLM
- Disk cache layer (works, tested)
- `pre/agents/orchestrator.py` with step execution
- No-live-calls mode for replaying from cache (works)

**What's missing**:
1. **Live call validation**:
   - No Ollama or vLLM instance was brought up to test HTTP handshake
   - Field names assumed: `eval_count` (Ollama), `completion_tokens` (vLLM) — unverified
   - Token counting logic never validated against real responses

2. **End-to-end pipeline**:
   - No actual pipeline steps wired together (alert → triage → RCA → evidence → actions)
   - Orchestrator tested with mock steps only
   - Never run full flow on a real FailureCase fixture

3. **Reproducibility claim**:
   - Cache reproducibility: verified (identical cache hits work)
   - Pipeline reproducibility: unverified (no two full runs compared)

**Current state**:
- `_call_ollama()` and `_call_vllm()` have real HTTP code but no live testing
- `Orchestrator.run()` works with mock steps, never with real steps
- vllm SDK not in requirements (just commented as "needs validation")

**To fix**:
1. Spin up Ollama or vLLM instance
2. Call it from LLM client, verify response field names
3. Wire together all pipeline steps (synthesize alert → triage → RCA → evidence → actions)
4. Run full pipeline on RCAEval fixture once with live calls
5. Run same fixture again in no-live-calls mode
6. Diff ledgers to verify reproducibility

**Blocking**: Phase 3 cannot deploy the orchestrator for production until live calls are validated.

---

## Paper Write-Up: V-B/VI-B Need Reframing Around Task 1.2 (tracked 2026-09-15, not yet drafted)

**Issue**: V-B and VI-B (sections not in this repo — manuscript lives elsewhere) report the
in-sample threshold result from `tools/train_triage_model.py`: validation ECE 0.000,
precision 0.867. That number is leak-inflated — the isotonic calibrator and the tau sweep
both see the same validation split. Task 1.2's nested-CV rerun
(`bench/experiments/nested_cv_threshold.py`, commit `b85ada7f`, tracked in `manifest.sha256`)
establishes the honest out-of-sample numbers.

**What changes**:
- **V-B**: replace the in-sample result with the OOF operating point —
  tau\*=0.7418, precision=0.8684, recall=0.1213, coverage=13.97%. Flag explicitly that
  0.8684 lands close to the old 0.867 by coincidence — precision looks stable but
  recall/coverage did not; don't let the similar number imply nothing changed.
- **VI-B**: the current discussion likely reads as "precision holds near target." Needs to
  state instead: the one-time test-split check of this operating point produced 1/2
  correct (Wilson 95% CI [0.0945, 0.9055] — not statistically meaningful at n=2), so the
  0.95 target precision claim is neither confirmed nor refuted at deployment scale, and
  usable coverage tops out around 14%. This is Sprint 1's headline negative result, not a
  footnote.

**Status**: recommendation only, not yet written into the manuscript. Don't let this get
buried under Sprint 1 momentum the way the RQ-numbering item nearly did.

---

## Summary

- **A6 (Dependency Graph)**: Complete, tested
- **A8 (Evidence Agent)**: Complete, tested
- **A9 (Faithfulness Checker)**: Complete, tested (`bench/faithfulness.py`; human rating collection pending)
- **A10 (Policy Verifier)**: Complete, tested
- **A7 (Triage)**: Training & nested-CV complete; runtime model loading in `pre/agents/triage.py` still open
- **A11 (Orchestrator)**: Scaffolded & unit-tested; live end-to-end pipeline + vLLM validation still open
- **Live Verification Stubs**: `pre/verification.py` and `pre/monitor.py` still raise `NotImplementedError` until a real metrics client is wired (see `DESIGN.md`)
