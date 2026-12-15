"""Prepare contextual D15 guides and prove execution on a spent native seed.

Run on a CPU node after staging this code. Raw partitions and native receipts
remain there; callers receive only coverage and implementation-smoke summaries.
This does not create a production campaign or reuse heldout scores for search.
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from copy import deepcopy
import json
import multiprocessing
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D6_PROFILE
from o2o_dps.offline_route_d15_search_v1 import build_d15_block_panel_v1
from o2o_dps.offline_route_d15_source_pool_v1 import collect_d15_source_pool_gzip_v1
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import FragmentWaveProgramV1
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d12_remote_v1 as files
from scripts import development_offline_route_d12_items_remote_v1 as items_remote
from scripts import development_offline_route_d12_smoke_v1 as common
from scripts import development_offline_route_d14_smoke_v1 as checkpoints
from scripts import development_offline_route_d15_scenarios_v1 as scenarios

PREPARATION_FILENAME = "d15-contextual-search-preparation-v1.json"
SMOKE_FILENAME = "d15-contextual-route-spent-seed-smoke-v1.json"
PRIVATE_EVIDENCE_DIRECTORY = "d15-private-route-aura-corrected-smoke"
SPENT_SEED = 2026113001
PROVEN_DONOR_PARTITIONS = (
    "779dfda9-c4e2-4b68-a8ea-a622488ab1a7.71cf4e18b53402de638e5c28f798d562b09b09615240d40cdee1aca4fc7b7875.jsonl.gz",
    "61e6bf75-4973-4e0f-ba3d-09c8487ce328.e6561513cd12f8c28e1bfe52ae3de0cc5c877700eaced3bee9adb2413d1e62ce.jsonl.gz",
)


def select_stage5_partitions_v1(anchor: Path) -> tuple[Path, ...]:
    """Three existing clean raids with observed Fury GO, not size-only guesses.

    Several similarly sized real partitions have warrior spec UNKNOWN_NONVOTING.
    They cannot contribute identified Fury guides to this experiment.
    """
    return (anchor, *(anchor.parent / name for name in PROVEN_DONOR_PARTITIONS))


def _collect_pool_v1(task: tuple[str, Sequence[Path], Sequence[Mapping[str, Any]]]) -> tuple[str, dict[str, Any]]:
    wave_id, paths, owned = task
    common._smoke_progress_v1("D15_CONTEXT_POOL_STARTED", wave_id)
    pool = collect_d15_source_pool_gzip_v1(paths, anchor_wave_id=wave_id,
        route_owned_action_refs=owned, max_waves=24, max_fragments=96, max_parents=12)
    common._smoke_progress_v1("D15_CONTEXT_POOL_COMPLETE", wave_id,
        instance_count=pool["coverage"]["matched_instance_count"],
        actor_count=pool["coverage"]["source_parent_actor_count"])
    return wave_id, pool


def prepare_on_node_v1() -> dict[str, Any]:
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    authority_path = results / D6_PROFILE.authority_filename
    authority = files._read(authority_path)
    args = common.smoke_args_v1(authority_path, authority)
    stage5_paths = select_stage5_partitions_v1(Path(args.stage5))
    owned = authority["native_route_case"]["route_template"].get("route_owned_action_refs", ())
    started = perf_counter()
    tasks = [(f"{encounter}:external-v2-wave:1", stage5_paths, owned)
             for _, encounter in scenarios.WAVE_SPECS]
    with ProcessPoolExecutor(max_workers=4,
            mp_context=multiprocessing.get_context("fork")) as executor:
        pools = dict(executor.map(_collect_pool_v1, tasks))
    baseline_panel = items_remote.freeze_panel_on_node_v1()
    route_pool = pools[scenarios.d6.SUCCESSOR_WAVE_ID]
    # Start from contextual demonstrations, not the old heldout winner.
    panel = build_d15_block_panel_v1(1, route_pool["parent_manifests"][:2],
        route_pool, baseline_panel, candidate_budget=128)
    artifact = {"schema": "offline_route_d15_contextual_preparation/v1",
        "source_authority_filename": D6_PROFILE.authority_filename,
        "stage5_paths": [str(path) for path in stage5_paths],
        "pools_by_wave_id": pools, "panel": panel,
        "search_parent_source": "CONTEXTUAL_OFFLINE_GUIDES_NOT_HELDOUT_WINNER",
        "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False}
    files._write(results / PREPARATION_FILENAME, artifact)
    return {"status": "D15_CONTEXT_POOLS_AND_131_LANE_PANEL_PREPARED",
        "node_artifact": str(results / PREPARATION_FILENAME),
        "stage5_partition_count": len(stage5_paths),
        "maximum_parallel_extractors": 4,
        "stage5_partition_names": [path.name for path in stage5_paths],
        "pool_coverage_by_wave_id": {wave: pool["coverage"] for wave, pool in pools.items()},
        "panel_coverage": {key: value for key, value in panel["coverage"].items()
            if key not in {"candidate_operations", "source_pool_coverage", "position_edit_candidate_counts",
                           "source_pool_rotation_offsets_by_parent", "parent_candidate_counts"}},
        "panel_lane_count": len(panel["manifests"]),
        "wall_seconds": round(perf_counter() - started, 3),
        "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False}


def route_smoke_manifests_v1(panel: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Representative real panel members; no outcome-based probe selection."""
    manifests = panel["manifests"]
    by_id = {row["candidate_id"]: row for row in manifests}
    selected = list(manifests[:3])
    selected.extend(row for row in manifests[3:] if "source_guide" in row
        and "search_lineage" not in row)
    selected = selected[:5]
    operations = panel["coverage"]["candidate_operations"]
    # Cover both controller branches; global first-N operations favor the
    # independent branch and would omit all actual source compositions.
    for family in ("replace_two", "wait_or_fallback"):
        for kind in ("INDEPENDENT_OFFLINE_FRAGMENT_PROGRAM", "FULL_SOURCE_COMPOSITION"):
            selected.extend(by_id[row["candidate_id"]] for row in
                [op for op in operations if op["operation_family"] == family
                 and op["program_kind"] == kind][:2])
    unique = {row["candidate_id"]: row for row in selected}
    if len(unique) < 7:
        raise ValueError("D15 smoke needs three full baselines and both independent/joint branches")
    if not any(isinstance(route_wave_program_from_dict_v1(row["program"]),
                          FragmentWaveProgramV1) for row in unique.values()):
        raise ValueError("D15 smoke has no independent controller")
    if not any(isinstance(route_wave_program_from_dict_v1(row["program"]),
                          SourceFragmentWaveProgramV1) for row in unique.values()):
        raise ValueError("D15 smoke has no source-composed controller")
    return tuple(deepcopy(row) for row in unique.values())


