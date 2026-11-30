# AI Payment Reliability Engine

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
│  & Verification │  (verify layer currently stubbed; see DESIGN.md)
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

- `pre/` — FastAPI application (`pre/main.py`, `pre/api/routes.py`), 5-layer agent loop (`pre/agent_loop.py`), ML/LLM classifiers (`pre/classifier/`), RCA & triage agents (`pre/agents/`), signal adapters (`pre/signals/`), causal graph & evidence ranking (`pre/graph/`), policy verifier (`pre/policy/`), audit ledger (`pre/audit/`), and remediation dispatcher (`pre/remediation/`).
- `bench/` — YAML-driven benchmark harness (`bench/run_benchmark.py`), metrics (`bench/metrics.py`), baselines B1–B5 (`bench/baselines/`), faithfulness evaluation (`bench/faithfulness.py`, `bench/run_faithfulness_study.py`), and ablation/CV scripts.
- `data/` — Shared fault taxonomy (`data/taxonomy.yaml`), alert synthesis rules (`data/alert_rules.yaml`), and dataset downloaders (`data/scripts/`).
- `models/` — Persisted ML classifier artifact (`models/ml_classifier_v1.joblib`).
- `tools/` & `scripts/` — Triage training/calibration utilities and parity/delay report generators.
- `frontend/` — React + Vite dashboard.
- `tests/` — Unit, contract, fixture, and determinism tests.

## How to Run

### Prerequisites

- Python `3.11.16` (see [`.python-version`](.python-version))
- Node.js 18+ (only if running the frontend)

### Backend Setup

1. Create a virtual environment and install pinned dependencies from [`requirements.txt`](requirements.txt):

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   > **Note:** `pre/main.py` also uses FastAPI, `python-dotenv`, and `aiosqlite` at runtime; ensure they are installed if running the API server directly.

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

   > **Known limitation:** `pre/verification.py` and `pre/monitor.py` currently raise `NotImplementedError` rather than simulating outcomes. Background seeding/monitoring catches and logs these errors; `POST /trigger` surfaces HTTP 500 at the verification step. See [DESIGN.md](DESIGN.md) for details.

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

## Deployment

Production deployment is configured for [Render](https://render.com) in [`render.yaml`](render.yaml):

- **Build command**: `pip install -r requirements.txt`
- **Start command**: `uvicorn pre.main:app --host 0.0.0.0 --port $PORT`
- **Environment variables**:
  - `GROQ_MODEL`: `llama3-8b-8192` (set in `render.yaml`)
  - `GROQ_API_KEY`: set manually in the Render dashboard (`sync: false`)
  - `API_KEY`: set manually in the Render dashboard (`sync: false`)

## Documentation

- [DESIGN.md](DESIGN.md) — System architecture, provider priority, graceful fallbacks, known limitations, and module layout.
- [PROTOCOL.md](PROTOCOL.md) — Frozen evaluation protocol (RQ1–RQ5), metric definitions, faithfulness judging rules, splits, statistical tests, and stopping rules.
- [CONVERSION.md](CONVERSION.md) — Separate Python 3.12 RCAEval environment setup, dataset download/verification, and OpenRCA / alert-synthesis conversion notes.
- [BLOCKERS.md](BLOCKERS.md) — Known implementation blockers (A7, A9, A11) and manuscript reframing items.
