"""Three elite-training generations, fresh reranking, then frozen confirmation.

Run this coordinator in WSL. Simulation lanes and complete endpoints remain
on node001-node006; only compact summaries and frozen programs return here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shlex
import sys
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE, D11_PROFILE, D12_GENERATION_PROFILES, D12_RERANK_PROFILE, D12_BASELINE_PROFILE,
)
from o2o_dps.offline_route_d12_search_v1 import (
    build_d12_fragment_panel_v1, choose_d12_elites_v1, derive_d12_campaign_authority_v1,
)
from o2o_dps.offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    feedback_fragment_from_dict_v1, fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d10_remote_v1 as compact

SOURCE_POOL_FILENAME = "d900-d12-confirmed-source-pool-v1.json"
BASELINE_PANEL_FILENAME = "d900-d12-continuous-source-baseline-panel-v1.json"
CAMPAIGN_RECEIPT_FILENAME = "d900-d12-multigeneration-progress-v1.json"
EXTRA_SOURCES = (
    "o2o_dps/offline_route_d7_campaign_authority_v1.py",
    "o2o_dps/offline_route_d12_search_v1.py",
    "o2o_dps/offline_route_d12_source_pool_v1.py",
    "scripts/development_offline_route_d12_remote_v1.py",
    "scripts/development_offline_route_d12_smoke_v1.py",
)


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _freeze(path: Path, value: Mapping[str, Any]) -> None:
    if path.exists():
        if _read(path) != value:
            raise ValueError(f"existing frozen authority differs: {path.name}")
    else:
        _write(path, value)


def initial_parents_v1(d11_authority: Mapping[str, Any],
                       source_pool: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Keep the prior queue/wait winner, structural alternative and old parent.

    These are search seeds, not promoted policies. New offline donors supply
    the remaining starts; exact wire duplicates do not waste parent slots.
    """
    by_id = {row["candidate_id"]: row
             for row in d11_authority["selection_contract"]["candidate_manifests"]}
    preferred = [by_id[f"d11-fragment-candidate-{index:04d}"] for index in (29, 59, 0)]
    selected, seen = [], set()
    for row in (*preferred, *source_pool["parent_manifests"]):
        program = fragment_wave_program_from_dict_v1(row["program"])
        key = program.behavior_key()
        if key not in seen:
            seen.add(key)
            selected.append(deepcopy(row))
        if len(selected) == 8:
            return selected
    raise ValueError("D12 source pool does not supply eight distinct initial parents")


