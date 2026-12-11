#!/usr/bin/env python3
"""Task 1.3, Tier 1, ablation 2 -- evidence-ranker graph-path boost ablation.

Question: with EvidenceRanker.boost_graph_path disabled, does the ranked
evidence pack change, and if so does it move toward or away from the
correct metric family? Tests whether the pack inherits service
mis-attribution from the alert synthesiser via the graph-path boost.

VERIFY-BEFORE-QUOTING-A-RATE requirement: boost_graph_path (pre/agents/
evidence.py) is a no-op whenever EvidenceRanker._distances_from_alert()
returns {} -- which happens whenever case.topology has 0 nodes (no
trace-derived edges) or the alert's service isn't a topology node. RE1-OB
and RE1-SS ship with zero traces.csv files (confirmed by directory scan:
0/125 and 0/125 case dirs contain traces.csv), so the boost is
architecturally inert for both regardless of any single case's alert or
evidence -- there is no case in either dataset where it could fire. Only
RE2-TT carries trace data. STEP 1 below re-derives this from the adapter
itself (not just the file scan) case-by-case, and the ablation loop that
follows only runs on the subset where an actual boost was structurally
possible for at least one evidence item -- not on "all of RE2-TT" and
never on RE1-OB/RE1-SS.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rcaground.agents.evidence import EvidenceRanker, EvidencePack, _sort_key  # noqa: E402
from pre.agents.training.featurize import PACK_FEATURE_NAMES, featurize_pack, metric_family  # noqa: E402
from rcaground.signals.alert_synth import synthesize_alert  # noqa: E402
from rcaground.signals.rcaeval import RCAEvalAdapter  # noqa: E402

RCAEVAL_DATASETS = ["RE1-OB", "RE1-SS", "RE2-TT"]

# RCAEval raw_fault_type -> the metric_family() vocabulary (cpu/memory/disk/
# socket/latency/network/other) used by pre/agents/training/featurize.py.
# cpu/mem/disk/socket line up by name; RCAEval's "delay" (injected network
# delay) and "loss" (injected packet loss) are network-layer faults that
# manifest as the "latency" and "network" families respectively.
GT_FAULT_TO_FAMILY = {
    "cpu": "cpu", "mem": "memory", "disk": "disk", "socket": "socket",
    "delay": "latency", "loss": "network",
}


def bar(title: str) -> None:
    print("=" * 96)
    print(title)
    print("=" * 96)


def rank_unboosted(ranker: EvidenceRanker) -> EvidencePack:
    """Reproduce EvidenceRanker.rank() exactly, but skip the boost_graph_path
    score multiplier -- attaches the same graph_distance metadata (so
    downstream reporting can still see hop count) without applying the 10%
    score bump. Everything else (dedup order, cap at 40, token estimate) is
    identical to the production rank() path."""
    kpi_items = ranker.rank_kpis()
    span_items = ranker.rank_spans()
    log_items = ranker.rank_logs()

    all_items = kpi_items + span_items + log_items
    seen_ids = set()
    deduped = []
    for item in all_items:
        if item.id not in seen_ids:
            deduped.append(item)
            seen_ids.add(item.id)

    distances = ranker._distances_from_alert()
    with_dist = [
        replace(item, graph_distance=distances.get(item.service) if item.service else None)
        for item in deduped
    ]
    unboosted = sorted(with_dist, key=_sort_key)
    capped = unboosted[:40]
    token_estimate = sum(len(item.description.split()) for item in capped) * 2
    return EvidencePack(case_id=ranker.case.case_id, items=capped, token_estimate=token_estimate)


def main() -> None:
    bar("STEP 1 -- PER-DATASET TOPOLOGY AVAILABILITY CHECK (re-derived from the adapter, not just file scan)")
    topo_stats = {}
    for ds in RCAEVAL_DATASETS:
        adapter = RCAEvalAdapter("data/rcaeval", ds)
        n_cases = 0
        n_topo_nonempty = 0
        n_alert_in_topo = 0
        for case, gt in adapter:
            n_cases += 1
            alert = synthesize_alert(case)
            ranker = EvidenceRanker(case, alert)
            if case.topology.number_of_nodes() > 0:
                n_topo_nonempty += 1
            if ranker._distances_from_alert():
                n_alert_in_topo += 1
        topo_stats[ds] = {"n_cases": n_cases, "n_topo_nonempty": n_topo_nonempty, "n_alert_in_topo": n_alert_in_topo}
        inert = " -- ARCHITECTURALLY INERT: boost_graph_path is a no-op for every case in this dataset" if n_topo_nonempty == 0 else ""
        print(f"  {ds:8s} n_cases={n_cases:3d}  cases_with_nonempty_topology={n_topo_nonempty:3d}  "
              f"cases_with_alert_service_in_topology={n_alert_in_topo:3d}{inert}")

    bar("STEP 2 -- ABLATION: boost enabled (production) vs. disabled, per case")
    print("Restricted to RE2-TT (the only dataset with any case where the boost could structurally fire),")
    print("and within RE2-TT, the denominator below is further narrowed in STEP 3 to cases where at least")
    print("one evidence item actually sat within the 2-hop boost radius of the alert's service.\n")

    rows = []
    adapter = RCAEvalAdapter("data/rcaeval", "RE2-TT")
    for case, gt in adapter:
        alert = synthesize_alert(case)
        ranker = EvidenceRanker(case, alert)

        distances = ranker._distances_from_alert()
        alert_in_topo = bool(distances)

        kpi_items = ranker.rank_kpis()
        span_items = ranker.rank_spans()
        log_items = ranker.rank_logs()
        all_items = kpi_items + span_items + log_items
        seen_ids = set()
        deduped = []
        for item in all_items:
            if item.id not in seen_ids:
                deduped.append(item)
                seen_ids.add(item.id)
        n_boost_eligible_items = sum(
            1 for it in deduped
            if it.service and distances.get(it.service) is not None and distances[it.service] <= 2
        )
        boost_could_fire = alert_in_topo and n_boost_eligible_items > 0

        pack_boosted = ranker.boost_graph_path(deduped)[:40]
        pack_unboosted_items = rank_unboosted(ranker).items

        ids_boosted = [it.id for it in pack_boosted]
        ids_unboosted = [it.id for it in pack_unboosted_items]
        order_changed = ids_boosted != ids_unboosted

        top1_fam_boosted = metric_family(ids_boosted[0]) if ids_boosted else None
        top1_fam_unboosted = metric_family(ids_unboosted[0]) if ids_unboosted else None
        gt_family = GT_FAULT_TO_FAMILY.get(gt.raw_fault_type, "other")

        correct_boosted = top1_fam_boosted == gt_family
        correct_unboosted = top1_fam_unboosted == gt_family
        if not boost_could_fire:
            direction = "n/a (boost could not fire)"
        elif not order_changed:
            direction = "no change"
        elif correct_boosted == correct_unboosted:
            direction = "no top1-family effect (order changed below top1)"
        elif correct_unboosted and not correct_boosted:
            direction = "TOWARD (boost was hurting; disabling it fixes top1 family)"
        else:
            direction = "AWAY (boost was helping; disabling it breaks top1 family)"

        # --- does this reordering actually change any A8 model-input feature? ---
        # (pack_top1_family/ev_top1_* is only 4 of PACK_FEATURE_NAMES's 29 entries
        # -- ev_{fam}_rankrecip and ev_{fam}_topk_count are rank-position-dependent
        # beyond top-1, so "order changed but top1 didn't" does not by itself mean
        # the model saw nothing different. Check the actual feature vector.)
        pack_b = EvidencePack(case_id=case.case_id, items=pack_boosted, token_estimate=0)
        pack_u = EvidencePack(case_id=case.case_id, items=pack_unboosted_items, token_estimate=0)
        vec_b = featurize_pack(pack_b)
        vec_u = featurize_pack(pack_u)
        changed_feature_names = [
            name for name, vb, vu in zip(PACK_FEATURE_NAMES, vec_b, vec_u) if vb != vu
        ]

        rows.append({
            "case_id": case.case_id, "raw_fault": gt.raw_fault_type, "gt_family": gt_family,
            "alert_service": alert.service, "alert_in_topo": alert_in_topo,
            "n_boost_eligible_items": n_boost_eligible_items, "boost_could_fire": boost_could_fire,
            "order_changed": order_changed,
            "top1_fam_boosted": top1_fam_boosted, "top1_fam_unboosted": top1_fam_unboosted,
            "direction": direction,
            "changed_feature_names": changed_feature_names,
        })

    bar("PER-CASE CHANGE TABLE (RE2-TT, n=90)")
    hdr = f"{'case_id':38s} {'raw_fault':8s} {'gt_fam':8s} {'alert_svc':22s} {'in_topo':7s} {'elig':4s} {'fire':5s} {'chg':3s} {'top1_boost':10s} {'top1_noboost':12s} {'A8_feats_changed':17s} direction"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        feats = ",".join(r["changed_feature_names"]) if r["changed_feature_names"] else "-"
        print(f"{r['case_id']:38s} {r['raw_fault']:8s} {r['gt_family']:8s} {str(r['alert_service']):22s} "
              f"{str(r['alert_in_topo']):7s} {r['n_boost_eligible_items']:4d} {str(r['boost_could_fire']):5s} "
              f"{str(r['order_changed']):3s} {str(r['top1_fam_boosted']):10s} {str(r['top1_fam_unboosted']):12s} {feats:17s} {r['direction']}")

    bar("STEP 3 -- RATES (correct denominator: cases where the boost could structurally fire)")
    n_total = len(rows)
    could_fire = [r for r in rows if r["boost_could_fire"]]
    n_could_fire = len(could_fire)
    changed_among_could_fire = [r for r in could_fire if r["order_changed"]]
    n_changed_correct_denom = len(changed_among_could_fire)

    changed_all = [r for r in rows if r["order_changed"]]
    n_changed_naive = len(changed_all)

    print(f"RE2-TT total cases: n={n_total}")
    print(f"cases where the boost could structurally fire (alert service in topology AND >=1 item within 2 hops): "
          f"n={n_could_fire}")
    print(f"  raw count of changed rankings among those:  {n_changed_correct_denom} / {n_could_fire}")
    print(f"  RATE (correct denominator):                 {n_changed_correct_denom / n_could_fire:.4f}"
          if n_could_fire else "  RATE (correct denominator): undefined (n_could_fire=0)")
    print(f"\n  for contrast, the naive (WRONG) denominator -- all RE2-TT cases regardless of eligibility: "
          f"{n_changed_naive} / {n_total} = {n_changed_naive / n_total:.4f}")
    print(f"  (naive denominator includes {n_total - n_could_fire} structurally-ineligible cases where the")
    print(f"   boost could not have changed anything -- reporting the rate against it would understate the")
    print(f"   true effect size on cases where the mechanism was actually live.)")
    print(f"\ncases where the boost could NOT fire, so no change is architecturally possible: "
          f"n={n_total - n_could_fire}  (all show order_changed=False, verified below)")
    assert all(not r["order_changed"] for r in rows if not r["boost_could_fire"]), (
        "a case reported boost_could_fire=False but its ranking changed anyway -- eligibility check is wrong"
    )
    print("  verified: no ineligible case shows a ranking change (assertion passed)")

    bar("STEP 4 -- DIRECTIONAL BREAKDOWN (among cases where the boost could fire)")
    from collections import Counter
    dir_counts = Counter(r["direction"] for r in could_fire)
    for d, c in sorted(dir_counts.items(), key=lambda kv: -kv[1]):
        print(f"  {c:3d}  {d}")

    bar("STEP 5 -- DOES THIS REACH THE A7 TRIAGE MODEL'S A8 FEATURES? "
        "(not just pack_top1_family/ev_top1_*)")
    print("A7's PACK_FEATURE_NAMES (pre/agents/training/featurize.py) is 29 features, of which only")
    print("7 are ev_top1_<family> (one-hot on the #1 item's family). The other 22 --")
    print("ev_<family>_maxz (7), ev_<family>_rankrecip (7), ev_<family>_topk_count (7), ev_item_count (1) --")
    print("are not top-1-only: maxz is rank-independent (max |z| in that family, any position);")
    print("rankrecip = 1/best_rank of that family's earliest KPI item; topk_count = count of that")
    print("family's KPI items ranked <=10. A reorder that leaves top1 unchanged can still move a family's")
    print("best_rank across the rank<=10 boundary, or across another family's best_rank, changing both.\n")

    n_order_changed = sum(1 for r in could_fire if r["order_changed"])
    n_a8_feats_changed = sum(1 for r in could_fire if r["order_changed"] and r["changed_feature_names"])
    n_order_changed_no_a8_effect = n_order_changed - n_a8_feats_changed
    print(f"cases where order_changed=True (n={n_order_changed}):")
    print(f"  order changed AND >=1 A8 model-input feature actually differs:  {n_a8_feats_changed}")
    print(f"  order changed but ALL 29 A8 features are bit-identical:         {n_order_changed_no_a8_effect}")

    if n_a8_feats_changed:
        print(f"\nof the {n_a8_feats_changed} case(s) where an A8 feature changed, which features and how often:")
        feat_hit_counts = Counter()
        for r in could_fire:
            for f in r["changed_feature_names"]:
                feat_hit_counts[f] += 1
        for f, c in sorted(feat_hit_counts.items(), key=lambda kv: -kv[1]):
            print(f"  {c:3d}  {f}")
        print("\nCONCLUSION: the 'no leak' claim from the top1-only view does NOT hold as stated -- the boost")
        print("does reach the triage model's actual A8 input vector in the case(s) above, via rankrecip/")
        print("topk_count, not just via ev_top1_*. The finding needs the qualification above, not the clean")
        print("'cannot leak at all' framing.")
    else:
        print("\nCONCLUSION: in every eligible case, all 29 A8 features (including rankrecip/topk_count, not")
        print("just ev_top1_*) are bit-identical with and without the boost, despite order_changed=True in")
        print(f"{n_order_changed}/{n_could_fire} of them. The reordering the boost causes here happens entirely below")
        print("rank 10 and/or within a single family's existing best-rank position, so it never crosses a")
        print("boundary either feature actually reads. The 'this boost cannot leak into A7 triage' finding")
        print("holds on THIS run's data -- not because the model is top-1-only (it is not: rankrecip and")
        print("topk_count are rank-position features), but because no observed reorder happened to cross a")
        print("position boundary those features are sensitive to. This is an empirical result on n="
              f"{n_could_fire} eligible cases, not an architectural guarantee -- a case with a larger reorder")
        print("could still move rankrecip/topk_count; none did here.")

    bar("DONE")


if __name__ == "__main__":
    main()
