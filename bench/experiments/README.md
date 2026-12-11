# Frozen Experiment Scripts & Outputs (`bench/experiments/`)

This directory preserves the standalone experiment scripts and raw output transcripts cited in the paper and tracked in [`manifest.sha256`](../../manifest.sha256).

## Provenance of Frozen Results

The raw `*_output.txt` transcripts in this directory are frozen and were produced at the following baseline commits before the shared evaluation core was extracted into `rcaground`:

| Experiment | Script | Frozen Output | Producing Commit(s) |
|---|---|---|---|
| Task 1.2 — Nested-CV threshold selection (`tau* = 0.7418`) | `nested_cv_threshold.py` | `nested_cv_threshold_output.txt` | `b85ada7f` (re-imported at `5a488ec`) |
| Task 1.3 — Initial two-fold LOSO (pre-normalization record) | `loso_task1.3.py` | `loso_task1.3_output.txt` | `3f5fbb6b` (re-imported at `499c9bb`) |
| Task 1.3 — Corrected LOSO with normalized raw-count features | `loso_task1.3_normalized.py` | `loso_task1.3_normalized_output.txt` | `c712fab6` (re-imported at `b54f850`) |
| Task 1.3 Tier-1 Ablation 2 — Evidence-ranker graph-path boost | `ablation_task1.3_tier1_2_graph_boost.py` | `ablation_task1.3_tier1_2_graph_boost_output.txt` | `d65b58f0` (re-imported at `300e3ea`) |

## Notes

- Imports in `loso_task1.3_normalized.py` and `ablation_task1.3_tier1_2_graph_boost.py` were updated from `pre.*` to `rcaground.*` after migrating the shared evaluation core to `rcaground>=0.1.2`.
- None of the frozen `*_output.txt` files have been altered; all SHA-256 digests are verified in CI via `python scripts/verify_manifest.py`.