def rerank_panel_v1(summaries: Sequence[Mapping[str, Any]],
                    manifests: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Choose eight finalists from all training generations, not heldout rows."""
    joined = {"selection_receipt": {"candidate_summaries": [
        row for summary in summaries for row in summary["selection_receipt"]["candidate_summaries"]
    ]}}
    selected = choose_d12_elites_v1(joined, manifests, max_elites=8)
    if len(selected["parent_manifests"]) != 8:
        raise ValueError("D12 training did not supply eight valid aggregate-safe finalists")
    return {"generation": "fresh-rerank", "manifests": selected["parent_manifests"],
            "coverage": selected["coverage"]}


def campaign_plan_v1() -> dict[str, Any]:
    return {
        "schema": "offline_route_d12_multigeneration/v1/plan",
        "training_generations": [remote.plan_receipt_v1((remote.SELECTION,), profile=p)
                                 for p in D12_GENERATION_PROFILES],
        "rerank_and_confirmation": remote.plan_receipt_v1(
            (remote.SELECTION, remote.HELDOUT), profile=D12_RERANK_PROFILE),
        "mean_evaluation_protocol": deepcopy(MEAN_SELECTION_PROTOCOL_V1),
        "training_seed_reuse_is_adaptive_search_not_independent_evidence": True,
        "elite_parent_count": 8,
        "all_exact_parents_and_old_retention_preserved": True,
        "one_nominee_frozen_before_512_fresh_heldout_pairs": True,
        "prior_d10_d11_gates_and_outcomes_unchanged": True,
        "fixed_source_baseline_side_panel": remote.plan_receipt_v1(
            (remote.SELECTION,), profile=D12_BASELINE_PROFILE),
        "source_baselines_cannot_reselect_or_nominate_a_trained_policy": True,
    }


def collect_sources_v1(scheduler: Any) -> dict[str, Any]:
    """Stream the existing server partition and return only bounded GO guides."""
    path = ROOT / remote.RESULTS_RELATIVE / SOURCE_POOL_FILENAME
    if path.exists():
        return {"status": "D12_FROZEN_SOURCE_POOL_REUSED", "coverage": _read(path)["coverage"]}
    for relative in ("o2o_dps/offline_wave_feedback_fragments_v1.py",
                     "o2o_dps/offline_wave_feedback_fragment_library_v1.py",
                     "o2o_dps/offline_route_d12_source_pool_v1.py"):
        remote._rsync_file_v1(scheduler, ROOT / relative, f"{remote.RUNTIME}/{relative}")
    base = _read(ROOT / remote.RESULTS_RELATIVE / D6_PROFILE.authority_filename)
    wave_id = base["selection_contract"]["route"]["successor_wave_id"]
    owned = base["native_route_case"]["route_template"].get("route_owned_action_refs", [])
    argv = remote._d2_argv()
    partition = argv[argv.index("--stage5") + 1]
    code = (
        "import json,sys; "
        "from o2o_dps.offline_route_d12_source_pool_v1 import collect_d12_source_pool_gzip_v1; "
        "print(json.dumps(collect_d12_source_pool_gzip_v1(sys.argv[1],anchor_wave_id=sys.argv[2],"
        "route_owned_action_refs=json.loads(sys.argv[3])),ensure_ascii=False))"
    )
    command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
               + shlex.join([remote.REMOTE_PYTHON, "-c", code, partition, wave_id, json.dumps(owned)]))
    rc, stdout, stderr = scheduler.run_on(remote.NODES[0], command, timeout=600, check=False)
    if rc:
        raise RuntimeError(f"D12 source extraction failed: {stderr[-3000:] or stdout[-3000:]}")
    pool = json.loads(stdout)
    _freeze(path, pool)
    return {"status": "D12_CONFIRMED_SOURCE_POOL_FROZEN", "coverage": pool["coverage"],
            "local_pool_bytes": path.stat().st_size, "full_stage5_records_returned": False}


def freeze_baselines_on_node_v1() -> dict[str, Any]:
    from types import SimpleNamespace
    from o2o_dps.offline_route_baseline_program_v1 import freeze_d12_baseline_panel_on_node_v1
    argv = remote._d2_argv()
    args = SimpleNamespace(**{key.replace("-", "_"): Path(argv[argv.index("--" + key) + 1])
        for key in ("metadata", "exact-build", "deployed-runtime-binding")})
    base = _read(Path(remote._profile_remote_path_v1(D6_PROFILE, D6_PROFILE.authority_filename)))
    return freeze_d12_baseline_panel_on_node_v1(base, args)


def prepare_native_v1(scheduler: Any, *, freeze_baselines: bool,
                      smoke: bool) -> dict[str, Any]:
    """Freeze small source descriptors and test execution using spent seeds."""
    compact._stage_inputs_parallel_v1(scheduler, D12_GENERATION_PROFILES[0],
                                      extra_source_relatives=EXTRA_SOURCES)
    result = {}
    def invoke(code: str) -> dict[str, Any]:
        command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
                   + shlex.join([remote.REMOTE_PYTHON, "-c", code]))
        rc, stdout, stderr = remote._run_control_command_v1(scheduler, remote.NODES[0], command, timeout=600)
        if rc:
            raise RuntimeError(f"D12 native preparation failed: {stderr[-4000:] or stdout[-4000:]}")
        return json.loads(stdout)
    if freeze_baselines:
        panel = invoke("import json; from scripts.development_offline_route_d12_remote_v1 "
                       "import freeze_baselines_on_node_v1; print(json.dumps(freeze_baselines_on_node_v1(),ensure_ascii=False))")
        _freeze(ROOT / remote.RESULTS_RELATIVE / BASELINE_PANEL_FILENAME, panel)
        result["baseline_coverage"] = panel["coverage"]
    if smoke:
        proof = invoke("import json; from scripts.development_offline_route_d12_smoke_v1 "
                       "import run_native_smoke_on_node_v1; print(json.dumps(run_native_smoke_on_node_v1(),ensure_ascii=False))")
        _write(ROOT / remote.RESULTS_RELATIVE / "d900-d12-spent-seed-native-smoke-v1.json", proof)
        result["native_smoke"] = proof
    return result


def compare_frozen_sources_v1(heldout_receipt: Mapping[str, Any],
                              baseline_receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Compare one already-frozen nominee to three fixed source controllers."""
    from o2o_dps.offline_route_d6_selection_v1 import _compare
    from o2o_dps.offline_route_mean_selection_v1 import _bootstrap_mean_support
    nominee = heldout_receipt["frozen_candidate_score"]
    primary_control = heldout_receipt["retention_score"]
    side_control = baseline_receipt["retention_score"]
    if primary_control["paired_seed_endpoints"] != side_control["paired_seed_endpoints"]:
        raise ValueError("fixed source panel did not reproduce the exact retention endpoints")
    expected_pairs = {(row["simulator_seed"], row["teammate_seed"])
                      for row in primary_control["paired_seed_endpoints"]}
    if len(expected_pairs) != MEAN_SELECTION_PROTOCOL_V1["heldout_seed_pair_count"]:
        raise ValueError("source comparisons require all 512 confirmation pairs")
    comparisons = []
    sources = [row for row in baseline_receipt["candidate_summaries"] if row["role"] == "SEARCHED"]
    if len(sources) != 3:
        raise ValueError("fixed panel must contain Cat, Contra and Contra_new")
    for source in sources:
        pairs = {(row["simulator_seed"], row["teammate_seed"])
                 for row in source["paired_seed_endpoints"]}
        if pairs != expected_pairs:
            raise ValueError("source controller confirmation pairs differ from the frozen nominee")
        all_valid = (nominee["all_seed_endpoints_technically_valid"]
                     and source["all_seed_endpoints_technically_valid"])
        comparison = (_compare(nominee, source) if all_valid else {
            "feasible_vs_retention": False, "objective_gate_passed": False,
            "ineligible_reason": "TECHNICAL_INVALID_NOMINEE_OR_SOURCE_ROWS_RETAINED",
            "nominee_technical_invalid_seed_count": nominee["technical_invalid_seed_count"],
            "baseline_technical_invalid_seed_count": source["technical_invalid_seed_count"],
        })
        support = _bootstrap_mean_support(comparison, MEAN_SELECTION_PROTOCOL_V1) if all_valid else None
        comparisons.append({"baseline_id": source["candidate_id"],
            "nominee_mean_effective_damage": nominee["mean_successor_focal_effective_damage"],
            "baseline_mean_effective_damage": source["mean_successor_focal_effective_damage"],
            "nominee_clear_count": nominee["successor_clear_count"],
            "baseline_clear_count": source["successor_clear_count"],
            "comparison": compact._compact_projection_v1(comparison),
            "paired_mean_damage_support": support})
    return {"schema": "offline_route_d12_fixed_source_comparison/v1",
            "frozen_candidate_id": nominee["candidate_id"], "paired_seed_count": 512,
            "same_retention_endpoints_reproduced": True, "comparisons": comparisons,
            "nominee_reselection_allowed": False,
            "primary_retention_promotion_decision": heldout_receipt["promotion_decision"]}


def reduce_source_comparisons_on_node_v1() -> dict[str, Any]:
    heldout = _read(Path(remote._profile_remote_path_v1(
        D12_RERANK_PROFILE, D12_RERANK_PROFILE.heldout_output_filename)))
    baseline = _read(Path(remote._profile_remote_path_v1(
        D12_BASELINE_PROFILE, D12_BASELINE_PROFILE.selection_output_filename)))
    result = compare_frozen_sources_v1(heldout["heldout_receipt"], baseline["selection_receipt"])
    _write(Path(remote.RUNTIME) / remote.RESULTS_RELATIVE /
           "d900-d12-frozen-nominee-vs-source-baselines-v1.summary.json", result)
    return result


def status_on_node_v1() -> dict[str, Any]:
    """Read shard counts and short error tails, not endpoint payloads."""
    stages = []
    for profile in (*D12_GENERATION_PROFILES, D12_RERANK_PROFILE, D12_BASELINE_PROFILE):
        phases = (remote.SELECTION, remote.HELDOUT) if profile == D12_RERANK_PROFILE else (remote.SELECTION,)
        for phase in phases:
            plan = remote.campaign_plans_v1(profile)[phase]
            folder = Path(plan.remote_result_dir)
            if not folder.exists():
                continue
            logs = [path for path in sorted(folder.glob("seed-*.log")) if path.stat().st_size]
            stages.append({"profile_id": profile.profile_id, "phase": phase,
                "completed_shards": len(tuple(folder.glob("seed-*.json"))),
                "required_shards": plan.seed_count, "nonempty_log_count": len(logs),
                "log_tails": [{"file": path.name, "tail": path.read_text(encoding="utf-8")[-1200:]}
                              for path in logs[:3]]})
    return {"stages": stages, "shared_filesystem_counts_not_summed_across_nodes": True}


def campaign_status_v1(scheduler: Any) -> dict[str, Any]:
    from concurrent.futures import ThreadPoolExecutor
    code = ("import json; from scripts.development_offline_route_d12_remote_v1 "
            "import status_on_node_v1; print(json.dumps(status_on_node_v1(),ensure_ascii=False))")
    command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
               + shlex.join([remote.REMOTE_PYTHON, "-c", code]))
    rc, stdout, stderr = scheduler.run_on(remote.NODES[0], command, timeout=60, check=False)
    if rc:
        raise RuntimeError(f"D12 status failed: {stderr[-2000:]}")
    result = json.loads(stdout)
    progress_path = ROOT / remote.RESULTS_RELATIVE / CAMPAIGN_RECEIPT_FILENAME
    if progress_path.exists():
        progress = _read(progress_path)
        result["coordinator_progress"] = {
            key: progress[key] for key in
            ("status", "active_profile_id", "active_phase", "error") if key in progress
        }
        result["coordinator_progress"]["completed_stage_count"] = len(progress["completed_stages"])
    code = ("import os,json,subprocess,sys; "
            "rows=subprocess.check_output(['ps','-eo','args'],text=True).splitlines(); "
            "print(json.dumps({'loadavg':os.getloadavg(),'native_bridge_processes':"
            "sum(bool(row.split()) and row.split()[0]==sys.argv[1] for row in rows)}))")
    def read_load(node: str) -> tuple[str, Any]:
        rc, stdout, stderr = scheduler.run_on(node,
            shlex.join([remote.REMOTE_PYTHON, "-c", code, remote.D6_BRIDGE_REMOTE]),
            timeout=30, check=False)
        return node, json.loads(stdout) if rc == 0 else {"error": stderr[-500:]}
    with ThreadPoolExecutor(max_workers=6) as pool:
        result["nodes"] = dict(pool.map(read_load, remote.NODES))
    return result


