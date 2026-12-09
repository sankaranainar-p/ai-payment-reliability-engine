# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.0.0] - 2026-12-09

First tagged release combining the hardened FastAPI incident service, deterministic evaluation harness, and integrity-verified study artefacts.

### Added
- Packaging and reproducibility tooling: `pyproject.toml` (with `[bench]`, `[nli]`, `[dev]` extras), `requirements-api.txt` for lightweight Render deploys, `Makefile`, and `scripts/verify_manifest.py`.
- Deterministic live metrics client (`pre/telemetry/metrics_client.py` — `PrometheusMetricsClient` + `UnconfiguredMetricsClient`) wired into `pre/verification.py` and `pre/monitor.py`.
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) with 5 required checks (`lint`, `typecheck`, `manifest`, `test` + offline smoke benchmark, `frontend` lint/test/build), `.github/dependabot.yml`, and `.githooks/commit-msg`.
- Standard repository documentation: `README.md`, `LICENSE` (Apache-2.0), `SECURITY.md`, `CONTRIBUTING.md`, `CITATION.cff`, `CHANGELOG.md`, and `.mailmap`.
- API integration test suite (`tests/test_api_integration.py`) and frontend ESLint/Vitest setup (`frontend/eslint.config.js`, `frontend/src/App.test.jsx`).
- Task 1.2 nested-CV threshold selection (`bench/experiments/nested_cv_threshold.py`), Task 1.3 LOSO triage ablations (`bench/experiments/loso_task1.3*.py`, `bench/experiments/ablation_task1.3_tier1_2_graph_boost.py`), and Task 1.4 RE2-TT faithfulness expansion study (`docs/faithfulness_task1.4/`), tracked in `manifest.sha256`.
- Per-call cost and latency logging across chat judge, NLI judge, and triage inference, plus 3x-budget retry on empty truncated reasoning-model replies in `pre/agents/rca.py`.

### Changed
- Organized frozen experiment scripts and raw outputs under `bench/experiments/` and documented the two-track architecture boundary (Live Incident Service vs. Research & Evaluation Core) in `DESIGN.md`, `pre/rca.py`, and `pre/agents/rca.py`.
- Hardened `pre/auth.py` with constant-time `hmac.compare_digest` and `AUTH_REQUIRED` fail-closed mode, and replaced wildcard CORS in `pre/main.py` with env-configurable `CORS_ORIGINS`.
- Implemented real `git rev-parse` metadata in `pre/audit/manifest.py` and fitted scaler/model/calibrator inference in `pre/agents/triage.py`.
- Converted `manifest.sha256` to repo-relative paths and reconciled all 22 artefact hashes.
- Added Vite `manualChunks` splitting in `frontend/vite.config.js` to eliminate `>500 kB` bundle warnings.
- Untracked `frontend/node_modules/` and removed the empty root `package-lock.json`.

### Fixed
- Restored `fastapi`, `aiosqlite`, `python-dotenv`, and `pytest-asyncio` in `requirements.txt`.
- Updated `tests/test_no_random_in_loop.py` to scan `pre/signals/`, `pre/telemetry/`, `pre/verification.py`, and `pre/monitor.py` (and `pre/verify/` when present).

### Known limits
- Live verification reports `status="unverified"` (`simulated=False`) when `PROM_URL` / `A13_VERIFY_SLI` is unset, rather than fabricating `"resolved"`.
- No completed online evaluation run yet satisfies `PROTOCOL.md` stopping rules for RQ4/RQ5.
