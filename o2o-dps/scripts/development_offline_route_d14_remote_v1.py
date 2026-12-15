"""Three-generation checkpoint/block search with a complete Cat floor.

Native shards and full endpoints stay on the six CPU nodes. Only code, frozen
programs and small summaries cross the network.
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
    D6_PROFILE, D13_PROFILE, D14_GENERATION_PROFILES, D14_RERANK_PROFILE,
    D14_BASELINE_PROFILE,
)
from o2o_dps.offline_route_d13_search_v1 import FULL_SOURCE_IDS, baseline_manifests_v1
from o2o_dps.offline_route_d14_search_v1 import (
    build_d14_block_panel_v1, select_d14_elites_v1, diverse_finalists_v1,
    derive_d14_campaign_authority_v1,
)
from o2o_dps.offline_route_execution_phenotype_v1 import CAPTURED
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d10_remote_v1 as compact
from scripts import development_offline_route_d12_remote_v1 as d12
from scripts import development_offline_route_d12_items_remote_v1 as items
from scripts import development_offline_route_d13_remote_v1 as d13

PROGRESS_FILENAME = "d900-d14-checkpoint-search-progress-v1.json"
SMOKE_FILENAME = "d900-d14-spent-seed-native-checkpoint-smoke-v1.json"
PREFLIGHT_FILENAME = "d900-d14-first-training-shard-preflight-v1.json"
COMPARISON_FILENAME = "d900-d14-frozen-nominee-vs-complete-source-baselines-v1.summary.json"
EXTRA_SOURCES = (*d13.EXTRA_SOURCES,
    "o2o_dps/offline_route_d14_search_v1.py",
    "scripts/development_offline_route_d14_remote_v1.py",
    "scripts/development_offline_route_d14_smoke_v1.py",
)


def panel_filename_v1(generation: int) -> str:
    return f"d900-d14-g{generation}-checkpoint-panel-v1.json"


def initial_parents_v1(results: Path) -> list[dict[str, Any]]:
    # Only old TRAINING outcomes seed the next search. Neither D13's rerank
    # nominee nor its exposed 512-pair confirmation chooses these parents.
    training = d12._read(compact._summary_path_v1(results / D13_PROFILE.selection_output_filename))
    panel = d12._read(results / d13.PANEL_FILENAME)
    return d13.diverse_finalists_v1(training, panel)["manifests"][3:]


def freeze_initial_panel_v1() -> tuple[dict[str, Any], dict[str, Any]]:
    results = ROOT / remote.RESULTS_RELATIVE
    panel = build_d14_block_panel_v1(1, initial_parents_v1(results),
        d12._read(results / d12.SOURCE_POOL_FILENAME),
        d12._read(results / items.PANEL_FILENAME))
    authority = derive_d14_campaign_authority_v1(
        d12._read(results / D6_PROFILE.authority_filename), panel,
        profile=D14_GENERATION_PROFILES[0])
    d12._freeze(results / panel_filename_v1(1), panel)
    d12._freeze(results / D14_GENERATION_PROFILES[0].authority_filename, authority)
    return panel, authority


def validate_smoke_v1(proof: Mapping[str, Any]) -> None:
    if (proof.get("status") != "D14_SPENT_SEED_NATIVE_CHECKPOINT_SMOKE_PASS"
        or proof.get("technical_valid_lane_count") != 5
        or proof.get("technical_invalid_lane_count") != 0
        or any(proof.get(key) is not True for key in (
            "cat_empty_native_endpoints_equal", "cat_empty_accepted_execution_sequence_equal",
            "midwave_activation_verified",
            "multiple_blocks_verified", "independent_log_program_verified"))):
        raise ValueError("D14 requires native checkpoint, multi-block, exact-source and independent-log execution")


def first_shard_receipt_on_node_v1(authority_sha256: str) -> dict[str, Any]:
    profile = D14_GENERATION_PROFILES[0]
    plan = remote.campaign_plans_v1(profile)[remote.SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    path = Path(remote._profile_remote_path_v1(profile, profile.authority_filename))
    if remote._sha256_file_v1(path) != authority_sha256:
        raise ValueError("D14 first shard authority differs from staged authority")
    authority = remote.load_campaign_authority_v1(path, profile=profile)
    identity = remote._expected_shard_identity_v1(plan, spec,
        authority_sha256=authority_sha256, selection_receipt_sha256=None, authority=authority)
    shard = d12._read(Path(remote._seed_result_path(plan, spec)))
    rows = remote._validated_shard_rows_v1(plan, (spec,), {spec.job_id: shard},
        expected_identities={spec.job_id: identity}, authority=authority, selection_output=None)
    valid = sum(row["technical_valid"] is True for row in rows)
    captured = sum(row["successor_execution_phenotype"]["status"] == CAPTURED for row in rows)
    return {"status": "D14_FIRST_TRAINING_SHARD_PREFLIGHT_PASS",
        "campaign_profile_id": profile.profile_id,
        "campaign_authority_sha256": authority_sha256,
        "executed_seed_pair": identity["executed_seed_pair"],
        "lane_count": len(rows), "technical_valid_lane_count": valid,
        "technical_invalid_lane_count": len(rows) - valid,
        "captured_phenotype_count": captured, "training_shard_reused": True,
        "endpoint_details_returned_to_coordinator": False}


def validate_first_shard_v1(proof: Mapping[str, Any], authority_sha256: str) -> None:
    profile = D14_GENERATION_PROFILES[0]
    spec = remote.build_seed_shard_specs_v1(remote.campaign_plans_v1(profile)[remote.SELECTION])[0]
    expected = {"status": "D14_FIRST_TRAINING_SHARD_PREFLIGHT_PASS",
        "campaign_profile_id": profile.profile_id,
        "campaign_authority_sha256": authority_sha256,
        "executed_seed_pair": {"simulator_seed": spec.simulator_seed, "teammate_seed": spec.teammate_seed},
        "lane_count": 131, "technical_valid_lane_count": 131,
        "technical_invalid_lane_count": 0, "captured_phenotype_count": 131,
        "training_shard_reused": True, "endpoint_details_returned_to_coordinator": False}
    if any(proof.get(key) != value for key, value in expected.items()):
        raise ValueError("D14 first training shard requires 131 valid captured lanes under the frozen authority")


def preflight_v1(scheduler: Any) -> dict[str, Any]:
    profile = D14_GENERATION_PROFILES[0]
    plan = remote.campaign_plans_v1(profile)[remote.SELECTION]
    spec = remote.build_seed_shard_specs_v1(plan)[0]
    path = remote._profile_local_path_v1(profile, profile.authority_filename)
    authority = remote.load_campaign_authority_v1(path, profile=profile)
    digest = remote._sha256_file_v1(path)
    identity = remote._expected_shard_identity_v1(plan, spec, authority_sha256=digest,
        selection_receipt_sha256=None, authority=authority)
    remote._prepare_remote_dir_v1(scheduler, plan, resume=True)
    remote._resume_preflight_v1(scheduler, plan, (spec,), {spec.job_id: identity})
    remote._run_node_batch_v1(scheduler, plan, spec.node, (spec,),
        authority_sha256=digest, selection_receipt_sha256=None)
    code = ("import json,sys; from scripts.development_offline_route_d14_remote_v1 "
            "import first_shard_receipt_on_node_v1; "
            "print(json.dumps(first_shard_receipt_on_node_v1(sys.argv[1])))")
    command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
               + shlex.join([remote.REMOTE_PYTHON, "-c", code, digest]))
    rc, stdout, stderr = remote._run_control_command_v1(scheduler, spec.node, command, timeout=180)
    if rc:
        raise RuntimeError(f"D14 first shard receipt failed: {stderr[-2500:] or stdout[-2500:]}")
    proof = json.loads(stdout)
    validate_first_shard_v1(proof, digest)
    return proof


def prepare_v1(scheduler: Any) -> dict[str, Any]:
    panel, authority = freeze_initial_panel_v1()
    profile = D14_GENERATION_PROFILES[0]
    items.stage_sources_v1(scheduler, profile, extra_source_relatives=EXTRA_SOURCES)
    results = ROOT / remote.RESULTS_RELATIVE
    smoke_path = results / SMOKE_FILENAME
    proof = d12._read(smoke_path) if smoke_path.exists() else items._invoke(scheduler,
        "scripts.development_offline_route_d14_smoke_v1", "run_native_checkpoint_smoke_on_node_v1")
    validate_smoke_v1(proof)
    d12._freeze(smoke_path, proof)
    preflight_path = results / PREFLIGHT_FILENAME
    shard = d12._read(preflight_path) if preflight_path.exists() else preflight_v1(scheduler)
    validate_first_shard_v1(shard, remote._sha256_file_v1(results / profile.authority_filename))
    d12._freeze(preflight_path, shard)
    return {"panel": panel, "authority": authority, "smoke": proof, "preflight": shard}


def reduce_comparison_on_node_v1() -> dict[str, Any]:
    heldout = d12._read(Path(remote._profile_remote_path_v1(
        D14_RERANK_PROFILE, D14_RERANK_PROFILE.heldout_output_filename)))
    baseline = d12._read(Path(remote._profile_remote_path_v1(
        D14_BASELINE_PROFILE, D14_BASELINE_PROFILE.selection_output_filename)))
    result = d13.compare_frozen_sources_v1(heldout["heldout_receipt"], baseline["selection_receipt"])
    result["schema"] = "offline_route_d14_complete_source_comparison/v1"
    d12._write(Path(remote.RUNTIME) / remote.RESULTS_RELATIVE / COMPARISON_FILENAME, result)
    return result


def execute_v1(scheduler: Any, *, prepare_only: bool = False) -> dict[str, Any]:
    prepared = prepare_v1(scheduler)
    if prepare_only:
        return {"status": "D14_NATIVE_CHECKPOINT_SEARCH_PREPARED",
            "valid_preflight_lanes": prepared["preflight"]["technical_valid_lane_count"]}
    results = ROOT / remote.RESULTS_RELATIVE
    progress_path = results / PROGRESS_FILENAME
    progress = {"schema": "offline_route_d14_checkpoint_search/v1/progress",
        "status": "D14_MULTIGENERATION_TRAINING_STARTED", "completed_stages": [],
        "primary_floor": FULL_SOURCE_IDS[0], "native_lane_budget_per_node": 64,
        "training_seed_pairs": 64, "training_generations": 3,
        "rerank_seed_pairs": 256, "confirmation_seed_pairs": 512,
        "earlier_confirmation_pairs_used_for_tuning": False,
        "source_burst_configuration_unchanged": True}
    base = d12._read(results / D6_PROFILE.authority_filename)
    pool = d12._read(results / d12.SOURCE_POOL_FILENAME)
    baselines = d12._read(results / items.PANEL_FILENAME)

    def run_phase(profile: Any, authority: Mapping[str, Any], phase: str,
                  selection_sha256: str | None = None) -> dict[str, Any]:
        progress.update(active_profile_id=profile.profile_id, active_phase=phase)
        d12._write(progress_path, progress)
        print(json.dumps({"event": "D14_STAGE_STARTED", "profile_id": profile.profile_id,
                          "phase": phase}), flush=True)
        summary = compact._execute_remote_phase_v1(scheduler,
            remote.campaign_plans_v1(profile)[phase], resume=True,
            authority_sha256=remote._sha256_file_v1(results / profile.authority_filename),
            selection_sha256=selection_sha256, authority=authority)
        name = profile.selection_output_filename if phase == remote.SELECTION else profile.heldout_output_filename
        d12._write(compact._summary_path_v1(results / name), summary)
        runtime = summary["runtime_summary"]
        brief = {"profile_id": profile.profile_id, "phase": phase,
            "seed_shard_count": runtime["seed_shard_count"],
            "technical_valid_lane_count": runtime["technical_valid_lane_count"],
            "technical_invalid_lane_count": runtime["technical_invalid_lane_count"],
            "coordinator_phase_wall_seconds": summary["coordinator_phase_wall_seconds"]}
        if phase == remote.SELECTION and profile != D14_BASELINE_PROFILE:
            brief.update(d12._score_brief(summary))
            brief["runtime_equivalence_group_count"] = summary["runtime_equivalence_groups"]["runtime_equivalence_group_count"]
        progress["completed_stages"].append(brief)
        d12._write(progress_path, progress)
        print(json.dumps({"event": "D14_STAGE_COMPLETE", **brief}), flush=True)
        return summary

    panel, authority = prepared["panel"], prepared["authority"]
    for generation, profile in enumerate(D14_GENERATION_PROFILES, start=1):
        if generation > 1:
            panel = build_d14_block_panel_v1(generation, parents, pool, baselines)
            authority = derive_d14_campaign_authority_v1(base, panel, profile=profile)
            d12._freeze(results / panel_filename_v1(generation), panel)
            d12._freeze(results / profile.authority_filename, authority)
            items.stage_sources_v1(scheduler, profile, extra_source_relatives=EXTRA_SOURCES)
        selection = run_phase(profile, authority, remote.SELECTION)
        parents = select_d14_elites_v1(selection, panel)["parent_manifests"]
    # The last panel contains exact elites retained from earlier generations.
    # Its native groups are computed on the same shared 64 training pairs.
    rerank_panel = diverse_finalists_v1(selection, panel)
    authority = derive_d14_campaign_authority_v1(base, rerank_panel, profile=D14_RERANK_PROFILE)
    d12._freeze(results / "d900-d14-rerank-panel-v1.json", rerank_panel)
    d12._freeze(results / D14_RERANK_PROFILE.authority_filename, authority)
    items.stage_sources_v1(scheduler, D14_RERANK_PROFILE, extra_source_relatives=EXTRA_SOURCES)
    rerank = run_phase(D14_RERANK_PROFILE, authority, remote.SELECTION)
    progress["frozen_candidate_id"] = rerank["selection_receipt"]["frozen_candidate"]["candidate_id"]
    if remote._selection_retained_baseline_v1(authority, rerank, profile=D14_RERANK_PROFILE):
        progress["status"] = "D14_COMPLETE_FULL_CAT_RETAINED_NO_IMPROVEMENT"
    else:
        progress["status"] = "D14_ONE_NOMINEE_FROZEN_CONFIRMATION_STARTED"
        heldout = run_phase(D14_RERANK_PROFILE, authority, remote.HELDOUT,
            selection_sha256=rerank["full_output_sha256"])
        progress["heldout_receipt"] = heldout["heldout_receipt"]
        fixed_panel = {"manifests": baseline_manifests_v1(baselines),
            "coverage": {"source_baselines_cannot_change_nominee": True}}
        authority = derive_d14_campaign_authority_v1(base, fixed_panel, profile=D14_BASELINE_PROFILE)
        d12._freeze(results / D14_BASELINE_PROFILE.authority_filename, authority)
        items.stage_sources_v1(scheduler, D14_BASELINE_PROFILE, extra_source_relatives=EXTRA_SOURCES)
        run_phase(D14_BASELINE_PROFILE, authority, remote.SELECTION)
        comparison = items._invoke(scheduler, "scripts.development_offline_route_d14_remote_v1",
            "reduce_comparison_on_node_v1")
        d12._write(results / COMPARISON_FILENAME, comparison)
        progress.update(status="D14_FROZEN_CONFIRMATION_AND_SOURCE_COMPARISONS_COMPLETE",
                        source_comparison=comparison)
    d12._write(progress_path, progress)
    return progress


def status_on_node_v1() -> dict[str, Any]:
    stages = []
    for profile in (*D14_GENERATION_PROFILES, D14_RERANK_PROFILE, D14_BASELINE_PROFILE):
        phases = (remote.SELECTION, remote.HELDOUT) if profile == D14_RERANK_PROFILE else (remote.SELECTION,)
        for phase in phases:
            plan = remote.campaign_plans_v1(profile)[phase]
            folder = Path(plan.remote_result_dir)
            if folder.exists():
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
        print(json.dumps({"status": "D14_FIRST_GENERATION_FROZEN", "lanes": len(panel["manifests"])}))
        return 0
    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler
    if args.status:
        print(json.dumps(items._invoke(scheduler, __name__ if __name__ != "__main__"
            else "scripts.development_offline_route_d14_remote_v1", "status_on_node_v1")))
        return 0
    try:
        result = execute_v1(scheduler, prepare_only=args.prepare_only)
    except Exception as error:
        path = ROOT / remote.RESULTS_RELATIVE / PROGRESS_FILENAME
        progress = d12._read(path) if path.exists() else {"completed_stages": []}
        progress.update(status="D14_CHECKPOINT_CAMPAIGN_FAILED", error=str(error))
        d12._write(path, progress)
        raise
    print(json.dumps({key: result[key] for key in ("status", "frozen_candidate_id", "valid_preflight_lanes")
                      if key in result}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