_CONTEXT: tuple[Any, Mapping[str, Any], Sequence[Mapping[str, Any]], str] | None = None


def _run_route_lane_v1(index: int) -> dict[str, Any]:
    if _CONTEXT is None:
        raise RuntimeError("D15 route fork context missing")
    args, base, manifests, buff = _CONTEXT
    manifest = manifests[index]
    program = route_wave_program_from_dict_v1(manifest["program"])
    diagnostic = {}
    capture = {}
    started = perf_counter()

    def callback(**kwargs: Any) -> None:
        capture.update(endpoint=deepcopy(kwargs["endpoint"]),
            receipts=deepcopy(kwargs["outcome"].receipts),
            damage=deepcopy(kwargs["candidate_damage_capture"]),
            wave_audits=deepcopy(kwargs["wave_audits"]))
        if kwargs["endpoint"]["technical_valid"] is True:
            diagnostic.update(checkpoints.capture_checkpoint_diagnostic_v1(
                successor_wave_id=scenarios.d6.SUCCESSOR_WAVE_ID,
                successor_horizon_ms=base.route_gates.gates[-1].successor_horizon_ms,
                raw_source_calls=(), **kwargs))

    common._smoke_progress_v1("D15_ROUTE_LANE_STARTED", manifest["candidate_id"], buff=buff)
    with (checkpoints.forbid_successor_source_resolver_v1(scenarios.d6.SUCCESSOR_WAVE_ID)
          if isinstance(program, FragmentWaveProgramV1) else nullcontext()):
        row = native._run_lane_v1(args=args, base_compiled=base,
            manifest=manifest, diagnostic_callback=callback)
    private = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE / PRIVATE_EVIDENCE_DIRECTORY
    files._write(private / f"{buff}-lane-{index:02d}.json", capture)
    if row["technical_valid"] is not True:
        raise RuntimeError(f"D15 native route invalid: {row.get('technical_invalid_reason')} "
                           f"{row.get('replay_invalid_reason')}")
    if diagnostic["successor_domain_fallback_calls"] != 0:
        raise RuntimeError("D15 smoke silently used a domain fallback")
    if "error" in capture["damage"]:
        raise RuntimeError(f"D15 native hit capture failed: {capture['damage']['error']}")
    actions = diagnostic["accepted_gcd_actions"]
    hits = [hit for hit in capture["damage"].get("receipts", ())
            if hit.get("time_ms", -1) >= row["actual_gate_unlock_ms"]]
    result = {**common.compact_endpoint_v1(row), "buff_hypothesis": buff,
        "program_kind": type(program).__name__, "accepted_gcd_actions": actions,
        "block_activations": diagnostic["block_activations"],
        "source_child_audit_count": diagnostic["source_child_audit_count"],
        "domain_fallback_calls": diagnostic["successor_domain_fallback_calls"],
        "native_candidate_hit_count": len(hits),
        "native_candidate_landed_hit_count": sum(hit.get("applied_damage", 0) > 0 for hit in hits),
        "wall_seconds": round(perf_counter() - started, 3)}
    if isinstance(program, FragmentWaveProgramV1) and (
            result["source_child_audit_count"] != 0 or not actions):
        raise RuntimeError("D15 independent guide did not execute native GCDs without imported source")
    if isinstance(program, SourceFragmentWaveProgramV1) and not result["source_child_audit_count"]:
        raise RuntimeError("D15 source composition did not invoke its imported controller")
    if (buff == scenarios.NORMAL_SHOUT and manifest["candidate_id"].endswith("::CAT")
            and any(action["action"].get("spell_id") == 25289 for action in actions)):
        raise RuntimeError("warm Cat baseline unnecessarily recast permanent Battle Shout")
    common._smoke_progress_v1("D15_ROUTE_LANE_COMPLETE", manifest["candidate_id"],
        buff=buff, accepted_gcd_count=len(actions), wall_seconds=result["wall_seconds"])
    return result


