# Contributing

Thanks for looking. ai-payment-reliability-engine is pre release, and issues and discussion are the most useful contribution right now.

## Build and test

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

Frontend (optional):

```bash
cd frontend && npm install && npm run build
```

## Ground rules

- `PROTOCOL.md` and `data/taxonomy.yaml` are the evaluation contract. Changes to fault classes, SLIs, or metric definitions require updating `PROTOCOL.md` and `tests/test_taxonomy.py`.
- Keep evaluation and detection paths deterministic: do not import `random` in `pre/signals/`, `pre/verification.py`, `pre/monitor.py`, or `pre/verify/` (`tests/test_no_random_in_loop.py` enforces this in CI).
- Do not modify artefacts tracked in `manifest.sha256` without updating the manifest and documenting why.
- Tests come with every behavior change. Prefer trimmed, deterministic fixtures under `tests/fixtures/`.
- Use public data and local deterministic tools only. No employer data, names, code, prompts, or designs.
- Do not add AI co-author or attribution trailers to commits.

## Pull requests

- Keep one change per pull request.
- Reference the relevant section of `DESIGN.md`, `PROTOCOL.md`, or `BLOCKERS.md` if applicable.
- CI (`pytest`) must pass.
