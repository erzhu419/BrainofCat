"""Complete source floors, accepted-action block search and fresh confirmation.

Only code, small frozen programs and compact summaries cross the network.
Native simulation and complete endpoints remain on node001-node006.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shlex
import sys
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE, D12_RERANK_PROFILE, D13_PROFILE, D13_RERANK_PROFILE, D13_BASELINE_PROFILE,
)
from o2o_dps.offline_route_d13_search_v1 import (
    FULL_SOURCE_IDS, baseline_manifests_v1, build_d13_source_block_panel_v1,
    diverse_finalists_v1, derive_d13_campaign_authority_v1,
)
from o2o_dps.offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d10_remote_v1 as compact
from scripts import development_offline_route_d12_remote_v1 as d12
from scripts import development_offline_route_d12_items_remote_v1 as items
from scripts import development_offline_route_d13_target_receipt_preflight_v1 as preflight

PANEL_FILENAME = "d900-d13-source-block-panel-v1.json"
SMOKE_FILENAME = "d900-d13-spent-seed-native-source-block-smoke-v1.json"
PROGRESS_FILENAME = "d900-d13-source-block-progress-v1.json"
COMPARISON_FILENAME = "d900-d13-frozen-nominee-vs-complete-source-baselines-v1.summary.json"
TARGET_RECEIPT_PREFLIGHT_FILENAME = "d900-d13-target-receipt-preflight-v1.json"
EXTRA_SOURCES = (
    "o2o_dps/offline_wave_source_fragment_program_v1.py",
    "o2o_dps/offline_route_d13_search_v1.py",
    "scripts/development_offline_route_d13_remote_v1.py",
    "scripts/development_offline_route_d13_smoke_v1.py",
    "scripts/development_offline_route_d13_target_receipt_preflight_v1.py",
    (remote.RESULTS_RELATIVE / d12.SOURCE_POOL_FILENAME).as_posix(),
)


def freeze_initial_panel_v1() -> tuple[dict[str, Any], dict[str, Any]]:
    results = ROOT / remote.RESULTS_RELATIVE
    base = d12._read(results / D6_PROFILE.authority_filename)
    pool = d12._read(results / d12.SOURCE_POOL_FILENAME)
    baselines = d12._read(results / items.PANEL_FILENAME)
    nominee = d12._read(compact._summary_path_v1(
        results / D12_RERANK_PROFILE.selection_output_filename))["selection_receipt"]["frozen_candidate"]
    retention = next(row for row in base["selection_contract"]["candidate_manifests"]
                     if row["role"] == "RETENTION")
    panel = build_d13_source_block_panel_v1(baselines, pool, nominee, retention)
    authority = derive_d13_campaign_authority_v1(base, panel, profile=D13_PROFILE)
    d12._freeze(results / PANEL_FILENAME, panel)
    d12._freeze(results / D13_PROFILE.authority_filename, authority)
    return panel, authority


def validate_smoke_v1(proof: Mapping[str, Any]) -> None:
    pairs = proof.get("zero_block_source_equivalence", ())
    if (proof.get("status") != "D13_SPENT_SEED_NATIVE_SOURCE_BLOCK_SMOKE_PASS"
        or proof.get("technical_invalid_lane_count") != 0
        or proof.get("technical_valid_lane_count") != 8
        or len(pairs) != 3
        or any(row.get("native_endpoints_equal") is not True
               or row.get("accepted_execution_sequence_equal") is not True for row in pairs)
        or proof.get("confirmed_go_block_native_gcd_verified") is not True
        or proof.get("explicit_wait_window_reserves_gcd_verified") is not True
        or proof.get("cat_native_equipped_item_preserved") is not True):
        raise ValueError("D13 requires native zero-edit equivalence and actual block/item execution")


def prepare_v1(scheduler: Any) -> dict[str, Any]:
    panel, authority = freeze_initial_panel_v1()
    items.stage_sources_v1(scheduler, D13_PROFILE, extra_source_relatives=EXTRA_SOURCES)
    proof_path = ROOT / remote.RESULTS_RELATIVE / SMOKE_FILENAME
    if proof_path.exists():
        proof = d12._read(proof_path)
    else:
        proof = items._invoke(scheduler, "scripts.development_offline_route_d13_smoke_v1",
                               "run_native_source_block_smoke_on_node_v1")
        validate_smoke_v1(proof)
        d12._freeze(proof_path, proof)
    validate_smoke_v1(proof)
    repaired_path = ROOT / remote.RESULTS_RELATIVE / TARGET_RECEIPT_PREFLIGHT_FILENAME
    if repaired_path.exists():
        repaired = d12._read(repaired_path)
    else:
        repaired = preflight.run_v1(scheduler)
        validate_target_receipt_preflight_v1(repaired)
        d12._freeze(repaired_path, repaired)
    validate_target_receipt_preflight_v1(repaired)
    return {"panel": panel, "authority": authority, "smoke": proof,
            "target_receipt_preflight": repaired}


def validate_target_receipt_preflight_v1(proof: Mapping[str, Any]) -> None:
    if (proof.get("status") != "D13_TARGET_RECEIPT_PREFLIGHT_PASS"
        or proof.get("lane_count") != D13_PROFILE.selection.lane_count
        or proof.get("technical_valid_lane_count") != D13_PROFILE.selection.lane_count
        or proof.get("technical_invalid_lane_count") != 0
        or proof.get("captured_phenotype_count") != D13_PROFILE.selection.lane_count):
        raise ValueError("D13 repair requires a complete valid 133-lane execution-phenotype shard")


def compare_frozen_sources_v1(heldout: Mapping[str, Any],
                              baseline: Mapping[str, Any]) -> dict[str, Any]:
    from o2o_dps.offline_route_d6_selection_v1 import _compare
    from o2o_dps.offline_route_mean_selection_v1 import _bootstrap_mean_support
    nominee = heldout["frozen_candidate_score"]
    control = heldout["retention_score"]
    if control["candidate_id"] != FULL_SOURCE_IDS[0]:
        raise ValueError("D13 primary reference must remain the complete corrected Cat")
    if control["paired_seed_endpoints"] != baseline["retention_score"]["paired_seed_endpoints"]:
        raise ValueError("D13 fixed source panel failed to reproduce exact complete-Cat endpoints")
    expected = {(row["simulator_seed"], row["teammate_seed"])
                for row in control["paired_seed_endpoints"]}
    if len(expected) != MEAN_SELECTION_PROTOCOL_V1["heldout_seed_pair_count"]:
        raise ValueError("D13 source comparisons require all 512 fresh confirmation pairs")
    sources = {row["candidate_id"]: row for row in baseline["candidate_summaries"]}
    if set(sources) != set(FULL_SOURCE_IDS):
        raise ValueError("D13 side panel must contain exactly three complete source controllers")
    comparisons = []
    for source_id in FULL_SOURCE_IDS:
        source = sources[source_id]
        pairs = {(row["simulator_seed"], row["teammate_seed"])
                 for row in source["paired_seed_endpoints"]}
        if pairs != expected:
            raise ValueError("D13 source and nominee confirmation pairs differ")
        all_valid = (nominee["all_seed_endpoints_technically_valid"]
                     and source["all_seed_endpoints_technically_valid"])
        comparison = _compare(nominee, source) if all_valid else {
            "feasible_vs_retention": False, "objective_gate_passed": False,
            "ineligible_reason": "TECHNICAL_INVALID_NOMINEE_OR_SOURCE_ROWS_RETAINED"}
        support = _bootstrap_mean_support(comparison, MEAN_SELECTION_PROTOCOL_V1) if all_valid else None
        beaten = bool(all_valid and comparison["feasible_vs_retention"]
                      and comparison["objective_gate_passed"] and support["gate_passed"])
        comparisons.append({"baseline_id": source_id, "baseline_beaten": beaten,
            "nominee_mean_effective_damage": nominee["mean_successor_focal_effective_damage"],
            "baseline_mean_effective_damage": source["mean_successor_focal_effective_damage"],
            "nominee_clear_count": nominee["successor_clear_count"],
            "baseline_clear_count": source["successor_clear_count"],
            "comparison": compact._compact_projection_v1(comparison),
            "paired_mean_damage_support": support})
    return {"schema": "offline_route_d13_complete_source_comparison/v1",
        "frozen_candidate_id": nominee["candidate_id"], "paired_seed_count": 512,
        "same_complete_cat_endpoints_reproduced": True, "comparisons": comparisons,
        "all_complete_source_baselines_beaten": all(row["baseline_beaten"] for row in comparisons),
        "nominee_reselection_allowed": False,
        "primary_cat_promotion_decision": heldout["promotion_decision"]}


def reduce_comparison_on_node_v1() -> dict[str, Any]:
    heldout = d12._read(Path(remote._profile_remote_path_v1(
        D13_RERANK_PROFILE, D13_RERANK_PROFILE.heldout_output_filename)))
    baseline = d12._read(Path(remote._profile_remote_path_v1(
        D13_BASELINE_PROFILE, D13_BASELINE_PROFILE.selection_output_filename)))
    result = compare_frozen_sources_v1(heldout["heldout_receipt"], baseline["selection_receipt"])
    d12._write(Path(remote.RUNTIME) / remote.RESULTS_RELATIVE / COMPARISON_FILENAME, result)
    return result


def execute_v1(scheduler: Any, *, prepare_only: bool = False) -> dict[str, Any]:
    prepared = prepare_v1(scheduler)
    print(json.dumps({"event": "D13_TARGET_RECEIPT_PREFLIGHT_COMPLETE",
                      "target_receipt_preflight": prepared["target_receipt_preflight"]},
                     ensure_ascii=False), flush=True)
    if prepare_only:
        return {"status": "D13_NATIVE_SOURCE_BLOCKS_PREPARED", "coverage": prepared["panel"]["coverage"]}
    results = ROOT / remote.RESULTS_RELATIVE
    progress = {"schema": "offline_route_d13_full_source_search/v1/progress",
        "status": "D13_SOURCE_BLOCK_SEARCH_STARTED", "completed_stages": [],
        "primary_floor": FULL_SOURCE_IDS[0], "native_lane_budget_per_node": 64,
        "training_seed_pairs": 32, "rerank_seed_pairs": 128, "confirmation_seed_pairs": 512,
        "target_receipt_repair": "EXPLICIT_UNCHANGED_TARGET_FOR_REPLACEMENT_ACTIONS",
        "target_receipt_preflight": prepared["target_receipt_preflight"],
        "old_d12_512_pairs_used_for_tuning": False}
    progress_path = results / PROGRESS_FILENAME

    def run_phase(profile: Any, authority: Mapping[str, Any], phase: str,
                  selection_sha256: str | None = None) -> dict[str, Any]:
        progress.update(active_profile_id=profile.profile_id, active_phase=phase)
        d12._write(progress_path, progress)
        print(json.dumps({"event": "D13_STAGE_STARTED", "profile_id": profile.profile_id,
                          "phase": phase}, ensure_ascii=False), flush=True)
        summary = compact._execute_remote_phase_v1(scheduler,
            remote.campaign_plans_v1(profile)[phase], resume=True,
            authority_sha256=remote._sha256_file_v1(results / profile.authority_filename),
            selection_sha256=selection_sha256, authority=authority)
        filename = profile.selection_output_filename if phase == remote.SELECTION else profile.heldout_output_filename
        d12._write(compact._summary_path_v1(results / filename), summary)
        brief = {"profile_id": profile.profile_id, "phase": phase,
            "runtime_summary": summary["runtime_summary"],
            "coordinator_phase_wall_seconds": summary["coordinator_phase_wall_seconds"]}
        if phase == remote.SELECTION and profile != D13_BASELINE_PROFILE:
            brief.update(d12._score_brief(summary))
        progress["completed_stages"].append(brief)
        d12._write(progress_path, progress)
        print(json.dumps({"event": "D13_STAGE_COMPLETE", **brief}, ensure_ascii=False), flush=True)
        return summary

    selection = run_phase(D13_PROFILE, prepared["authority"], remote.SELECTION)
    rerank_panel = diverse_finalists_v1(selection, prepared["panel"])
    base = d12._read(results / D6_PROFILE.authority_filename)
    rerank_authority = derive_d13_campaign_authority_v1(base, rerank_panel, profile=D13_RERANK_PROFILE)
    d12._freeze(results / "d900-d13-rerank-panel-v1.json", rerank_panel)
    d12._freeze(results / D13_RERANK_PROFILE.authority_filename, rerank_authority)
    items.stage_sources_v1(scheduler, D13_RERANK_PROFILE, extra_source_relatives=EXTRA_SOURCES)
    rerank = run_phase(D13_RERANK_PROFILE, rerank_authority, remote.SELECTION)
    progress["frozen_candidate_id"] = rerank["selection_receipt"]["frozen_candidate"]["candidate_id"]
    if remote._selection_retained_baseline_v1(rerank_authority, rerank, profile=D13_RERANK_PROFILE):
        progress["status"] = "D13_COMPLETE_FULL_CAT_RETAINED_NO_IMPROVEMENT"
    else:
        progress["status"] = "D13_ONE_NOMINEE_FROZEN_CONFIRMATION_STARTED"
        heldout = run_phase(D13_RERANK_PROFILE, rerank_authority, remote.HELDOUT,
                            selection_sha256=rerank["full_output_sha256"])
        progress["heldout_receipt"] = heldout["heldout_receipt"]
        fixed_panel = {"manifests": baseline_manifests_v1(d12._read(results / items.PANEL_FILENAME)),
            "coverage": {"complete_source_candidate_ids": list(FULL_SOURCE_IDS),
                         "source_baselines_cannot_change_nominee": True}}
        baseline_authority = derive_d13_campaign_authority_v1(base, fixed_panel, profile=D13_BASELINE_PROFILE)
        d12._freeze(results / D13_BASELINE_PROFILE.authority_filename, baseline_authority)
        items.stage_sources_v1(scheduler, D13_BASELINE_PROFILE, extra_source_relatives=EXTRA_SOURCES)
        progress["status"] = "D13_FIXED_COMPLETE_SOURCE_COMPARISONS_STARTED"
        run_phase(D13_BASELINE_PROFILE, baseline_authority, remote.SELECTION)
        comparison = items._invoke(scheduler, "scripts.development_offline_route_d13_remote_v1",
                                    "reduce_comparison_on_node_v1")
        d12._write(results / COMPARISON_FILENAME, comparison)
        progress.update(status="D13_FROZEN_CONFIRMATION_AND_SOURCE_COMPARISONS_COMPLETE",
                        source_comparison=comparison)
    d12._write(progress_path, progress)
    return progress


def status_on_node_v1() -> dict[str, Any]:
    stages = []
    for profile in (D13_PROFILE, D13_RERANK_PROFILE, D13_BASELINE_PROFILE):
        phases = (remote.SELECTION, remote.HELDOUT) if profile == D13_RERANK_PROFILE else (remote.SELECTION,)
        for phase in phases:
            plan = remote.campaign_plans_v1(profile)[phase]
            folder = Path(plan.remote_result_dir)
            if not folder.exists():
                continue
            logs = [path for path in sorted(folder.glob("seed-*.log")) if path.stat().st_size]
            stages.append({"profile_id": profile.profile_id, "phase": phase,
                "completed_shards": len(tuple(folder.glob("seed-*.json"))),
                "required_shards": plan.seed_count, "nonempty_seed_log_count": len(logs),
                "log_tails": [{"file": path.name, "tail": path.read_text(encoding="utf-8")[-1200:]}
                             for path in logs[:3]]})
    return {"stages": stages, "shared_filesystem_counts_not_summed_across_nodes": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    if args.freeze_only:
        panel, _authority = freeze_initial_panel_v1()
        print(json.dumps({"status": "D13_SEARCH_AUTHORITY_FROZEN", "coverage": panel["coverage"]}, ensure_ascii=False))
        return 0
    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler
    if args.status:
        code = ("import json; from scripts.development_offline_route_d13_remote_v1 "
                "import status_on_node_v1; print(json.dumps(status_on_node_v1(),ensure_ascii=False))")
        command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
                   + shlex.join([remote.REMOTE_PYTHON, "-c", code]))
        rc, stdout, stderr = scheduler.run_on(remote.NODES[0], command, timeout=60, check=False)
        if rc:
            raise RuntimeError(f"D13 status failed: {stderr[-2000:]}")
        print(stdout.strip())
        return 0
    try:
        result = execute_v1(scheduler, prepare_only=args.prepare_only)
    except Exception as error:
        progress_path = ROOT / remote.RESULTS_RELATIVE / PROGRESS_FILENAME
        if not args.prepare_only and progress_path.exists():
            progress = d12._read(progress_path)
            progress.update(status="D13_SOURCE_BLOCK_CAMPAIGN_FAILED", error=str(error))
            d12._write(progress_path, progress)
        raise
    print(json.dumps({key: result[key] for key in ("status", "frozen_candidate_id", "coverage")
                      if key in result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
