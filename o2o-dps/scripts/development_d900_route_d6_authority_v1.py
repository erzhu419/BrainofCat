"""Build the frozen d900 D6 two-wave campaign authority.

The large Chronicle Stage-5 partition stays where this builder runs.  The
output contains only the exact simulator request, dynamic route environment,
responsive actor metadata, one route template, and the 1+256 successor
program manifests consumed by ``development_offline_route_d6_remote_v1``.
It does not execute any simulator seed.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1, SKIP_PLAN
from o2o_dps.chronicle_external_compact_target_reducer_v1 import (
    reduce_external_team_wave_record,
)
from o2o_dps.offline_route_cell_compile_v1 import (
    compile_d5_plus_stage5_route_cells_v1,
)
from o2o_dps.offline_route_cooldown_opportunity_v1 import (
    OfflineRouteCooldownResourceV1,
    RouteCooldownOpportunityV1,
)
from o2o_dps.offline_route_d6_selection_v1 import (
    build_d6_two_wave_selection_contract_v1,
)
from o2o_dps.offline_route_native_case_v1 import (
    CompiledResponsiveRouteNativeCaseV1,
    compile_responsive_route_native_case_v1,
)
from o2o_dps.offline_route_program_v1 import (
    FrozenResponsiveRouteCellV1,
    FrozenResponsiveRouteProgramV1,
    strip_route_owned_actions_v1,
)
from o2o_dps.offline_team_wave_policy_v1 import (
    compile_offline_team_wave_feedback_policy_v1,
    load_offline_team_wave_record_v1,
)
from o2o_dps.offline_wave_d6_candidate_panel_v1 import (
    DEFAULT_CANDIDATE_BUDGET,
    build_d6_single_wave_candidate_panel_v1,
)
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
)
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.upper_kara_compact_encounter_model_v1 import (
    build_compact_encounter_development_model_v1,
)
from o2o_dps.upper_kara_responsive_incantagos_case_v1 import (
    CompiledResponsiveIncantagosCaseV1,
    compile_responsive_trash_case_v1,
)
from o2o_dps.upper_kara_route_wave_registry_v1 import (
    build_route_wave_registry_v1,
)
from o2o_dps.upper_kara_target_universe_audit_v1 import (
    audit_upper_kara_target_universe_v1,
)
from o2o_dps.upper_kara_trash_dynamic_v4_adapter_v1 import (
    OBSERVED_ONSET_UNTIL_SIM_DEATH,
    compile_resolved_nonboss_trash_dynamic_v4_case_v1,
)
from o2o_dps.upper_kara_trash_target_contract_v1 import (
    build_upper_kara_nonboss_trash_actionability_contract_v1,
    resolve_upper_kara_nonboss_trash_target_universe_v1,
)
from scripts.development_d900_v6_followup_plan_v1 import (
    COMPONENT,
    STAGE5_SHA,
)
from scripts import development_offline_route_d6_remote_v1 as remote


JSONMap = dict[str, Any]

SCHEMA = "development_d900_route_d6_authority_builder/v1"
NATIVE_CASE_SCHEMA = f"{SCHEMA}/native_route_case"
NATIVE_CASE_STATUS = "EXECUTION_READY_DEVELOPMENT_ONLY"

INSTANCE_ID = "d900a97b-b53e-4444-943b-3e0f2be8d477"
FOCAL_GUID = "0x0000000000576754"
PREDECESSOR_ENCOUNTER_ID = "02829cd0-85c3-4b6f-adba-059398e6ae14"
SUCCESSOR_ENCOUNTER_ID = "2accf012-8c67-48f1-bec8-6766ded4d3f4"
PREDECESSOR_WAVE_ID = f"{PREDECESSOR_ENCOUNTER_ID}:external-v2-wave:1"
SUCCESSOR_WAVE_ID = f"{SUCCESSOR_ENCOUNTER_ID}:external-v2-wave:1"

PREDECESSOR_SOURCE_HORIZON_MS = 15_531
SUCCESSOR_SOURCE_HORIZON_MS = 6_109
SUCCESSOR_SOURCE_START_MS = 25_906
OBSERVED_INTER_WAVE_GAP_MS = 10_375
ROUTE_HORIZON_MS = SUCCESSOR_SOURCE_START_MS + SUCCESSOR_SOURCE_HORIZON_MS

D5_WINNER_ID = "d5-searched-185"
KOTS = ActionRef(item_id=22_954)
KOTS_RESOURCE_ID = "trinket.kiss_of_the_spider"
KOTS_SCHEDULE_ID = "d900-d6-kots-wave69-opportunity-v1"
ROUTE_PROGRAM_ID = "d900-d6-wave69-wave70-route-template-v1"
WAVE70_RETENTION_ID = "d900-wave70-pi-d-retention-kots-stripped-v1"

ARMOR_HYPOTHESES = (0, 1_721, 1_961, 2_861, 3_761, 4_211)
SELECTED_ARMOR = 1_721
TARGET_LEVEL = 60
CHARGE_SPELL_ID = 11_578
CHARGE_PAIR_MAX_MS = 10_000
FRESH_PULL_CHARGE_START_MAX_MS = 3_000


class D900RouteD6AuthorityV1Error(ValueError):
    """The pinned d900 evidence cannot reproduce the D6 authority."""


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise D900RouteD6AuthorityV1Error(f"{label} must be an object")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise D900RouteD6AuthorityV1Error(f"{label} must be nonempty text")
    return value.strip()


def _json(path: str | Path) -> JSONMap:
    source = Path(path)
    value = json.loads(source.read_text(encoding="utf-8"))
    return dict(_mapping(value, str(source)))


def _successful_fresh_pull_charge_evidence_v1(
    wave_record: Mapping[str, Any],
    *,
    expected_wave_id: str,
) -> JSONMap:
    """Bind one route fresh pull to an observed focal Charge START->GO.

    Chronicle has no Charge damage result.  For this actual d900 route, a
    direct focal START paired to a direct GO for the same spell and target is
    the accepted-completion witness.  A START by itself never grants the
    simulator-only fresh-pull state.
    """

    wave = _mapping(wave_record.get("wave"), "team-wave wave identity")
    if wave.get("wave_id") != expected_wave_id:
        raise D900RouteD6AuthorityV1Error(
            f"fresh-pull evidence expected wave {expected_wave_id!r}"
        )
    players = wave_record.get("players")
    if not isinstance(players, list):
        raise D900RouteD6AuthorityV1Error(
            "fresh-pull evidence lacks player records"
        )
    focal_rows = []
    for raw_player in players:
        player = _mapping(raw_player, "team-wave player")
        identity = _mapping(player.get("player"), "team-wave player identity")
        guid = identity.get("guid")
        if isinstance(guid, str) and guid.casefold() == FOCAL_GUID.casefold():
            focal_rows.append(player)
    if len(focal_rows) != 1:
        raise D900RouteD6AuthorityV1Error(
            "fresh-pull evidence requires exactly one focal player record"
        )

    transitions = focal_rows[0].get("prefix_transitions")
    if not isinstance(transitions, list):
        raise D900RouteD6AuthorityV1Error(
            "fresh-pull evidence lacks focal prefix transitions"
        )
    pending: dict[str, list[JSONMap]] = {}
    successful: list[JSONMap] = []
    charge_fail_count = 0
    prior_order: tuple[int, ...] | None = None
    for position, raw_transition in enumerate(transitions):
        transition = _mapping(
            raw_transition, f"focal prefix transition[{position}]"
        )
        order_raw = transition.get("order_key")
        if (
            not isinstance(order_raw, list)
            or not order_raw
            or any(
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
                for value in order_raw
            )
        ):
            raise D900RouteD6AuthorityV1Error(
                "fresh-pull evidence has an invalid transition order"
            )
        order = tuple(order_raw)
        if prior_order is not None and order <= prior_order:
            raise D900RouteD6AuthorityV1Error(
                "fresh-pull evidence transitions are not strictly ordered"
            )
        prior_order = order
        if (
            transition.get("feature_cutoff_is_strict_prefix") is not True
            or transition.get("current_event_present_in_state_before") is not False
            or transition.get("future_outcomes_in_state_before") is not False
        ):
            raise D900RouteD6AuthorityV1Error(
                "fresh-pull Charge evidence weakened its strict-prefix boundary"
            )
        label = _mapping(
            transition.get("current_event_label"),
            "fresh-pull current_event_label",
        )
        spell = _mapping(label.get("spell"), "fresh-pull spell")
        if spell.get("id") != CHARGE_SPELL_ID:
            continue
        if (
            label.get("source_lane") != "FRIENDLY_PLAYER"
            or label.get("attribution_kind") != "DIRECT_FRIENDLY_PLAYER"
        ):
            continue
        event_type = label.get("event_type")
        if event_type not in {"START", "GO", "FAIL"}:
            raise D900RouteD6AuthorityV1Error(
                "Charge evidence has an unsupported action event type"
            )
        state = _mapping(
            transition.get("state_before"), "fresh-pull state_before"
        )
        elapsed_ms = state.get("wave_elapsed_ms")
        if (
            isinstance(elapsed_ms, bool)
            or not isinstance(elapsed_ms, int)
            or elapsed_ms < 0
        ):
            raise D900RouteD6AuthorityV1Error(
                "Charge evidence lacks a valid wave_elapsed_ms"
            )
        target = _mapping(label.get("target"), "fresh-pull Charge target")
        target_guid = target.get("guid")
        if not isinstance(target_guid, str) or not target_guid:
            raise D900RouteD6AuthorityV1Error(
                "Charge evidence lacks an exact target GUID"
            )
        if target.get("voting_enemy_target") is not True:
            raise D900RouteD6AuthorityV1Error(
                "Charge fresh-pull evidence must target a voting enemy"
            )
        evidence_row = {
            "elapsed_ms": elapsed_ms,
            "order_key": list(order),
            "target_guid": target_guid,
        }
        queue = pending.setdefault(target_guid, [])
        if event_type == "START":
            queue.append(evidence_row)
            continue
        if event_type == "FAIL":
            charge_fail_count += 1
            if queue:
                queue.pop(0)
            continue
        if not queue:
            continue
        start = queue.pop(0)
        elapsed_delta = elapsed_ms - start["elapsed_ms"]
        if 0 <= elapsed_delta <= CHARGE_PAIR_MAX_MS:
            successful.append(
                {
                    "start": start,
                    "go": evidence_row,
                    "start_to_go_ms": elapsed_delta,
                }
            )

    fresh_pairs = [
        pair
        for pair in successful
        if pair["start"]["elapsed_ms"] <= FRESH_PULL_CHARGE_START_MAX_MS
    ]
    if charge_fail_count or len(fresh_pairs) != 1:
        raise D900RouteD6AuthorityV1Error(
            "actual d900 fresh pull requires exactly one successful early "
            "Charge START->GO pair and no Charge FAIL"
        )
    pair = fresh_pairs[0]
    return {
        "schema": f"{SCHEMA}/successful_fresh_pull_charge_evidence",
        "wave_id": expected_wave_id,
        "player_guid": FOCAL_GUID,
        "charge_spell_id": CHARGE_SPELL_ID,
        "client_start_observed": True,
        "server_go_observed": True,
        "charge_fail_observed": False,
        "same_target_pair_observed": True,
        "successful_charge_observed": True,
        "fresh_pull_observed": True,
        "pair": pair,
    }


def _require_fresh_pull_evidence_v1(
    evidence: Mapping[str, Any],
    *,
    expected_wave_id: str,
    label: str,
) -> JSONMap:
    value = dict(_mapping(evidence, label))
    if (
        value.get("schema")
        != f"{SCHEMA}/successful_fresh_pull_charge_evidence"
        or value.get("wave_id") != expected_wave_id
        or str(value.get("player_guid", "")).casefold()
        != FOCAL_GUID.casefold()
        or value.get("charge_spell_id") != CHARGE_SPELL_ID
        or value.get("client_start_observed") is not True
        or value.get("server_go_observed") is not True
        or value.get("charge_fail_observed") is not False
        or value.get("same_target_pair_observed") is not True
        or value.get("successful_charge_observed") is not True
        or value.get("fresh_pull_observed") is not True
    ):
        raise D900RouteD6AuthorityV1Error(
            f"{label} does not prove a successful actual-route fresh-pull Charge"
        )
    return deepcopy(value)


def _frozen_d5_winner_v1(d5_selection: Mapping[str, Any]) -> JSONMap:
    receipt = _mapping(
        d5_selection.get("selection_receipt"), "D5 selection_receipt"
    )
    winner = dict(
        _mapping(receipt.get("frozen_candidate"), "D5 frozen_candidate")
    )
    if winner.get("candidate_id") != D5_WINNER_ID:
        raise D900RouteD6AuthorityV1Error(
            f"D5 winner must be {D5_WINNER_ID!r}"
        )
    return winner


def _exact_build_segment_ref_v1(exact_build: Mapping[str, Any]) -> str:
    source = _mapping(exact_build.get("source_identity"), "source_identity")
    valid_from = _mapping(
        exact_build.get("source_valid_from"), "source_valid_from"
    )
    if (
        source.get("instance_id") != INSTANCE_ID
        or str(source.get("player_guid", "")).casefold()
        != FOCAL_GUID.casefold()
        or valid_from.get("encounter_id") != PREDECESSOR_ENCOUNTER_ID
        or exact_build.get("historical_runtime_executable") is not True
    ):
        raise D900RouteD6AuthorityV1Error(
            "exact build does not bind the pinned d900 focal route"
        )
    segment_id = _text(source.get("build_segment_id"), "build_segment_id")
    return (
        f"exact-build-segment:{INSTANCE_ID}:"
        f"{FOCAL_GUID.casefold()}:{segment_id}"
    )


def _find_encounter_v1(registry: Mapping[str, Any], encounter_id: str) -> JSONMap:
    instances = registry.get("instances")
    if not isinstance(instances, list):
        raise D900RouteD6AuthorityV1Error("route registry lacks instances")
    matches: list[Mapping[str, Any]] = []
    for raw_instance in instances:
        instance = _mapping(raw_instance, "route registry instance")
        if instance.get("instance_id") != INSTANCE_ID:
            continue
        encounters = instance.get("encounters")
        if not isinstance(encounters, list):
            raise D900RouteD6AuthorityV1Error(
                "route registry instance lacks encounters"
            )
        matches.extend(
            _mapping(row, "route registry encounter")
            for row in encounters
            if isinstance(row, Mapping) and row.get("encounter_id") == encounter_id
        )
    if len(matches) != 1:
        raise D900RouteD6AuthorityV1Error(
            f"expected exactly one registry encounter {encounter_id!r}"
        )
    return deepcopy(dict(matches[0]))


def _source_membership_v1(
    *, component_id: str, stage5_content_sha256: str
) -> JSONMap:
    return {
        "component_id": _text(component_id, "component_id"),
        "split": "VALIDATION",
        "model_training_held_out": True,
        "stage5_content_sha256": _text(
            stage5_content_sha256, "stage5_content_sha256"
        ),
        "heldout_performance_evidence_eligible": False,
        "comparison_authorized": False,
    }


def _build_responsive_wave_case_v1(
    *,
    stage5_path: str | Path,
    metadata: Mapping[str, Any],
    exact_build: Mapping[str, Any],
    encounter: Mapping[str, Any],
    wave_record: Mapping[str, Any],
    wave_id: str,
    source_membership_evidence: Mapping[str, Any],
) -> CompiledResponsiveIncantagosCaseV1:
    """Rebuild one exact-registry nonboss case; target count may be any N>=1."""

    encounter_id = _text(encounter.get("encounter_id"), "encounter_id")
    reduction = reduce_external_team_wave_record(
        stage5_path,
        instance_id=INSTANCE_ID,
        encounter_id=encounter_id,
        wave_id=wave_id,
    )
    audit = audit_upper_kara_target_universe_v1(
        encounter,
        reduction,
        metadata_units=_mapping(metadata.get("units"), "metadata.units"),
        metadata_players=_mapping(
            metadata.get("players"), "metadata.players"
        ),
    )
    resolution = resolve_upper_kara_nonboss_trash_target_universe_v1(
        encounter, audit
    )
    actionability = build_upper_kara_nonboss_trash_actionability_contract_v1(
        resolution
    )
    compact = build_compact_encounter_development_model_v1(
        encounter,
        reduction,
        resolution,
        model_id=f"d900-d6-nonboss-route::{wave_id}",
        focal_player_guid=FOCAL_GUID,
        armor_hypotheses=ARMOR_HYPOTHESES,
    )
    occurrence_ids = actionability.get("full_environment_occurrence_ids")
    if not isinstance(occurrence_ids, list) or not occurrence_ids:
        raise D900RouteD6AuthorityV1Error(
            "generic trash actionability has no native occurrences"
        )
    horizon_ms = encounter.get("duration_ms")
    if isinstance(horizon_ms, bool) or not isinstance(horizon_ms, int):
        raise D900RouteD6AuthorityV1Error(
            "registry encounter duration_ms must be an integer"
        )
    fixed = compile_resolved_nonboss_trash_dynamic_v4_case_v1(
        compact,
        actionability,
        _mapping(exact_build.get("request"), "exact_build.request"),
        selected_armor_by_occurrence_id={
            _text(value, "occurrence_id"): SELECTED_ARMOR
            for value in occurrence_ids
        },
        horizon_ms=horizon_ms,
        target_level=TARGET_LEVEL,
        attackability_mode=OBSERVED_ONSET_UNTIL_SIM_DEATH,
    )
    return compile_responsive_trash_case_v1(
        fixed,
        wave_record,
        source_membership_evidence=source_membership_evidence,
    )


def _require_native_order_v1(
    policy: Any,
    responsive_case: CompiledResponsiveIncantagosCaseV1,
    *,
    target_offset: int,
) -> OfflineWaveRuntimeBindingV1:
    source = tuple(guid.casefold() for guid in policy.source_target_guids)
    native = tuple(guid.casefold() for guid in responsive_case.native_target_guids)
    if source != native:
        raise D900RouteD6AuthorityV1Error(
            "Pi_D source-target order differs from the native registry"
        )
    return OfflineWaveRuntimeBindingV1(
        runtime_wave_id=policy.source_wave_id,
        source_target_guids=policy.source_target_guids,
        target_indexes=tuple(
            range(target_offset, target_offset + len(policy.source_target_guids))
        ),
    )


def _compile_adjacent_route_cells_v1(
    *,
    d5_winner: Mapping[str, Any],
    first_record: Mapping[str, Any],
    second_record: Mapping[str, Any],
    first_case: CompiledResponsiveIncantagosCaseV1,
    second_case: CompiledResponsiveIncantagosCaseV1,
    build_segment_ref: str,
) -> Any:
    first_policy = compile_offline_team_wave_feedback_policy_v1(
        first_record,
        player_guid=FOCAL_GUID,
        build_segment_ref=build_segment_ref,
        encounter_name="Upper Tower of Karazhan d900 wave69",
    )
    first_binding = _require_native_order_v1(
        first_policy, first_case, target_offset=0
    )
    second_policy = compile_offline_team_wave_feedback_policy_v1(
        second_record,
        player_guid=FOCAL_GUID,
        build_segment_ref=build_segment_ref,
        encounter_name="Upper Tower of Karazhan d900 wave70",
    )
    second_indexes = _require_native_order_v1(
        second_policy,
        second_case,
        target_offset=len(first_case.native_target_guids),
    ).target_indexes
    return compile_d5_plus_stage5_route_cells_v1(
        d5_winner,
        d5_runtime_binding=first_binding,
        next_team_wave_record=second_record,
        next_player_guid=FOCAL_GUID,
        next_build_segment_ref=build_segment_ref,
        next_runtime_target_indexes=second_indexes,
        expected_d5_candidate_id=D5_WINNER_ID,
        next_program_id="d900-wave70-pi-d-guide-v1",
        next_policy_id="chronicle.pi_d.d900.wave70.route-guide-v1",
        next_encounter_name="Upper Tower of Karazhan d900 wave70",
        expected_next_wave_id=SUCCESSOR_WAVE_ID,
        action_max_lateness_ms=500,
    )


def _source_route_timing_v1(
    first_encounter: Mapping[str, Any],
    second_encounter: Mapping[str, Any],
) -> JSONMap:
    first_start = first_encounter.get("route_start_offset_ms")
    second_start = second_encounter.get("route_start_offset_ms")
    targets = first_encounter.get("targets")
    if (
        isinstance(first_start, bool)
        or not isinstance(first_start, int)
        or isinstance(second_start, bool)
        or not isinstance(second_start, int)
        or not isinstance(targets, list)
        or not targets
    ):
        raise D900RouteD6AuthorityV1Error(
            "registry route timing fields are incomplete"
        )
    deaths = []
    for raw in targets:
        row = _mapping(raw, "predecessor target")
        death = row.get("death_offset_ms")
        if isinstance(death, bool) or not isinstance(death, int):
            raise D900RouteD6AuthorityV1Error(
                "every predecessor target needs an observed death offset"
            )
        deaths.append(death)
    successor_start = second_start - first_start
    predecessor_all_dead = max(deaths)
    gap = successor_start - predecessor_all_dead
    successor_horizon = second_encounter.get("duration_ms")
    observed = {
        "predecessor_all_dead_ms": predecessor_all_dead,
        "successor_source_start_ms": successor_start,
        "observed_inter_wave_gap_ms": gap,
        "successor_source_horizon_ms": successor_horizon,
    }
    expected = {
        "predecessor_all_dead_ms": PREDECESSOR_SOURCE_HORIZON_MS,
        "successor_source_start_ms": SUCCESSOR_SOURCE_START_MS,
        "observed_inter_wave_gap_ms": OBSERVED_INTER_WAVE_GAP_MS,
        "successor_source_horizon_ms": SUCCESSOR_SOURCE_HORIZON_MS,
    }
    if observed != expected:
        raise D900RouteD6AuthorityV1Error(
            f"actual d900 wave69->wave70 timing drifted: {observed!r}"
        )
    return observed


def _kots_resource_v1(
    predecessor: SearchedWaveProgramV1,
    *,
    predecessor_wave_id: str,
) -> OfflineRouteCooldownResourceV1:
    rows = tuple(
        step
        for step in predecessor.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
        and step.action_ref == KOTS
    )
    if len(rows) != 1:
        raise D900RouteD6AuthorityV1Error(
            "frozen D5 winner must contain exactly one explicit KOTS action"
        )
    step = rows[0]
    if step.at_or_after_ms != 4_515 or step.max_lateness_ms != 250:
        raise D900RouteD6AuthorityV1Error(
            "frozen D5 KOTS opportunity drifted from 4515..4765 ms"
        )
    return OfflineRouteCooldownResourceV1(
        resource_id=KOTS_RESOURCE_ID,
        opportunities=(
            RouteCooldownOpportunityV1(
                opportunity_id="d900-wave69-kots-4515-4765",
                wave_id=predecessor_wave_id,
                action_ref=KOTS,
                window_start_ms=step.at_or_after_ms,
                window_end_ms=step.at_or_after_ms + step.max_lateness_ms,
                guard=ObservableCausalGuardV1(
                    live_target_count_gte=1,
                    false_semantics=SKIP_PLAN,
                ),
            ),
        ),
    )


def _program_has_action_v1(
    program: SearchedWaveProgramV1, action: ActionRef
) -> bool:
    if any(
        step.kind is SearchedWaveStepKindV1.ACTION
        and step.action_ref == action
        for step in program.steps
    ):
        return True
    action_keys = {
        "item.kiss_of_the_spider"
    }
    return bool(
        action_keys
        & set(
            (
                *program.tail_gcd_priority,
                *program.tail_queue_priority,
                *program.tail_off_gcd_once,
            )
        )
    )


def _route_template_and_panel_v1(adjacent: Any) -> tuple[
    FrozenResponsiveRouteProgramV1, JSONMap, JSONMap
]:
    first_cell = adjacent.first_cell
    second_cell = adjacent.next_wave.cell
    if (
        first_cell.wave_id != PREDECESSOR_WAVE_ID
        or second_cell.wave_id != SUCCESSOR_WAVE_ID
    ):
        raise D900RouteD6AuthorityV1Error(
            "adjacent cells differ from actual d900 wave69->wave70"
        )
    resource = _kots_resource_v1(
        first_cell.searched_program,
        predecessor_wave_id=first_cell.wave_id,
    )
    first_program = strip_route_owned_actions_v1(
        first_cell.searched_program,
        (KOTS,),
        new_program_id="d900-wave69-d5-searched-185-kots-stripped-v1",
    )
    retention_program = strip_route_owned_actions_v1(
        second_cell.searched_program,
        (KOTS,),
        new_program_id=WAVE70_RETENTION_ID,
    )
    if _program_has_action_v1(first_program, KOTS) or _program_has_action_v1(
        retention_program, KOTS
    ):
        raise AssertionError("route-owned KOTS remains in a wave program")
    route = FrozenResponsiveRouteProgramV1(
        route_program_id=ROUTE_PROGRAM_ID,
        source_refs=(
            SCHEMA,
            D5_WINNER_ID,
            adjacent.next_wave.source_policy.policy_id,
        ),
        cells=(
            replace(first_cell, searched_program=first_program),
            replace(second_cell, searched_program=retention_program),
        ),
        route_owned_action_refs=(KOTS,),
        cooldown_resources=(resource,),
    )
    panel = build_d6_single_wave_candidate_panel_v1(
        retention_program,
        horizon_ms=SUCCESSOR_SOURCE_HORIZON_MS,
        candidate_budget=DEFAULT_CANDIDATE_BUDGET,
    )
    if any(
        _program_has_action_v1(
            _program_from_manifest_v1(manifest), KOTS
        )
        for manifest in panel["manifests"]
    ):
        raise AssertionError("a D6 successor candidate reacquired route-owned KOTS")
    retention = {
        "candidate_id": retention_program.program_id,
        "behavior_key": retention_program.behavior_key(),
        "program": retention_program.to_dict(),
    }
    return route, panel, retention


def _program_from_manifest_v1(manifest: Mapping[str, Any]) -> SearchedWaveProgramV1:
    from o2o_dps.offline_wave_searched_program_v1 import (
        searched_wave_program_from_dict_v1,
    )

    return searched_wave_program_from_dict_v1(
        _mapping(manifest.get("program"), "candidate program")
    )


def serialize_native_route_case_v1(
    compiled: CompiledResponsiveRouteNativeCaseV1,
    *,
    route_cooldown_schedule_id: str,
) -> JSONMap:
    """Serialize only inputs needed to restore a fresh native route lane."""

    case = compiled.case
    config = case.dynamic_config
    health_by_guid = {
        guid: config.target_health[index].current_health
        for index, guid in enumerate(case.native_target_guids)
    }
    payload: JSONMap = {
        "schema": NATIVE_CASE_SCHEMA,
        "status": NATIVE_CASE_STATUS,
        "native_execution_ready": compiled.native_execution_ready,
        "request": deepcopy(case.request),
        "dynamic_config": config.to_wire(),
        "route_gates": compiled.route_gates.to_wire(),
        "actor_lifecycle": compiled.actor_lifecycle.to_wire(),
        "actors": [deepcopy(dict(row)) for row in case.actors],
        "runtime_initialization": {
            "target_health_by_guid": health_by_guid,
            "target_introduced_at_ms_by_guid": dict(
                case.target_introduced_at_ms_by_guid
            ),
            "authoritative_target_introduction": True,
            "candidate_player_guid": case.candidate_player_guid,
            "teammate_player_guids": list(case.teammate_player_guids),
        },
        "occurrence_index_registry": [
            row.to_dict() for row in compiled.occurrence_index_registry
        ],
        "route_template": compiled.route_program.to_dict(),
        "route_cooldown_schedule_id": route_cooldown_schedule_id,
        "source_wave_start_offsets_ms_descriptive_only": list(
            compiled.source_wave_start_offsets_ms
        ),
        "dependent_wave_start": compiled.dependent_wave_start.to_dict(),
        "compile_receipt": deepcopy(compiled.receipt),
        "responsive_case_receipt": deepcopy(case.receipt),
        "contracts": {
            "candidate_successor_program_substituted_per_lane": True,
            "predecessor_program_frozen": True,
            "route_cooldown_schedule_frozen": True,
            "one_native_environment_per_seed_lane": True,
            "fixed_background_damage_used": False,
            "comparison_authorized": False,
            "deployment_authorized": False,
        },
    }
    return validate_native_route_case_authority_v1(payload)


def validate_native_route_case_authority_v1(
    value: Mapping[str, Any],
) -> JSONMap:
    raw = _mapping(value, "native route case authority")
    if (
        raw.get("schema") != NATIVE_CASE_SCHEMA
        or raw.get("status") != NATIVE_CASE_STATUS
        or raw.get("native_execution_ready") is not True
    ):
        raise D900RouteD6AuthorityV1Error(
            "native route case is not execution-ready D6 authority"
        )
    dynamic = _mapping(raw.get("dynamic_config"), "dynamic_config")
    if dynamic.get("background_damage_events") != []:
        raise D900RouteD6AuthorityV1Error(
            "native D6 authority must not contain fixed background damage"
        )
    gates = _mapping(raw.get("route_gates"), "route_gates")
    if gates.get("initial_fresh_pull") is not True:
        raise D900RouteD6AuthorityV1Error(
            "actual d900 route must explicitly arm the initial fresh pull"
        )
    gate_rows = gates.get("gates")
    if not isinstance(gate_rows, list) or len(gate_rows) != 1:
        raise D900RouteD6AuthorityV1Error(
            "native D6 authority requires exactly one route gate"
        )
    gate = _mapping(gate_rows[0], "route gate")
    if (
        gate.get("gap_ms") != OBSERVED_INTER_WAVE_GAP_MS
        or gate.get("successor_horizon_ms") != SUCCESSOR_SOURCE_HORIZON_MS
        or gate.get("successor_fresh_pull") is not True
    ):
        raise D900RouteD6AuthorityV1Error(
            "native route gate timing/fresh-pull binding differs from "
            "wave69->wave70 authority"
        )
    route = _mapping(raw.get("route_template"), "route_template")
    cells = route.get("cells")
    if (
        route.get("route_program_id") != ROUTE_PROGRAM_ID
        or not isinstance(cells, list)
        or len(cells) != 2
        or [row.get("wave_id") for row in cells if isinstance(row, Mapping)]
        != [PREDECESSOR_WAVE_ID, SUCCESSOR_WAVE_ID]
    ):
        raise D900RouteD6AuthorityV1Error("native route template drifted")
    runtime = _mapping(raw.get("runtime_initialization"), "runtime_initialization")
    health = _mapping(runtime.get("target_health_by_guid"), "target health")
    introductions = _mapping(
        runtime.get("target_introduced_at_ms_by_guid"), "target introductions"
    )
    if (
        not health
        or set(health) != set(introductions)
        or runtime.get("authoritative_target_introduction") is not True
    ):
        raise D900RouteD6AuthorityV1Error(
            "native route runtime target registries differ"
        )
    # Also prove the compact document can be emitted before a remote campaign.
    return json.loads(
        json.dumps(raw, ensure_ascii=False, allow_nan=False)
    )


def assemble_d6_campaign_authority_v1(
    *,
    first_case: CompiledResponsiveIncantagosCaseV1,
    second_case: CompiledResponsiveIncantagosCaseV1,
    adjacent_cells: Any,
    source_timing: Mapping[str, Any],
    selection_seed_pairs: Sequence[object],
    heldout_seed_pairs: Sequence[object],
    campaign_id: str,
    initial_charge_evidence: Mapping[str, Any],
    successor_charge_evidence: Mapping[str, Any],
) -> JSONMap:
    """Freeze route ownership, 256 variants, cohorts, and native environment."""

    timing = dict(_mapping(source_timing, "source_timing"))
    if timing != {
        "predecessor_all_dead_ms": PREDECESSOR_SOURCE_HORIZON_MS,
        "successor_source_start_ms": SUCCESSOR_SOURCE_START_MS,
        "observed_inter_wave_gap_ms": OBSERVED_INTER_WAVE_GAP_MS,
        "successor_source_horizon_ms": SUCCESSOR_SOURCE_HORIZON_MS,
    }:
        raise D900RouteD6AuthorityV1Error("source route timing drifted")
    if (
        first_case.dynamic_config.idle_advance_horizon_ms
        != PREDECESSOR_SOURCE_HORIZON_MS
        or second_case.dynamic_config.idle_advance_horizon_ms
        != SUCCESSOR_SOURCE_HORIZON_MS
    ):
        raise D900RouteD6AuthorityV1Error(
            "responsive case horizons differ from source route timing"
        )
    initial_evidence = _require_fresh_pull_evidence_v1(
        initial_charge_evidence,
        expected_wave_id=PREDECESSOR_WAVE_ID,
        label="initial_charge_evidence",
    )
    successor_evidence = _require_fresh_pull_evidence_v1(
        successor_charge_evidence,
        expected_wave_id=SUCCESSOR_WAVE_ID,
        label="successor_charge_evidence",
    )

    route_template, panel, retention = _route_template_and_panel_v1(
        adjacent_cells
    )
    selection_contract = build_d6_two_wave_selection_contract_v1(
        campaign_id=campaign_id,
        predecessor_wave_id=PREDECESSOR_WAVE_ID,
        successor_wave_id=SUCCESSOR_WAVE_ID,
        route_cooldown_schedule_id=KOTS_SCHEDULE_ID,
        retention_candidate=retention,
        candidate_panel=panel,
        selection_seed_pairs=selection_seed_pairs,
        heldout_seed_pairs=heldout_seed_pairs,
        gate_gap_ms=OBSERVED_INTER_WAVE_GAP_MS,
        successor_horizon_ms=SUCCESSOR_SOURCE_HORIZON_MS,
    )
    native = compile_responsive_route_native_case_v1(
        first_case,
        second_case,
        route_program=route_template,
        second_wave_start_ms=SUCCESSOR_SOURCE_START_MS,
        observed_inter_wave_gap_ms=OBSERVED_INTER_WAVE_GAP_MS,
        horizon_ms=ROUTE_HORIZON_MS,
        initial_fresh_pull_observed=True,
        successor_fresh_pull_observed=True,
    )
    native_payload = serialize_native_route_case_v1(
        native,
        route_cooldown_schedule_id=KOTS_SCHEDULE_ID,
    )
    authority = remote.build_campaign_authority_v1(
        selection_contract=selection_contract,
        native_route_case=native_payload,
    )
    authority["builder_receipt"] = {
        "schema": SCHEMA,
        "actual_route": "d900-wave69-to-wave70",
        "source_timing": timing,
        "d5_predecessor_candidate_id": D5_WINNER_ID,
        "wave70_retention_candidate_id": WAVE70_RETENTION_ID,
        "searched_successor_candidate_count": DEFAULT_CANDIDATE_BUDGET,
        "route_owned_resource": {
            "action_ref": KOTS.to_wire(),
            "resource_id": KOTS_RESOURCE_ID,
            "schedule_id": KOTS_SCHEDULE_ID,
            "wave_id": PREDECESSOR_WAVE_ID,
            "window_ms": [4_515, 4_765],
        },
        "initial_fresh_pull_observed": True,
        "successor_fresh_pull_observed": True,
        "fresh_pull_charge_evidence": {
            "initial": initial_evidence,
            "successor": successor_evidence,
        },
        "heavy_campaign_executed": False,
    }
    return remote.validate_campaign_authority_v1(authority)


def build_actual_d900_d6_campaign_authority_v1(
    *,
    stage5_path: str | Path,
    metadata: Mapping[str, Any],
    exact_build: Mapping[str, Any],
    d5_selection: Mapping[str, Any],
    component_id: str = COMPONENT,
    stage5_content_sha256: str = STAGE5_SHA,
) -> JSONMap:
    """Rebuild both actual responsive cases and emit the coordinator authority."""

    registry = build_route_wave_registry_v1([metadata])
    first_encounter = _find_encounter_v1(registry, PREDECESSOR_ENCOUNTER_ID)
    second_encounter = _find_encounter_v1(registry, SUCCESSOR_ENCOUNTER_ID)
    first_record = load_offline_team_wave_record_v1(
        stage5_path, wave_id=PREDECESSOR_WAVE_ID
    )
    second_record = load_offline_team_wave_record_v1(
        stage5_path, wave_id=SUCCESSOR_WAVE_ID
    )
    initial_charge_evidence = _successful_fresh_pull_charge_evidence_v1(
        first_record,
        expected_wave_id=PREDECESSOR_WAVE_ID,
    )
    successor_charge_evidence = _successful_fresh_pull_charge_evidence_v1(
        second_record,
        expected_wave_id=SUCCESSOR_WAVE_ID,
    )
    membership = _source_membership_v1(
        component_id=component_id,
        stage5_content_sha256=stage5_content_sha256,
    )
    first_case = _build_responsive_wave_case_v1(
        stage5_path=stage5_path,
        metadata=metadata,
        exact_build=exact_build,
        encounter=first_encounter,
        wave_record=first_record,
        wave_id=PREDECESSOR_WAVE_ID,
        source_membership_evidence=membership,
    )
    second_case = _build_responsive_wave_case_v1(
        stage5_path=stage5_path,
        metadata=metadata,
        exact_build=exact_build,
        encounter=second_encounter,
        wave_record=second_record,
        wave_id=SUCCESSOR_WAVE_ID,
        source_membership_evidence=membership,
    )
    build_ref = _exact_build_segment_ref_v1(exact_build)
    adjacent = _compile_adjacent_route_cells_v1(
        d5_winner=_frozen_d5_winner_v1(d5_selection),
        first_record=first_record,
        second_record=second_record,
        first_case=first_case,
        second_case=second_case,
        build_segment_ref=build_ref,
    )
    return assemble_d6_campaign_authority_v1(
        first_case=first_case,
        second_case=second_case,
        adjacent_cells=adjacent,
        source_timing=_source_route_timing_v1(
            first_encounter, second_encounter
        ),
        selection_seed_pairs=remote.SELECTION_PLAN.seed_pairs,
        heldout_seed_pairs=remote.HELDOUT_PLAN.seed_pairs,
        campaign_id=remote.SELECTION_PLAN.campaign_id,
        initial_charge_evidence=initial_charge_evidence,
        successor_charge_evidence=successor_charge_evidence,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage5", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--exact-build", type=Path, required=True)
    parser.add_argument("--d5-selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=remote.AUTHORITY_LOCAL)
    parser.add_argument("--component-id", default=COMPONENT)
    parser.add_argument("--stage5-content-sha256", default=STAGE5_SHA)
    args = parser.parse_args()

    authority = build_actual_d900_d6_campaign_authority_v1(
        stage5_path=args.stage5,
        metadata=_json(args.metadata),
        exact_build=_json(args.exact_build),
        d5_selection=_json(args.d5_selection),
        component_id=args.component_id,
        stage5_content_sha256=args.stage5_content_sha256,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            authority,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "schema": SCHEMA,
                "status": "AUTHORITY_WRITTEN_NO_CAMPAIGN_EXECUTED",
                "output": str(args.output.resolve()),
                "candidate_counts": authority["selection_contract"][
                    "candidate_counts"
                ],
                "native_execution_ready": authority["native_route_case"][
                    "native_execution_ready"
                ],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