def _score_brief(summary: Mapping[str, Any]) -> dict[str, Any]:
    receipt = summary["selection_receipt"]
    score = receipt["selection_score"]
    retention = receipt["retention_score"]
    return {
        "frozen_candidate_id": receipt["frozen_candidate"]["candidate_id"],
        "nomination_decision": receipt["nomination_decision"],
        "mean_damage": score["mean_successor_focal_effective_damage"],
        "retention_mean_damage": retention["mean_successor_focal_effective_damage"],
        "mean_eligible_candidate_count": len(receipt["mean_nomination_eligible_candidate_ids"]),
        "technical_invalid_lane_count": summary["runtime_summary"]["technical_invalid_lane_count"],
        "coordinator_phase_wall_seconds": summary["coordinator_phase_wall_seconds"],
        "full_output_remote_path": summary["full_output_remote_path"],
    }


def execute_campaign_v1(scheduler: Any, *, resume: bool = False,
                        prepare_only: bool = False) -> dict[str, Any]:
    results = ROOT / remote.RESULTS_RELATIVE
    base = _read(results / D6_PROFILE.authority_filename)
    source_pool = _read(results / SOURCE_POOL_FILENAME)
    d11 = _read(results / D11_PROFILE.authority_filename)
    library = tuple(feedback_fragment_from_dict_v1(row) for row in source_pool["fragments"])
    owned = tuple(ActionRef.from_wire(row) for row in
                  base["native_route_case"]["route_template"].get("route_owned_action_refs", ()))
    parents = initial_parents_v1(d11, source_pool)
    progress = {"schema": "offline_route_d12_multigeneration/v1/progress",
                "status": "D12_TRAINING_STARTED", "plan": campaign_plan_v1(),
                "source_coverage": source_pool["coverage"], "completed_stages": []}
    progress_path = results / CAMPAIGN_RECEIPT_FILENAME
    summaries, manifests = [], []
    if not prepare_only:
        _write(progress_path, progress)

    def run_selection(profile: Any, panel: Mapping[str, Any]) -> dict[str, Any]:
        authority = derive_d12_campaign_authority_v1(base, panel, profile=profile)
        authority["derivation_receipt"]["source_pool_coverage"] = deepcopy(source_pool["coverage"])
        authority_path = results / profile.authority_filename
        _freeze(authority_path, authority)
        if prepare_only:
            return {"status": "D12_FIRST_GENERATION_AUTHORITY_FROZEN",
                    "authority_path": str(authority_path), "panel_coverage": panel["coverage"]}
        progress["active_profile_id"] = profile.profile_id
        progress["active_phase"] = remote.SELECTION
        _write(progress_path, progress)
        print(json.dumps({"event": "D12_STAGE_STARTED", "profile_id": profile.profile_id,
                          "seed_count": profile.selection.seed_count,
                          "lanes_per_seed": profile.selection.lane_count}, ensure_ascii=False), flush=True)
        compact._stage_inputs_parallel_v1(scheduler, profile, extra_source_relatives=EXTRA_SOURCES)
        summary = compact._execute_remote_phase_v1(
            scheduler, remote.campaign_plans_v1(profile)[remote.SELECTION], resume=resume,
            authority_sha256=remote._sha256_file_v1(authority_path), selection_sha256=None,
            authority=authority,
        )
        _write(compact._summary_path_v1(results / profile.selection_output_filename), summary)
        brief = {"profile_id": profile.profile_id, **_score_brief(summary)}
        progress["completed_stages"].append(brief)
        _write(progress_path, progress)
        print(json.dumps({"event": "D12_STAGE_COMPLETE", **brief}, ensure_ascii=False), flush=True)
        return summary

    for generation, profile in enumerate(D12_GENERATION_PROFILES, start=1):
        panel = build_d12_fragment_panel_v1(generation, parents, library,
            route_owned_action_refs=owned, candidate_budget=profile.selection.lane_count - 1)
        summary = run_selection(profile, panel)
        if prepare_only:
            return summary
        summaries.append(summary)
        manifests.extend(panel["manifests"])
        parents = choose_d12_elites_v1(summary, panel["manifests"], max_elites=8)["parent_manifests"]

    panel = rerank_panel_v1(summaries, manifests)
    selection = run_selection(D12_RERANK_PROFILE, panel)
    authority_path = results / D12_RERANK_PROFILE.authority_filename
    authority = _read(authority_path)
    if remote._selection_retained_baseline_v1(authority, selection, profile=D12_RERANK_PROFILE):
        progress["status"] = "D12_RERANK_RETAINED_BASELINE_HELDOUT_NOT_STARTED"
    else:
        progress["status"] = "D12_ONE_NOMINEE_FROZEN_512_HELDOUT_STARTED"
        progress["active_phase"] = remote.HELDOUT
        _write(progress_path, progress)
        print(json.dumps({"event": progress["status"], "candidate_id":
            selection["selection_receipt"]["frozen_candidate"]["candidate_id"]}), flush=True)
        heldout = compact._execute_remote_phase_v1(
            scheduler, remote.campaign_plans_v1(D12_RERANK_PROFILE)[remote.HELDOUT],
            resume=resume, authority_sha256=remote._sha256_file_v1(authority_path),
            selection_sha256=selection["full_output_sha256"], authority=authority,
        )
        _write(compact._summary_path_v1(results / D12_RERANK_PROFILE.heldout_output_filename), heldout)
        progress["status"] = "D12_FROZEN_HELDOUT_COMPLETE"
        progress["heldout_receipt"] = heldout["heldout_receipt"]
        progress["heldout_runtime_summary"] = heldout["runtime_summary"]
        progress["heldout_coordinator_wall_seconds"] = heldout["coordinator_phase_wall_seconds"]
        # Fixed source controllers use the same confirmation seed pairs. They
        # cannot alter the trained nominee or its primary retention verdict.
        baseline_panel = _read(results / BASELINE_PANEL_FILENAME)
        baseline_authority = derive_d12_campaign_authority_v1(
            base, {"generation": "fixed-source-baselines", **baseline_panel}, profile=D12_BASELINE_PROFILE)
        baseline_path = results / D12_BASELINE_PROFILE.authority_filename
        _freeze(baseline_path, baseline_authority)
        compact._stage_inputs_parallel_v1(scheduler, D12_BASELINE_PROFILE,
                                          extra_source_relatives=EXTRA_SOURCES)
        progress["status"] = "D12_FIXED_SOURCE_BASELINES_STARTED"
        progress["active_profile_id"] = D12_BASELINE_PROFILE.profile_id
        progress["active_phase"] = remote.SELECTION
        _write(progress_path, progress)
        print(json.dumps({"event": "D12_FIXED_SOURCE_BASELINES_STARTED", "seed_count": 512}), flush=True)
        baseline_summary = compact._execute_remote_phase_v1(
            scheduler, remote.campaign_plans_v1(D12_BASELINE_PROFILE)[remote.SELECTION],
            resume=resume, authority_sha256=remote._sha256_file_v1(baseline_path),
            selection_sha256=None, authority=baseline_authority,
        )
        _write(compact._summary_path_v1(results / D12_BASELINE_PROFILE.selection_output_filename), baseline_summary)
        progress["completed_stages"].append({
            "profile_id": D12_BASELINE_PROFILE.profile_id, "fixed_source_controller_count": 3,
            "seed_pair_count": D12_BASELINE_PROFILE.selection.seed_count,
            "technical_invalid_lane_count": baseline_summary["runtime_summary"]["technical_invalid_lane_count"],
            "coordinator_phase_wall_seconds": baseline_summary["coordinator_phase_wall_seconds"],
            "trained_nominee_reselected": False,
        })
        progress["fixed_source_baseline_summary"] = baseline_summary
        progress["source_baselines_can_change_nominee"] = False
        code = ("import json; from scripts.development_offline_route_d12_remote_v1 "
                "import reduce_source_comparisons_on_node_v1; "
                "print(json.dumps(reduce_source_comparisons_on_node_v1(),ensure_ascii=False))")
        command = (f"PYTHONDONTWRITEBYTECODE=1 PYTHONPATH={shlex.quote(remote.RUNTIME)} "
                   + shlex.join([remote.REMOTE_PYTHON, "-c", code]))
        command = (f"flock -x {shlex.quote(remote.RUNTIME + '/' + remote.RESULTS_RELATIVE.as_posix() + '/d900-d12-source-comparison.lock')} "
                   f"sh -c {shlex.quote(command)}")
        rc, stdout, stderr = remote._run_control_command_v1(scheduler, remote.NODES[0], command, timeout=600)
        if rc:
            raise RuntimeError(f"D12 source comparison failed: {stderr[-3000:] or stdout[-3000:]}")
        source_comparison = json.loads(stdout)
        _write(results / "d900-d12-frozen-nominee-vs-source-baselines-v1.summary.json", source_comparison)
        progress["source_comparison"] = source_comparison
        progress["status"] = "D12_FROZEN_HELDOUT_AND_SOURCE_COMPARISONS_COMPLETE"
    _write(progress_path, progress)
    return progress


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--collect-sources", action="store_true")
    parser.add_argument("--freeze-baselines", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.plan_only:
        print(json.dumps(campaign_plan_v1(), ensure_ascii=False))
        return 0
    scheduler = None
    if not args.prepare_only or args.collect_sources or args.freeze_baselines or args.smoke:
        sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
        import scheduler as scheduler_module
        scheduler = scheduler_module
    if args.status:
        print(json.dumps(campaign_status_v1(scheduler), ensure_ascii=False))
        return 0
    if args.collect_sources:
        collected = collect_sources_v1(scheduler)
        coverage = collected["coverage"]
        print(json.dumps({"status": collected["status"], "source_counts": {
            key: coverage[key] for key in ("matched_wave_count", "confirmed_fury_sequence_count",
                "confirmed_go_action_count", "library_fragment_count", "source_parent_count")},
            "full_stage5_records_returned": False}, ensure_ascii=False), flush=True)
        if not args.prepare_only:
            return 0
    if args.freeze_baselines or args.smoke:
        print(json.dumps(prepare_native_v1(scheduler, freeze_baselines=args.freeze_baselines,
                                          smoke=args.smoke), ensure_ascii=False), flush=True)
        return 0
    try:
        result = execute_campaign_v1(scheduler, resume=args.resume, prepare_only=args.prepare_only)
    except Exception as error:
        progress_path = ROOT / remote.RESULTS_RELATIVE / CAMPAIGN_RECEIPT_FILENAME
        if not args.prepare_only and progress_path.exists():
            progress = _read(progress_path)
            progress.update(status="D12_CAMPAIGN_FAILED", error=str(error))
            _write(progress_path, progress)
        raise
    print(json.dumps({"status": result["status"], "authority_path": result["authority_path"],
        "operation_families": result["panel_coverage"]["operation_family_candidate_counts"],
        "parent_count": len(result["panel_coverage"]["parent_program_ids"])} if args.prepare_only else {
        "status": result["status"], "completed_stage_count": len(result["completed_stages"]),
        "progress_path": str(ROOT / remote.RESULTS_RELATIVE / CAMPAIGN_RECEIPT_FILENAME),
        "promotion_decision": result.get("heldout_receipt", {}).get("promotion_decision"),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
