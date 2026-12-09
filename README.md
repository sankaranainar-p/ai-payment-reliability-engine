# AI Payment Reliability Engine

[![CI](https://github.com/sankaranainar-p/ai-payment-reliability-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/sankaranainar-p/ai-payment-reliability-engine/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](pyproject.toml)

Real-time payment incident classification, root cause analysis (RCA), automated remediation, and reproducible evaluation harness. Combines a deterministic scikit-learn ML classifier with optional LLM enrichment (Groq in cloud deployments, Ollama locally) and a benchmark suite built around [RCAEval](https://zenodo.org/records/14590730) and OpenRCA telemetry.

## Purpose

Payment services require fast, auditable triage and root cause localization when SLIs degrade. This repository provides:

1. **Incident API & 5-Layer Agent Loop (`pre/`)** — Ingests alerts, classifies incidents into a shared fault taxonomy ([`data/taxonomy.yaml`](data/taxonomy.yaml)), generates structured RCAs with graceful fallbacks, dispatches category-specific remediation handlers, verifies recovery, and logs events to SQLite and an SSE stream.
2. **Benchmark & Faithfulness Harness (`bench/`, `pre/signals/`)** — Normalizes RCAEval (RE1/RE2) and OpenRCA Bank telemetry into a common `FailureCase` / `GroundTruth` model, synthesizes deterministic alerts, evaluates baselines (B1–B5) and calibrated triage models, and audits RCA claim faithfulness using a two-stage verification pipeline (see [PROTOCOL.md](PROTOCOL.md)).
3. **Web Dashboard (`frontend/`)** — React + Vite + Tailwind UI for viewing incidents, stats, live agent logs, and manual alert classification.

## Architecture

### Live Incident Pipeline

```text
Alert ingested (POST /trigger or background monitor)
      │
      ▼
┌─────────────────┐
│  ML Classifier  │  scikit-learn TF-IDF + LinearSVC (always runs)
│  (always runs)  │  → fault_class, severity, confidence
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  LLM Classifier │  Groq (cloud) or Ollama (local) — optional enrichment
│  (if available) │  → structured JSON classification
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│    Ensemble     │  Merges ML + LLM results; LLM wins on confidence ties
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  RCA Generator  │  LLM → template → default fallback chain
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Remediation   │  Category-specific handler + Slack/PagerDuty dispatch
│  & Verification │  Prometheus SLI check via pre/telemetry/metrics_client
└────────┬────────┘
         │
         ▼
  SQLite + SSE Agent Log
```

### LLM Provider Priority

Both `pre/classifier/llm.py` and `pre/rca.py` select providers in order:

1. **Groq (cloud)** — when `GROQ_API_KEY` is set (default model: `llama3-8b-8192`).
2. **Ollama (local)** — when `OLLAMA_BASE_URL` is set (default: `http://localhost:11434`, model: `llama3.1`).
3. **ML-only / template fallback** — when neither is configured or reachable.

### Repository Layout

- `pre/` — Two clearly separated tracks sharing `data/taxonomy.yaml`: live service (`pre/main.py`, `pre/api/`, `pre/auth.py`, `pre/agent_loop.py`, `pre/classifier/`, `pre/rca.py`, `pre/telemetry/`, `pre/remediation/`) and research/evaluation core (`pre/agents/`, `pre/signals/`, `pre/graph/`, `pre/policy/`, `pre/audit/`, `pre/llm/`).
- `bench/` — YAML-driven benchmark harness (`bench/run_benchmark.py`), metrics (`bench/metrics.py`), baselines B1–B5 (`bench/baselines/`), two-stage faithfulness checker (`bench/faithfulness.py`), and frozen paper experiment scripts (`bench/experiments/`).
- `data/` — Shared fault taxonomy (`data/taxonomy.yaml`), alert synthesis rules (`data/alert_rules.yaml`), and dataset downloaders (`data/scripts/`).
- `models/` — Persisted ML classifier artifact (`models/ml_classifier_v1.joblib`).
- `tools/` & `scripts/` — Triage training/calibration utilities and parity/delay report generators.
- `frontend/` — React + Vite dashboard.
- `tests/` — Unit, contract, fixture, and determinism tests.

## Quickstart

### Option 1 — Offline Smoke Benchmark & Verification (30s, no API keys)

Run the full quality gate and offline benchmark harness against the committed trimmed fixtures:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[bench,dev]"
make check        # lint, typecheck, verify-manifest, pytest, smoke-bench
```

Or run individual targets (`make lint`, `make typecheck`, `make verify-manifest`, `make test`, `make smoke-bench`, `make frontend`).

### Option 2 — Live Incident API & Dashboard

#### Prerequisites

- Python `3.11.16` (see [`.python-version`](.python-version))
- Node.js 20+ (only if running the frontend)

#### Backend Setup

1. Install lightweight API dependencies ([`requirements-api.txt`](requirements-api.txt)) or the full reproducibility environment ([`requirements.txt`](requirements.txt)):

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-api.txt
   ```

2. Copy [`.env.example`](.env.example) to `.env` and configure credentials:

   ```bash
   cp .env.example .env
   ```

   Key variables in `.env.example`:
   - `API_KEY` — Required for authenticated endpoints (`POST /trigger`, `GET /incidents`, `GET /agent-log`, `GET /agent-log/stream`, `GET /stats`).
   - `GROQ_API_KEY` / `GROQ_MODEL` — Cloud LLM provider (takes priority over Ollama).
   - `OLLAMA_BASE_URL` / `OLLAMA_MODEL` — Local Ollama server for development.

3. Start the FastAPI server:

   ```bash
   uvicorn pre.main:app --reload --host 0.0.0.0 --port 8000
   ```

   Available endpoints:
   - `GET /health` — Health check and incident/log counters
   - `GET /scenarios` — Sample alert payloads aligned with `data/taxonomy.yaml`
   - `POST /trigger` — Run an alert through the 5-layer agent loop *(requires `API_KEY`)*
   - `GET /incidents` — Recent persisted incidents *(requires `API_KEY`)*
   - `GET /agent-log` & `GET /agent-log/stream` — Recent events and SSE stream *(requires `API_KEY`)*
   - `GET /stats` — Aggregate incident statistics *(requires `API_KEY`)*

   > **Live verification:** When `PROM_URL` (or `A13_VERIFY_SLI`) is set, `pre/verification.py` and `pre/monitor.py` poll live Prometheus SLIs via `pre/telemetry/metrics_client.py`. Without `PROM_URL`, `POST /trigger` completes cleanly with `verification.status = "unverified"` (`simulated = false`) rather than fabricating `"resolved"`.

### Frontend Setup (Optional)

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

## Tests

Test configuration lives in [`pytest.ini`](pytest.ini) (`asyncio_mode = auto`). Run the test suite from the repository root:

```bash
pytest
```

Key test groups:
- **Determinism guard**: `tests/test_no_random_in_loop.py` enforces that no evaluation entry point uses pseudo-random draws (per [PROTOCOL.md](PROTOCOL.md)).
- **Adapter & contract tests**: `tests/contract/test_adapter_contract.py`, `tests/test_rcaeval_adapter.py`, `tests/test_openrca_adapter.py` run against trimmed fixtures in `tests/fixtures/`.
- **RCAEval parity gate**: `tests/test_b2_rcaeval_parity.py` requires a separate Python 3.12 venv with `RCAEval` and the full RE2-TT dataset and is skipped by default (see [CONVERSION.md](CONVERSION.md)).

## Committed Study Artefacts

All 22 integrity-tracked artefacts are hashed in [`manifest.sha256`](manifest.sha256) and verified in CI via `python scripts/verify_manifest.py`:

| Study / Artefact | Location |
|---|---|
| B2 RCAEval BARO parity report | [`docs/b2_rcaeval_parity_report.md`](docs/b2_rcaeval_parity_report.md), [`.csv`](docs/b2_rcaeval_parity_report.csv) |
| A7 multi-system triage training report | [`docs/a7_multisystem_training_report.md`](docs/a7_multisystem_training_report.md), [precision-vs-tau CSV](docs/a7_multisystem_precision_vs_tau.csv) |
| A9 RE1-OB canonical faithfulness study | [`docs/faithfulness/`](docs/faithfulness/) |
| Task 1.4 RE2-TT faithfulness expansion | [`docs/faithfulness_task1.4/`](docs/faithfulness_task1.4/) |
| Task 1.2 nested-CV & Task 1.3 LOSO / ablation scripts | [`bench/experiments/`](bench/experiments/) |

## Deployment

Production deployment is configured for [Render](https://render.com) in [`render.yaml`](render.yaml):

- **Build command**: `pip install -r requirements-api.txt`
- **Start command**: `uvicorn pre.main:app --host 0.0.0.0 --port $PORT`
- **Environment variables**:
  - `GROQ_MODEL`: `llama3-8b-8192` (set in `render.yaml`)
  - `GROQ_API_KEY`: set manually in the Render dashboard (`sync: false`)
  - `API_KEY`: set manually in the Render dashboard (`sync: false`)
  - `AUTH_REQUIRED`: set `true` in production to fail closed if `API_KEY` is missing
  - `CORS_ORIGINS`: comma-separated allowed origins (defaults to local Vite dev server)
  - `PROM_URL`: optional Prometheus URL for live SLI verification and monitor polling

## Documentation

- [DESIGN.md](DESIGN.md) — System architecture, provider priority, graceful fallbacks, known limitations, and module layout.
- [PROTOCOL.md](PROTOCOL.md) — Frozen evaluation protocol (RQ1–RQ5), metric definitions, faithfulness judging rules, splits, statistical tests, and stopping rules.
- [CONVERSION.md](CONVERSION.md) — Separate Python 3.12 RCAEval environment setup, dataset download/verification, and OpenRCA / alert-synthesis conversion notes.
- [BLOCKERS.md](BLOCKERS.md) — Known implementation blockers (A7, A9, A11) and manuscript reframing items.
