# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- `README.md`, `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `CITATION.cff`, `CHANGELOG.md`, `.mailmap`, and GitHub Actions `pytest` CI workflow (`.github/workflows/ci.yml`).
- Task 1.2 nested-CV threshold selection (`bench/experiments/nested_cv_threshold.py`), Task 1.3 LOSO triage ablations (`bench/experiments/loso_task1.3*.py`, `bench/experiments/ablation_task1.3_tier1_2_graph_boost.py`), and Task 1.4 RE2-TT faithfulness expansion study (`docs/faithfulness_task1.4/`), tracked in `manifest.sha256`.
- Per-call cost and latency logging across chat judge, NLI judge, and triage inference, plus 3x-budget retry on empty truncated reasoning-model replies in `pre/agents/rca.py`.

### Changed
- Untracked `frontend/node_modules/` and removed the empty root `package-lock.json`.
- Updated `tests/test_no_random_in_loop.py` to scan `pre/signals/`, `pre/verification.py`, and `pre/monitor.py` (and `pre/verify/` when present).

### Fixed
- Restored `fastapi`, `aiosqlite`, `python-dotenv`, and `pytest-asyncio` in `requirements.txt` so CI and API startup run cleanly alongside the pinned ML reproducibility dependencies.

### Known limits
- `pre/verification.py` and `pre/monitor.py` raise `NotImplementedError` stubs instead of simulating outcomes (`POST /trigger` returns HTTP 500 at the verify step; see `DESIGN.md` and `BLOCKERS.md`).
- No completed online evaluation run yet satisfies `PROTOCOL.md` stopping rules for RQ4/RQ5.

## [1.0.0] - 2026-04-10

Initial application and evaluation harness release.

### Added
- FastAPI service (`pre/main.py`, `pre/api/routes.py`), 5-layer agent loop (`pre/agent_loop.py`), dual ML + LLM classifier (`pre/classifier/`), RCA generator (`pre/rca.py`), remediation dispatcher (`pre/remediation/`), async SQLite persistence, and API key auth.
- Shared fault taxonomy (`data/taxonomy.yaml`), evaluation protocol (`PROTOCOL.md`), and RCAEval / OpenRCA signal adapters (`pre/signals/`).
- YAML-driven benchmark harness (`bench/run_benchmark.py`), baselines B1–B5 (`bench/baselines/`), two-stage faithfulness checker (`bench/faithfulness.py`), and React/Vite dashboard (`frontend/`).
