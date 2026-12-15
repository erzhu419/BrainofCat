"""Gate 0 mechanics checks using the real v29 bridge and D15 controller.

Run with python3 -B -m o2o_dps.track_a_native_regression_v1. Gate 0 reads
the local Stage-5 data, its sibling results directory and the verified
Contra_new source. Use --runtime-store to supply the original D15 SQLite
model. By default a local, independently trained model drives the same
responsive bridge for this development-only regression.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache, partial
import gzip
import hashlib
import json
from multiprocessing import get_context
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from typing import Any

from .chronicle_external_teammate_response_hpc_v1 import _canonical_sha256, serialize_model_v1
from .chronicle_external_teammate_response_model_v1 import (
    ABLATION_D, DynamicTeamRuntimeV1, HierarchicalMarkedSemiMarkovV1, _component_index,
    _instance_node_id, iter_wave_response_sufficient_rows_v1,
)
from .offline_route_d15_source_pool_v1 import _fragments, _native_action_lane_v1
from .offline_route_execution_phenotype_v1 import build_successor_execution_phenotype_v1
from .responsive_team_bridge_adapter_v1 import (
    CausalBranchBindingV1, LoadedResponsiveTeammateModelV1, ResponsiveTeamBridgeAdapterV1,
    TeammateModelProvenanceV1, capture_health_sync_v1,
)
from .sim_bridge import ActionRef, AvailableAction, BackgroundDamageEventV1
from .sim_bridge_dynamic_v2 import DynamicAttackabilityEventV2
from .sim_bridge_dynamic_v4 import DynamicTargetHealthV4, DynamicTargetSemanticsConfigV4, SimulatorBridgeDynamicV4
from .sim_bridge_dynamic_v5 import SimulatorBridgeDynamicV5
from .sim_bridge_dynamic_v6 import (
    ROUTE_GATE_APPLIED, ROUTE_GATE_WAITING, RouteDeathGateConfigV1, RouteDeathGateV1,
    SimulatorBridgeDynamicV6,
)
from .track_a_mvp_scenarios_v1 import load_mvp_scenarios_v1
from .wowsims_profile import WOW_SLOT_TO_WOWSIMS_SLOT

_ROOT = Path(__file__).resolve().parents[1]
_BRIDGE = _ROOT / "bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64"


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


_V29_SHA256 = "33f26bf9efddbb25ffa8c47849a598246b68903f83f1d441dfbded97f7eada43"
_DATA = (_ROOT / "offline_data").resolve()
_RESULTS = _DATA.parent / "results"
_STAGE5 = _DATA / "derived/chronicle_external_team_wave_model/v2/utk_postfix_dev_20260901"
_D900 = "d900a97b-b53e-4444-943b-3e0f2be8d477"
_TRAIN_INSTANCE = "0b3d2ec3-12b5-4d0f-9d92-a75bec3010b4"
_METADATA = "15f5ad6e19894101ce464fbef69d98c7125ff2c1c973d8478ecc6f18381b88c9"


def _d900_build() -> dict:
    return json.loads((_RESULTS / "responsive-team-v4/v34-doomguard-exact-fury-build-request.json").read_bytes())


@lru_cache(maxsize=1)
def _teammates() -> LoadedResponsiveTeammateModelV1:
    """Fit a reproducible local development model, excluding the d900 component.

    The original HPC reducer store is not part of the local checkout. Exercise
    its production D model, sampling and native wake paths using an independent
    Stage-5 trace. This is a synchronization regression, never a DPS comparison.
    """
    manifest = json.loads((_STAGE5 / "manifest.json").read_bytes())
    components = _component_index(manifest)
    current = components[_instance_node_id(_D900)]
    train_path, = _STAGE5.glob(f"{_TRAIN_INSTANCE}.*.jsonl.gz")
    with gzip.open(train_path) as stream:
        wave = json.loads(next(stream))
    _check(wave["wave"]["instance_id"] == _TRAIN_INSTANCE and
           components[_instance_node_id(_TRAIN_INSTANCE)] != current, "teammate training component overlaps d900")
    source_sha = wave["content_address"]["sha256"]
    _check(_canonical_sha256({k: v for k, v in wave.items() if k != "content_address"}) == source_sha,
           "Stage-5 teammate training wave content mismatch")
    model = HierarchicalMarkedSemiMarkovV1(variant_id=ABLATION_D)
    for row in iter_wave_response_sufficient_rows_v1(wave):
        model.update(row)
    model.model_content_sha256 = _canonical_sha256(serialize_model_v1(model))
    provenance = TeammateModelProvenanceV1(
        wave["schema"], source_sha, model.model_content_sha256, ABLATION_D,
        "LOCAL_DEVELOPMENT_ONE_INDEPENDENT_STAGE5_WAVE", True,
    )
    return LoadedResponsiveTeammateModelV1(model, provenance, source_sha, {
        "current_source_held_out": True, "current_source_component_id": current,
        "current_source_stage5_content_sha256": manifest["content_address"]["sha256"],
        "training_wave_id": wave["wave"]["wave_id"],
    })


def _whirlwind(*, locked: bool = False, lethal: bool = False) -> dict:
    """Isolate receipt-driven introductions before the historical side onset."""
    from scripts.development_offline_route_d15_environment_smoke_v1 import START_PROFILES

    loaded = _teammates()
    build = _d900_build()
    candidate = build["source_identity"]["player_guid"]
    request = build["request"]
    # Hold both white swings until after the AoE and the clear witness.
    checkpoint = replace(START_PROFILES[1][1], oh_swing_remaining_ms=1500, mh_swing_remaining_ms=1500)
    request["raid"]["parties"][0]["players"][0]["warrior"]["options"]["startingRage"] = checkpoint.rage_current
    template = request["encounter"]["targets"][0]
    template["level"] = 60
    template["stats"][34] = 10_000
    request["encounter"].update(duration=4, targets=[deepcopy(template) for _ in range(2)])
    config = DynamicTargetSemanticsConfigV4(
        target_health=(DynamicTargetHealthV4(0, 10_000, 1 if lethal else 10_000),
                       DynamicTargetHealthV4(1, 10_000, 10_000)),
        idle_advance_horizon_ms=4000,
        attackability_events=(DynamicAttackabilityEventV2(0, 0, 1, not locked),),
        background_damage_events=(BackgroundDamageEventV1(0, 900, 1, "finish", 10_000),) if lethal else (),
    )
    primary, side = guids = ("0xF13000F240276CB6", "0xF13000F244276CB4")
    runtime = DynamicTeamRuntimeV1(
        actors=({"player_guid": candidate, "class": "WARRIOR"},),
        target_health_by_guid={g: hp.current_health for g, hp in zip(guids, config.target_health)},
        target_introduced_at_ms_by_guid={primary: 0, side: 1500},
        authoritative_target_introduction=True,
    )
    seed = 19
    with SimulatorBridgeDynamicV5(_BRIDGE, cwd=_ROOT) as bridge:
        initial = bridge.load_dynamic_v5(request, seed, config, checkpoint)
        branch = CausalBranchBindingV1(
            "gate0", "aoe", "whirlwind", _canonical_sha256(initial.state), seed, 0,
            initial.receipt.environment_generation, config.content_sha256, loaded.provenance.content_sha256,
        )
        adapter = ResponsiveTeamBridgeAdapterV1(
            bridge=bridge, runtime=runtime, loaded_model=loaded, candidate_actor_guid=candidate,
            target_guid_by_index=guids, branch=branch,
        )
        before = bridge.advance()
        _check(before["time_ms"] == 700 and before["target_index"] == 0 and
               before["dynamic_target_semantics"]["targets"][1]["attackable"] is not locked and
               runtime.alive_target_guids() == [primary], "invalid pre-Whirlwind attackability or introduction")
        result = bridge.act(ActionRef(spell_id=1680), attempt_id="early-ww")
        _check(result.casted and result.state["time_ms"] == 700, "early Whirlwind failed")
        hits = adapter.sync_authoritative_damage_prefix()
        native_targets = result.state["dynamic_target_semantics"]["targets"]
        mismatches = sum(adapter.runtime.health[g] != row["current_health"]
                         for g, row in zip(guids, native_targets, strict=True))
        adapter._validate_bridge_target_registry(result.state)
        _check(mismatches == 0, "native and runtime HP differ after Whirlwind")
        _check([hit["target_index"] for hit in hits] == ([0] if locked else [0, 1]) and
               all(hit["spell_id"] == 1680 and hit["applied_damage"] > 0 and
                   hit["runtime_transition"]["target_guid"] == guids[hit["target_index"]]
                   for hit in hits), "unexpected WW target GUIDs or damage")
        side_damage = sum(hit["applied_damage"] for hit in hits if hit["target_index"] == 1)
        introduced = side in adapter.runtime.alive_target_guids()
        _check(introduced is not locked and adapter.runtime.health[side] == 10_000 - side_damage,
               "side introduction or health mismatch")
        if not locked:
            _check(hits[1]["target_introduced_from_authoritative_receipt"], "side was not introduced by WW")
        _check(adapter.runtime.kill_clock_ms is None, "premature clear during WW")
        if locked:
            # Cross the historical introduction at 1500 ms with the native
            # target still locked. Even later white swings must stay primary.
            while True:
                state = bridge.advance()
                later_hits = adapter.sync_authoritative_damage_prefix()
                registry = adapter._validate_bridge_target_registry(state)
                adapter.runtime.advance_to(state["time_ms"])
                _check(all(hit["target_index"] == 0 for hit in later_hits)
                       and 1 not in registry["attackable_alive_target_indices"]
                       and side not in adapter.runtime.alive_target_guids()
                       and adapter.runtime.health[side] == 10_000,
                       "locked target introduced or damaged after Whirlwind")
                if state["finished"]:
                    break
                bridge.wait(config.idle_advance_horizon_ms - state["time_ms"])
            _check(state["time_ms"] >= 1500, "locked target test ended before the historical onset")
        if lethal:
            _check(hits[0]["applied_damage"] == 1 and hits[0]["runtime_transition"]["killed"]
                   and adapter.runtime.alive_target_guids() == [side], "primary death not conserved")
            terminal = bridge.advance()
            finish, = adapter.sync_authoritative_damage_prefix()
            registry = adapter._validate_bridge_target_registry(terminal)
            _check(finish["target_index"] == 1 and finish["applied_damage"] == 10_000 - side_damage
                   and not registry["alive_target_indices"] and adapter.runtime.kill_clock_ms == 900
                   and terminal["finished"], "clear time or side damage not conserved")
        return {"side_guid": side, "side_introduced": introduced, "side_damage": side_damage,
                "primary_damage": hits[0]["applied_damage"], "clear_ms": adapter.runtime.kill_clock_ms,
                "hp_sync_errors": mismatches}


def _wave69_scene(runtime_store: Path | None):
    """Use the D15 compiler, G1 buff context and actual native-inventory baseline."""
    from scripts import development_offline_route_d15_scenarios_v1 as scenes
    from scripts import development_offline_route_d15_environment_smoke_v1 as environment
    from scripts import development_offline_route_d15_native_seed_v1 as native
    from .deployed_contra_runtime_binding_v1 import load_deployed_contra_runtime_binding_v1
    from .offline_route_baseline_program_v1 import (
        CONTRA_NEW, freeze_native_inventory_baseline_programs_from_named_route_v1,
    )

    d6 = scenes.d6
    meta_path = _DATA / f"chronicle_raw/external_api/v1/objects/sha256/15/{_METADATA}.json"
    metadata_bytes = meta_path.read_bytes()
    _check(hashlib.sha256(metadata_bytes).hexdigest() == _METADATA, "unexpected d900 metadata")
    metadata = json.loads(metadata_bytes)
    build = _d900_build()
    d6._exact_build_segment_ref_v1(build)
    registry = scenes.build_route_wave_registry_v1([metadata])
    encounter = d6._find_encounter_v1(registry, d6.PREDECESSOR_ENCOUNTER_ID)
    stage5, = _STAGE5.glob(f"{_D900}.*.jsonl.gz")
    # Skip unrelated waves without decoding their entire event inventories.
    wanted = d6.PREDECESSOR_WAVE_ID.encode()
    with gzip.open(stage5) as stream:
        for line_no, line in enumerate(stream, 1):
            if wanted in line:
                record = json.loads(line)
                if record["wave"]["wave_id"] == d6.PREDECESSOR_WAVE_ID:
                    break
        else:
            raise ValueError("d900 wave69 not found in Stage-5 v2")
    _check(record["wave"]["instance_id"] == _D900 and record["wave"]["encounter_ordinal"] == 69
           and record["wave"]["wave_id"] == d6.PREDECESSOR_WAVE_ID, "wrong Stage-5 record")
    manifest = json.loads((_STAGE5 / "manifest.json").read_bytes())
    component = _component_index(manifest)[_instance_node_id(_D900)]
    membership = d6._source_membership_v1(
        component_id=component, stage5_content_sha256=manifest["content_address"]["sha256"])
    if runtime_store and membership["stage5_content_sha256"] != d6.STAGE5_SHA:
        # Do not claim a held-out split for a different Stage-5 publication.
        membership.update(model_training_held_out=False, split="DEVELOPMENT")
    fixed, case, contract = scenes._compile_wave_v1(
        stage5_path=stage5, line_number=line_no, record=record, metadata=metadata,
        encounter=encounter, exact_build=build, membership=membership)
    request = scenes.request_with_buff_hypothesis_v1(case.request, scenes.NORMAL_SHOUT)
    base = scenes.D15WaveScenarioV1(
        f"d15-wave69-three-medium::{scenes.NORMAL_SHOUT}", d6.PREDECESSOR_WAVE_ID, scenes.NORMAL_SHOUT,
        replace(case, request=request), replace(fixed, request=request), contract, build["source_identity"])
    frozen = environment.controlled_scenario_v1(base, *environment.START_PROFILES[1]).frozen_case_v1()
    authority_path = _RESULTS / "offline-wave-policy-v1/d900-d6-two-wave-campaign-authority-v1.json"
    authority = json.loads(authority_path.read_bytes())
    route = authority["native_route_case"]
    source = route["responsive_case_receipt"]["source"]["route_sources"][0]
    _check(source["wave_id"] == base.wave_id and source["source_membership_evidence"]["component_id"] == component
           and request["encounter"]["targets"] == route["request"]["encounter"]["targets"][:3]
           and frozen["dynamic_config"]["target_health"] == route["dynamic_config"]["target_health"][:3]
           and sorted(actor["player_guid"] for actor in case.actors) == source["observed_exact_trace_actor_guids"]
           and case.dynamic_config.idle_advance_horizon_ms == d6.PREDECESSOR_SOURCE_HORIZON_MS,
           "local wave69 differs from frozen d900 route")
    deployed = load_deployed_contra_runtime_binding_v1(
        _RESULTS / "responsive-team-v4/deployed-contra-runtime-binding-v1.951b8faa.json")
    program = freeze_native_inventory_baseline_programs_from_named_route_v1(
        frozen, metadata=metadata, exact_build=build, source_metadata_artifact_sha256=_METADATA,
        deployed_runtime_binding=deployed)[CONTRA_NEW]
    candidate = {"candidate_id": program.program_id, "role": "SEARCHED", "program": program.to_dict(),
                 "behavior_key": program.behavior_key()}
    restored = native.restore_frozen_d15_native_scene_v1(frozen)
    from scripts.development_offline_route_d12_smoke_v1 import smoke_args_v1
    original = smoke_args_v1(authority_path, authority)
    inputs = {"bridge": _BRIDGE, "simulator_root": _ROOT, "max_decisions": original.max_decisions,
              "original_stage5_content_sha256": d6.STAGE5_SHA,
              "wave_content_sha256": record["content_address"]["sha256"],
              "component_id": component, "stage5_content_sha256": membership["stage5_content_sha256"]}
    if runtime_store:
        inputs.update(runtime_store=runtime_store, result_sha256=original.result_sha256,
                      model_sha256=original.model_sha256)
    return restored, candidate, inputs


def _one_pair(pair: tuple[int, int], *, scene, candidate: dict, inputs: dict) -> dict:
    from scripts import development_offline_route_d15_native_seed_v1 as native
    from .offline_route_baseline_program_v1 import CONTRA_NEW
    from .offline_route_d15_selection_v1 import d15_native_wave_metrics_v1

    row = {"simulator_seed": pair[0], "teammate_seed": pair[1], "hp_sync_checks": 0, "hp_sync_errors": 0}
    loaded = None
    try:
        loaded = native._open_model_v1(inputs, scene) if "runtime_store" in inputs else _teammates()
        with capture_health_sync_v1() as audit:
            try:
                outcome, hits, session, controller, start = native._run_candidate_v1(
                    restored=scene, manifest=candidate, loaded=loaded, runtime_inputs=inputs,
                    simulator_seed=pair[0], teammate_seed=pair[1])
            finally:
                row.update(hp_sync_checks=audit.checks, hp_sync_errors=audit.mismatches)
        _check(audit.checks > 0 and audit.mismatches == 0, "missing or failed native HP synchronization")
        _check(outcome.status is native.ReplayStatusV1.COMPLETE, outcome.invalid_reason or "incomplete replay")
        _check("capture_error" not in hits, hits.get("capture_error", "missing hit ledger"))
        _check(controller == CONTRA_NEW and start["time_ms"] == 0 and start["rage_current"] == 35
               and start["gcd_remaining_ms"] == 700 and start["mh_swing_remaining_ms"] == 900
               and start["oh_swing_remaining_ms"] == 400 and
               [(cd["action"]["spell_id"], cd["ready_in_ms"]) for cd in start["cooldowns"]] == [(23894, 1200)],
               "Contra_new or controlled native start drifted")
        metrics = d15_native_wave_metrics_v1(
            outcome.state, target_indexes=(0, 1, 2), unlock_at_ms=0,
            focal_effective_damage=hits["focal_effective_damage"])
        _check(metrics["successor_cleared"] or outcome.state["time_ms"] == scene.summary["horizon_ms"],
               "right-censored wave ended before its native horizon")
        phenotype = build_successor_execution_phenotype_v1(
            outcome, session.audit_events, successor_unlock_ms=0)
        ww = [hit for hit in hits["first_damage_events"]
              if hit["action"]["spell_id"] == 1680 and hit["time_ms"] == 1000]
        wakes = sum(r.get("responsive_event_count", 0) for r in outcome.receipts)
        _check(wakes > 0 and phenotype["accepted_action_count"] > 0
               and {hit["target_index"] for hit in ww} == {0, 1, 2},
               "wave69 did not exercise responsive teammates and the three-target opening WW")
        row.update(valid=True, responsive_events=wakes, elapsed_ms=outcome.state["time_ms"],
                   accepted_actions=phenotype["accepted_action_count"],
                   side_damage=sum(hit["applied_damage"] for hit in ww if hit["target_index"] != 0))
    except Exception as error:
        row.update(valid=False, error=f"{type(error).__name__}: {error}")
    finally:
        if loaded is not None and "runtime_store" in inputs:
            loaded.model.close()
    return row


def _wave69_panel(seed_count: int, workers: int, runtime_store: Path | None) -> dict:
    from scripts.development_offline_route_d15_campaign_v1 import SELECTION_PAIRS

    scene, candidate, inputs = _wave69_scene(runtime_store)
    pairs = SELECTION_PAIRS[:seed_count]
    if runtime_store:
        provenance = {"training_scope": "D15_ORIGINAL_RUNTIME_STORE", "model_content_sha256": inputs["model_sha256"],
                      "source_artifact_content_sha256": inputs["result_sha256"]}
    else:
        model = _teammates()
        provenance = {**model.provenance.to_wire(), "training_rows": model.model.row_count,
                      "training_wave_id": model.current_source_evidence["training_wave_id"]}
    run = partial(_one_pair, scene=scene, candidate=candidate, inputs=inputs)
    # Fork only inside the isolated Linux CLI worker. No live bridge or SQLite
    # connection exists until each child starts its own independent replay.
    with ProcessPoolExecutor(max_workers=min(workers, seed_count), mp_context=get_context("fork")) as pool:
        rows = list(pool.map(run, pairs))
    valid = sum(r["valid"] for r in rows)
    hp_checks = sum(r["hp_sync_checks"] for r in rows)
    hp_errors = sum(r["hp_sync_errors"] for r in rows)
    # _open_model_v1 verifies the pinned D15 result and model hashes for each
    # pair. A partial run or the locally fitted model can only support smoke.
    original_source = inputs["stage5_content_sha256"] == inputs["original_stage5_content_sha256"]
    full = original_source and "runtime_store" in inputs and valid == len(SELECTION_PAIRS) == 32
    return {"passed": valid == seed_count and hp_errors == 0 and any(r.get("side_damage", 0) > 0 for r in rows),
            "provenance": "full_historical_reproduction" if full else "development_smoke",
            "hp_sync_checks": hp_checks,
            "scenario_id": scene.summary["scenario_id"], "wave_id": scene.summary["wave_id"],
            "controller": candidate["program"]["baseline_id"], "teammate_model": provenance,
            "stage5_content_sha256": inputs["stage5_content_sha256"],
            "original_stage5_content_sha256": inputs["original_stage5_content_sha256"],
            "original_stage5_publication": original_source,
            "wave_content_sha256": inputs["wave_content_sha256"],
            "dynamic_config_sha256": scene.case.dynamic_config.content_sha256,
            "actor_count": len(scene.case.actors), "source_build_identity": scene.summary["source_build_identity"],
            "checkpoint": scene.player_checkpoint.to_wire(), "target_guids": list(scene.case.native_target_guids),
            "valid_seeds": valid, "total_seeds": len(rows), "hp_sync_errors": hp_errors, "seeds": rows}


def _case_7(seed_count: int, workers: int, runtime_store: Path | None) -> dict:
    # The source verifier binds its package root at import time. Set the real
    # addon path before import, without changing the caller's environment.
    command = [sys.executable, "-B", "-m", "o2o_dps.track_a_native_regression_v1",
               "--wave69-worker", "--seed-count", str(seed_count), "--workers", str(workers)]
    if runtime_store:
        command.extend(("--runtime-store", str(Path(runtime_store).resolve())))
    env = os.environ.copy()
    env.setdefault("BOC_CONTRA260817_ROOT", str(_DATA.parent.parent / "Contra_new"))
    process = subprocess.run(command, cwd=_ROOT, env=env, capture_output=True, text=True)
    if process.returncode:
        raise RuntimeError(process.stderr.strip() or f"wave69 worker exited {process.returncode}")
    return json.loads(process.stdout)


def run_gate0_native_regression(*, seed_count: int = 32, workers: int = 16,
                                runtime_store: Path | None = None) -> dict:
    """Verify the live Linux v29 binary. No archived or simulated pass results."""
    if type(seed_count) is not int or not 1 <= seed_count <= 32:
        raise ValueError("seed_count must select 1 to 32 original G1 pairs")
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be a positive integer")
    report = {"schema": "track_a_native_regression/v1", "passed": False,
              "development_only": True, "provenance": "development_smoke",
              "bridge": _BRIDGE.name, "cases": {}}
    try:
        report["bridge_sha256"] = hashlib.sha256(_BRIDGE.read_bytes()).hexdigest()
        _check(report["bridge_sha256"] == _V29_SHA256, "unexpected bridge SHA-256")
    except (OSError, AssertionError) as error:
        return {**report, "error": str(error)}
    cases = (_whirlwind, partial(_whirlwind, locked=True), _case_3, partial(_whirlwind, lethal=True),
             _case_5, _case_6, partial(_case_7, seed_count, workers, runtime_store), _case_8)
    for number, check in enumerate(cases, 1):
        started = perf_counter()
        try:
            result = {"passed": True, **check()}
        except Exception as error:
            result = {"passed": False, "error": f"{type(error).__name__}: {error}"}
        result["seconds"] = round(perf_counter() - started, 3)
        report["cases"][f"case_{number}"] = result
    panel = report["cases"]["case_7"]
    if panel["passed"] and panel.get("provenance") == "full_historical_reproduction":
        report.update(provenance="full_historical_reproduction", development_only=False)
    report["passed"] = all(case["passed"] for case in report["cases"].values())
    return report


def _smoke_encounter(
    *, track_a: bool = False, rage: int = 100, route: bool = False
) -> tuple[dict[str, Any], DynamicTargetSemanticsConfigV4]:
    """Two stationary, non-attacking targets isolate native timing and rage."""
    path = _ROOT / "configs/wowsims/fury_warrior_clean_dual.json"
    request = json.loads(path.read_text(encoding="utf-8"))
    request["simOptions"].update(iterations=1, interactive=True)
    player = request["raid"]["parties"][0]["players"][0]
    player["warrior"]["options"]["startingRage"] = rage
    items = player["equipment"]["items"]
    if track_a:
        # S4 static loadout only. This does not calibrate the missing item procs.
        profile = load_mvp_scenarios_v1()["profiles"]["N_trash"]
        player["race"] = "Race" + profile["race"]
        for slot, index in WOW_SLOT_TO_WOWSIMS_SLOT.items():
            item, enchant = profile["items"][slot - 1], profile["enchants"][slot - 1]
            items[index] = {"id": item, "enchant": enchant} if item else {}
        # Frozen build-7272 talent translation via warrior_talents_to_string.
        # The Turtle-specific Ravager rank lives outside the legacy string.
        player["talentsString"] = "3020502033201-0505000501501005"
        player["warrior"]["options"].update(stance="WarriorStanceBattle", ravagerRank=3)
    else:
        items[12:14] = [{"id": 23041}, {"id": 21180}]
    encounter = request["encounter"]
    encounter.update(duration=30, durationVariation=0, useHealth=True)
    first = encounter["targets"][0]
    first.update(swingSpeed=0, minBaseDamage=0, damageSpread=0, parryHaste=False)
    hp = 1_000_000
    first["stats"][34] = hp
    encounter["targets"].append(deepcopy(first))
    return request, DynamicTargetSemanticsConfigV4(
        target_health=tuple(DynamicTargetHealthV4(i, hp, hp) for i in (0, 1)),
        idle_advance_horizon_ms=30_000,
        attackability_events=(DynamicAttackabilityEventV2(0, 0, 1, False),) if route else (),
        background_damage_events=(
            (BackgroundDamageEventV1(0, 325, 0, "gate0.clear", hp),) if route else ()
        ),
    )


def _native_action(bridge: SimulatorBridgeDynamicV4, action: ActionRef) -> AvailableAction:
    return next(row for row in bridge.actions() if row.action == action)


def _first_press(bridge: SimulatorBridgeDynamicV4, period_ms: int = 100) -> dict[str, Any]:
    bridge.configure_press_clock(period_ms)
    state = bridge.advance()
    _check(state["time_ms"] == 0 and state["press_clock"]["ready"], "missing first press")
    return state


def _next_press(bridge: SimulatorBridgeDynamicV4) -> dict[str, Any]:
    bridge.finish_press()
    state = bridge.advance()
    _check(state["press_clock"]["ready"], "missing subsequent press")
    return state


def _case_3() -> dict[str, Any]:
    rage, whirlwind = ActionRef(spell_id=18499), ActionRef(spell_id=1680)
    with SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT) as bridge:
        request, config = _smoke_encounter()
        bridge.load_dynamic_v4(request, 19, config)
        _first_press(bridge)
        ability = _native_action(bridge, rage)
        _check(ability.legal and ability.triggers_gcd, "18499 missing native GCD flag")
        result = bridge.act(rage)
        gcd_ms = result.state["gcd_remaining_ms"]
        _check(result.casted and result.consumes_decision and gcd_ms == 1500,
               "Berserker Rage must spend 1500ms GCD")
        for t in range(100, 1501, 100):
            state = _next_press(bridge)
            _check(state["time_ms"] == t and _native_action(bridge, whirlwind).legal == (t == 1500),
                   f"Whirlwind GCD availability incorrect at {t}ms")

    # Confirm the D15 compiler also turns a legacy off-GCD label into its own block.
    rows = [
        _native_action_lane_v1({
            "action_ref": action.to_wire(), "lane": lane, "elapsed_ms": elapsed,
            "source_ref": f"gate0:{action.spell_id}",
        })
        for action, lane, elapsed in ((rage, "off_gcd", 0), (whirlwind, "gcd", gcd_ms))
    ]
    blocks = _fragments({"source_ref": "gate0", "actions": rows}, target_index=0)
    spell_ids = [block.gcd_rules[0].action_ref.spell_id for block in blocks]
    _check(spell_ids == [18499, 1680] and all(not b.off_gcd_once for b in blocks),
           "D15 compiled Berserker Rage outside its own GCD block")
    return {"gcd_ms": gcd_ms, "triggers_gcd": ability.triggers_gcd, "d15_gcd_blocks": spell_ids}


def _case_5() -> dict[str, Any]:
    with SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT) as bridge:
        request, config = _smoke_encounter()
        items = request["raid"]["parties"][0]["players"][0]["equipment"]["items"]
        first, second = (ActionRef(item_id=item["id"]) for item in items[12:14])
        bridge.load_dynamic_v4(request, 19, config)
        _first_press(bridge, period_ms=1000)
        _check(_native_action(bridge, second).legal, "slot 14 not initially available")
        activated = bridge.act(first)
        _check(activated.casted and not activated.consumes_decision, "slot 13 failed")
        lock = _native_action(bridge, second)
        rejected = bridge.act(second)
        _check(not rejected.casted and activated.state["press_clock"] == rejected.state["press_clock"],
               "slot 14 was not rejected on the same press")
        _check(not lock.legal and lock.ready_in_ms == 20_000, "missing 20s shared trinket lock")
        for t in range(1000, 20_001, 1000):
            state = _next_press(bridge)
            ready = _native_action(bridge, second)
            _check(state["time_ms"] == t and ready.ready_in_ms == 20_000 - t
                   and ready.legal == (t == 20_000), f"slot 14 lock incorrect at {t}ms")
        _check(bridge.act(second).casted and _native_action(bridge, second).ready_in_ms == 120_000,
               "slot 14 did not start its own cooldown after the shared lock")
        _check(_native_action(bridge, first).ready_in_ms == 100_000, "slot 13 lost its own cooldown")
        return {"slot_13": first.item_id, "slot_14": second.item_id,
                "slot_14_cast_on_first_press": rejected.casted, "shared_cd_ms": lock.ready_in_ms,
                "slot_14_activated_at_ms": state["time_ms"]}


def _case_6() -> dict[str, Any]:
    # Use the first R1-B gap. The native scheduler owns the no-target period,
    # including any GCD remaining after the first target's death.
    gap = load_mvp_scenarios_v1()["scenarios"]["R1-B"]["inter_wave_gaps_ms"][0]
    route = RouteDeathGateConfigV1(gates=(RouteDeathGateV1(0, (0,), (1,), gap_ms=gap),))
    metrics = {}
    for scenario, rage in (("high", 100), ("low", 5), ("predecessor", 35)):
        with SimulatorBridgeDynamicV6(_BRIDGE, cwd=_ROOT) as bridge:
            request, config = _smoke_encounter(rage=rage, route=True)
            load = bridge.load_dynamic_v6(request, 19, config, route)
            _check(load.state["power"]["current"] == rage, f"{scenario} rage reset on load")
            bridge.advance()
            bridge.wait(300)
            before = bridge.advance()
            _check(bridge.route_death_gate_state(before).gates[0].status == ROUTE_GATE_WAITING
                   and before["time_ms"] == 300 and not before["dynamic_target_semantics"]["targets"][1]["attackable"],
                   "wave 2 unlocked early")
            carried = before["power"]["current"]
            whirlwind = ActionRef(spell_id=1680)
            if scenario == "predecessor":
                spent = bridge.act(whirlwind, attempt_id="gate0.ww")
                _check(spent.casted and spent.state["power"]["current"] == carried - 25,
                       "predecessor failed to spend rage")
                carried = spent.state["power"]["current"]
            else:
                _check(carried == 100 if scenario == "high" else rage <= carried < 25,
                       f"{scenario} input was not preserved")
                bridge.wait(25)
            after = bridge.advance()
            gate, = bridge.route_death_gate_receipts(cursor=0).receipts
            targets = after["dynamic_target_semantics"]["targets"]
            idle_ms = after["dynamic_idle_advance"]["total_auto_advanced_ms"]
            idle, = bridge.dynamic_idle_advance_receipts(cursor=0).receipts
            _check(idle.wake_source == "ROUTE_DEATH_GATE_UNLOCK" and idle.status == "ATTACKABILITY_RESTORED"
                   and idle.end_time_ms == gate.fired_at_ms and idle.auto_advanced_duration_ms == idle_ms,
                   "idle receipt does not match the native route unlock")
            _check(gate.status == ROUTE_GATE_APPLIED and gate.triggered_at_ms == 325
                   and gate.fired_at_ms == after["time_ms"] == 325 + gap and idle_ms > 0
                   and targets[0]["dead"] and targets[1]["attackable"] and after["target_index"] == 1,
                   "missing death-gated wave transition")
            _check(carried == after["power"]["current"], f"{scenario} rage reset across wave boundary")
            if scenario == "predecessor":
                ready = _native_action(bridge, whirlwind)
                elapsed = after["time_ms"] - before["time_ms"]
                _check(0 < ready.ready_in_ms == ready.cooldown_duration_ms - elapsed,
                       "predecessor Whirlwind cooldown was reset")
            metrics[scenario] = {"starting_rage": rage, "predecessor_rage": carried,
                                 "successor_rage": after["power"]["current"], "gap_ms": gate.gap_ms,
                                 "unlock_at_ms": gate.unlock_at_ms, "auto_advanced_ms": idle_ms,
                                 "wake_source": idle.wake_source}
    return metrics


def _slam_timing() -> dict[str, int]:
    """Compare completed and canceled Slam with a matched 20% haste control."""
    timings = {}
    for mode in ("normal", "hasted", "canceled"):
        with SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT) as bridge:
            request, config = _smoke_encounter(track_a=True)
            request["raid"]["parties"][0]["players"][0]["equipment"]["items"][12] = {"id": 22954}
            bridge.load_dynamic_v4(request, 19, config)
            state = _first_press(bridge)
            if mode != "normal":
                kiss = bridge.act(ActionRef(item_id=22954))
                _check(kiss.casted, "Kiss haste was not applied")
                state = kiss.state
            deadline = state["mh_swing_remaining_ms"]
            attempt = f"gate0.slam.{mode}"
            slam = bridge.act(ActionRef(spell_id=45961), attempt_id=attempt)
            duration = slam.state["current_cast"]["duration_ms"]
            _check(slam.casted and duration < deadline == slam.state["mh_swing_remaining_ms"],
                   "Slam changed the original main-hand deadline")
            # This seed's Slam does not proc Flurry, so the absolute deadline
            # is unchanged throughout and after the cast.
            for _ in range(26):
                state = _next_press(bridge)
                if mode == "canceled" and state["time_ms"] == 300:
                    stopped = bridge.stop_cast()
                    state = stopped.state
                    _check(stopped.accepted and not state.get("current_cast"), "stop_cast failed")
                _check(state["time_ms"] + state["mh_swing_remaining_ms"] == deadline,
                       f"{mode} Slam moved the pending swing")
            result, = bridge.server_results_since_last_decision([attempt]).events
            if mode == "canceled":
                _check(result.outcome == "CANCELED" and result.damage == 0 and result.time_ms == 300,
                       "canceled Slam did damage or completed")
            else:
                _check(result.damage > 0 and result.time_ms == duration, "Slam result timing drifted")
            timings[f"{mode}_ms"] = result.time_ms
            timings[f"{mode}_swing_ms"] = deadline
    _check(abs(timings["hasted_ms"] * 1.2 - timings["normal_ms"]) <= 1
           and abs(timings["hasted_swing_ms"] * 1.2 - timings["normal_swing_ms"]) <= 1
           and timings["canceled_swing_ms"] == timings["hasted_swing_ms"],
           "Kiss must scale both Slam and the main-hand timer by 20%")
    return timings


def _case_8() -> dict[str, Any]:
    profile = load_mvp_scenarios_v1()["profiles"]["N_trash"]
    metrics: dict[str, Any] = {"profile": "N_trash", "talent_tree": profile["talents_code"],
                               "weapon_id": profile["main_hand"]["item_id"]}
    for skill, secondary, name in ((45961, 12723, "slam"), (1680, 26654, "whirlwind")):
        with SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT) as bridge:
            request, config = _smoke_encounter(track_a=True)
            player = request["raid"]["parties"][0]["players"][0]
            _check(player["equipment"]["items"][14]["id"] == metrics["weapon_id"] == 55127
                   and not player["equipment"]["items"][15] and metrics["talent_tree"] == "21/30/0",
                   "wrong Track A two-handed build")
            bridge.load_dynamic_v4(request, 19, config)
            _check(_first_press(bridge)["stance"] == "BATTLE", "Battle Stance required")
            sweeping = _native_action(bridge, ActionRef(spell_id=12292))
            _check(sweeping.legal and not sweeping.triggers_gcd, "Sweeping must be off-GCD")
            result = bridge.act(sweeping.action)
            aura = next(row for row in result.state["auras"] if row["action"].get("spell_id") == 12292)
            _check(result.casted and not result.consumes_decision and result.state["gcd_remaining_ms"] == 0
                   and result.state["power"]["current"] == 70 and aura["stacks"] == 5
                   and aura["remaining_ms"] == 10_000 and _native_action(bridge, sweeping.action).ready_in_ms == 30_000,
                   "invalid v29 Sweeping Strikes cost, stacks or timing")
            if skill == 1680:
                switch = bridge.act(ActionRef(spell_id=2458))
                retained = switch.state["power"]["current"]
                _check(switch.casted and switch.state["stance"] == "BERSERKER" and retained == 25,
                       "Tactical Mastery did not retain 25 rage")
                metrics["retained_rage"] = retained
            action = ActionRef(spell_id=skill)
            attempt = f"gate0.{name}"
            hit = bridge.act(action, attempt_id=attempt)
            _check(hit.casted and hit.state["time_ms"] == 0, f"{name} must start on the Sweeping press")
            if skill == 45961:
                for _ in range(26):
                    _next_press(bridge)
            event, = bridge.server_results_since_last_decision([attempt]).events
            _check(event.action == action and event.attempt_id == attempt and event.damage > 0,
                   f"missing native {name} result")
            # A white hit can also produce 12723. Bind the copies to the
            # server-confirmed result time of this specific attack.
            copies = [row for row in bridge.dynamic_candidate_damage_receipts().receipts
                      if row.action.spell_id == secondary and row.time_ms == event.time_ms
                      and row.applied_damage > 0]
            targets = [row.target_index for row in copies]
            _check(targets == ([1] if skill == 45961 else [1, 0]), f"missing {name} Sweeping copies")
            metrics[name] = {"result_ms": event.time_ms, "secondary_spell_id": secondary,
                             "secondary_hits": len(copies), "secondary_targets": targets}
    metrics["slam_timing"] = _slam_timing()
    return metrics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-count", type=int, default=32)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--runtime-store", type=Path, help="Original formal-d-white6603-v7.sqlite3")
    parser.add_argument("--wave69-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.wave69_worker:
        print(json.dumps(_wave69_panel(args.seed_count, args.workers, args.runtime_store), allow_nan=False))
        return 0
    report = run_gate0_native_regression(
        seed_count=args.seed_count, workers=args.workers, runtime_store=args.runtime_store)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