def adjudicate_route_smoke_v1(lanes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """A legal source no-op is not proof that replacement code executed."""
    compositions = [row for row in lanes if row["program_kind"] == "SourceFragmentWaveProgramV1"]
    activated = [row for row in compositions if row["block_activations"]]
    executed = [row for row in activated if any(
        action["owner_kind"] == "FRAGMENT_GCD" for action in row["accepted_gcd_actions"])]
    if not executed:
        raise RuntimeError("D15 route smoke did not exercise any source-composed native replacement GCD")
    def sequence(row: Mapping[str, Any]) -> tuple[Any, ...]:
        return tuple((action["state_time_ms"] - row["actual_gate_unlock_ms"],
            json.dumps(action["action"], sort_keys=True)) for action in row["accepted_gcd_actions"])
    changed = {}
    for buff in sorted({row["buff_hypothesis"] for row in lanes}):
        group = [row for row in lanes if row["buff_hypothesis"] == buff]
        cat = sequence(group[0])
        changed[buff] = sum(sequence(row) != cat for row in group[3:])
    return {"source_composed_activated_lane_count": len(activated),
        "source_composed_fragment_gcd_executed_lane_count": len(executed),
        "changed_accepted_gcd_sequence_vs_cat_count_by_buff": changed}


def run_route_smoke_on_node_v1(*,
        buff_hypotheses: Sequence[str] = scenarios.BUFF_HYPOTHESES) -> dict[str, Any]:
    global _CONTEXT
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    authority_path = results / D6_PROFILE.authority_filename
    authority = files._read(authority_path)
    prep = files._read(results / PREPARATION_FILENAME)
    args = common.smoke_args_v1(authority_path, authority)
    args.simulator_seed, args.teammate_seed = SPENT_SEED, SPENT_SEED + 100_000
    args.implementation_revision = "D15_CONTEXT_AURA_CORRECTED_SPENT_SEED_SMOKE_ONLY"
    manifests = route_smoke_manifests_v1(prep["panel"])
    lanes = []
    started = perf_counter()
    try:
        for buff, base in scenarios.build_d15_adjacent_route_scenarios_v1(
                authority, buff_hypotheses=buff_hypotheses).items():
            _CONTEXT = (args, base, manifests, buff)
            with ProcessPoolExecutor(max_workers=4,
                    mp_context=multiprocessing.get_context("fork")) as pool:
                lanes.extend(pool.map(_run_route_lane_v1, range(len(manifests))))
    finally:
        _CONTEXT = None
    adjudication = adjudicate_route_smoke_v1(lanes)
    summary = {"status": "D15_CONTEXTUAL_ROUTE_SPENT_SEED_SMOKE_PASS",
        "simulator_seed": SPENT_SEED, "teammate_seed": SPENT_SEED + 100_000,
        "technical_valid_lane_count": len(lanes), "maximum_parallel_lanes": 4,
        "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False,
        "old_69_to_70_route_resource_carry_preserved": True,
        "buff_hypotheses": list(buff_hypotheses),
        "source_aura_duration_mapping_revision": "PERMANENT_NATIVE_MINUS_ONE_IS_ACTIVE",
        "skill_target_search_enabled": False,
        **adjudication,
        "branch_counts": dict(Counter(row["program_kind"] for row in lanes)),
        "lanes": lanes, "wall_seconds": round(perf_counter() - started, 3),
        "private_receipts_directory": str(results / PRIVATE_EVIDENCE_DIRECTORY)}
    files._write(results / SMOKE_FILENAME, summary)
    return summary
