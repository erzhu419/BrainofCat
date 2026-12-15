"""Context-bearing, multi-actor Chronicle guides for the D15 search.

Confirmed GO order is observed; the finite controller, queue requests and
continuous suffix are explicitly inferred proposals. Missing rage, health,
buffs and donor builds are not reconstructed as observations. Historic elapsed
time determines a bounded local patience budget, never a route-time schedule.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import replace
import gzip
import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .causal_guard_v1 import ObservableCausalGuardV1
from .offline_route_wave_inventory_v1 import _source_observed_window, _voting_enemy_target_guids
from .offline_wave_feedback_fragment_library_v1 import confirmed_actions_from_stage5_wave_v1
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1, GuardedQueueV1,
    feedback_fragment_from_dict_v1, fragment_wave_program_from_dict_v1,
)
from .sim_bridge import ActionRef


SCHEMA = "offline_route_d15_source_pool/v1"
GUIDE_SCHEMA = "offline_route_d15_inferred_source_guide/v1"
# These are simulator-normalized identities, not another source-plugin policy.
# Utilities and cooldown activations must not become an endlessly repeated tail.
_REPEATING_GCD_SPELLS = frozenset((23894, 1680, 45961, 20662, 7373, 11585))
_NATIVE_GCD_REALIGNED_SPELLS = frozenset((18499,))
_BASE_RAGE_COST = {23894: 30, 1680: 25, 45961: 15, 20662: 15, 7373: 10, 11585: 5}
_QUEUE_BASE_COST = {25286: 15, 20569: 18}
_UNOBSERVED_STATE = ("rage", "current_target_health", "maximum_target_health", "buffs")


def _native_action_lane_v1(row: Mapping[str, Any]) -> dict[str, Any]:
    """Berserker Rage consumes the current Turtle/native global cooldown.

    Chronicle GO confirms the action, not its GCD lane. The older canonical
    action table labelled this ability off-GCD; native AvailableAction reports
    triggers_gcd=True, so D15 must spend a terminal GCD on it.
    """
    aligned = dict(row)
    if ActionRef.from_wire(row["action_ref"]).spell_id in _NATIVE_GCD_REALIGNED_SPELLS and row["lane"] != "gcd":
        aligned.update(lane="gcd", canonical_action_lane_before_native_alignment=row["lane"],
            action_lane_alignment_basis="NATIVE_AVAILABLE_ACTION_TRIGGERS_GCD_TRUE")
    return aligned


def _descriptor(record: Mapping[str, Any]) -> dict[str, Any]:
    if record.get("schema") != "chronicle_external_team_wave_model_wave/v2":
        raise ValueError("D15 source pool requires Stage5 v2 records")
    wave = record["wave"]
    return {"instance_id": wave["instance_id"], "wave_id": wave["wave_id"],
        "voting_enemy_count": len(_voting_enemy_target_guids(record)),
        "boundary_duration_ms": _source_observed_window(record)["boundary_duration_ms"],
        "candidate_filter_passed": record.get("raid_provenance", {}).get(
            "contamination", {}).get("candidate_filter_passed") is True}


def _context(state: Mapping[str, Any]) -> dict[str, Any]:
    """Keep actual strict-prefix evidence, not its hashes or future outcomes."""
    fields = ("wave_elapsed_ms", "prefix_trace_event_count",
        "prefix_player_or_unattributed_event_count", "prefix_damage_amount_total",
        "actor_last_observed_target_guid", "actor_recent_exact_trace_indices")
    observed = {key: deepcopy(state[key]) for key in fields if key in state}
    background = state.get("leave_one_player_out_background_before")
    if isinstance(background, Mapping):
        observed["leave_one_player_out_background_before"] = {
            key: deepcopy(background[key]) for key in (
                "excluded_focal_damage", "included_explicit_other_player_damage",
                "included_unattributed_damage", "included_background_damage",
                "prefix_elapsed_average_background_dps") if key in background}
    target = state.get("observed_target_prefix_state_ref")
    if isinstance(target, Mapping):
        observed["observed_target_prefix"] = {
            key: deepcopy(target[key]) for key in ("observed_target_count",
                "observed_dead_target_count", "prefix_damage_amount",
                "counts_by_last_observed_lane") if key in target}
    return observed


def _build_observation(identity: Mapping[str, Any]) -> dict[str, Any]:
    fields = {"equipment": ("equipment", "gear"),
        "talents": ("talents", "talent_string"), "consumables": ("consumables",)}
    result = {}
    for field, keys in fields.items():
        present = next((key for key in keys if identity.get(key) is not None), None)
        result[field] = ({"status": "OBSERVED_METADATA", "value": deepcopy(identity[present])}
                         if present is not None else {"status": "MISSING"})
    result["matched_to_evaluation_build"] = "NOT_ESTABLISHED"
    return result


def _compact(record: Mapping[str, Any], owned: frozenset[ActionRef],
             max_gcd_actions: int) -> dict[str, Any]:
    descriptor = _descriptor(record)
    players = {player["player"]["guid"]: player for player in record["players"]}
    groups, removed = [], 0
    for group in confirmed_actions_from_stage5_wave_v1(record):
        player = players[group["player_guid"]]
        transitions = {row["trace_index"]: row for row in player["prefix_transitions"]}
        observed = []
        for raw in group["actions"]:
            row = _native_action_lane_v1(raw)
            if ActionRef.from_wire(row["action_ref"]) in owned:
                removed += 1
                continue
            trace_index = int(row["source_ref"].rsplit(":", 1)[1])
            transition = transitions[trace_index]
            if (transition.get("current_event_present_in_state_before") is not False
                or transition.get("future_outcomes_in_state_before") is not False):
                raise ValueError("D15 guide action lacks the strict-prefix contract")
            observed.append({**row, "trace_index": trace_index,
                "prefix_context": _context(transition["state_before"])})
        observed.sort(key=lambda row: (row["elapsed_ms"], row["trace_index"]))
        for position, row in enumerate(observed):
            row["prefix_context"]["actor_recent_confirmed_go_actions"] = [
                {key: deepcopy(prior[key]) for key in ("action_ref", "lane", "elapsed_ms", "target_guid")}
                for prior in observed[max(0, position - 8):position]
                if prior["trace_index"] < row["trace_index"]]
        gcd_positions = [i for i, row in enumerate(observed) if row["lane"] == "gcd"]
        if not gcd_positions:
            continue
        total_gcd = len(gcd_positions)
        suffix_rows = [row for row in observed if row["lane"] in ("gcd", "queue")]
        if total_gcd > max_gcd_actions:
            observed = observed[:gcd_positions[max_gcd_actions]]
        groups.append({**group, "actions": tuple(observed), "suffix_rows": tuple(suffix_rows),
            "source_gcd_count": total_gcd, "source_prefix_truncated": total_gcd > max_gcd_actions,
            "donor_build_observation": _build_observation(player["player"])})
    return {"descriptor": descriptor, "groups": groups, "route_owned_removed_count": removed}


def _matches(candidate: Mapping[str, Any], anchor: Mapping[str, Any]) -> bool:
    return (candidate["candidate_filter_passed"]
        and candidate["voting_enemy_count"] == anchor["voting_enemy_count"]
        and anchor["boundary_duration_ms"] / 2 <= candidate["boundary_duration_ms"]
            <= anchor["boundary_duration_ms"] * 2)


def _guard(row: Mapping[str, Any], target_index: int) -> ObservableCausalGuardV1 | None:
    action = ActionRef.from_wire(row["action_ref"])
    if action.spell_id == 25289:
        return ObservableCausalGuardV1(aura_action=action, aura_missing_or_remaining_lte_ms=5000)
    if action.spell_id == 20662:
        # Native legality uses the currently selected live target's execute
        # phase/cost, not a forever-bound first enemy's historical HP.
        return ObservableCausalGuardV1(action_ready=action)
    # The fragment runtime already selects an active bound target and the
    # native action surface checks its attackability. Repeating a target-0
    # predicate here would disable all skills after that first enemy dies.
    return None


def _queue_rule(row: Mapping[str, Any], *, target_index: int, reserve: int) -> GuardedQueueV1:
    action = ActionRef.from_wire(row["action_ref"])
    # A logged queue GO observes a swing replacement, not the earlier request.
    # Conservatively retain one donor GCD's base cost. This threshold is an
    # inferred, searchable proposal; native legality still owns actual costs.
    return GuardedQueueV1(action, ObservableCausalGuardV1(
        rage_gte=min(100, _QUEUE_BASE_COST.get(action.spell_id, 15) + reserve)))


def _fragments(group: Mapping[str, Any], target_index: int) -> tuple[FeedbackFragmentV1, ...]:
    actions = group["actions"]
    positions = [i for i, row in enumerate(actions) if row["lane"] == "gcd"]
    result, left, previous_elapsed = [], 0, None
    for index, position in enumerate(positions):
        gcd_row = actions[position]
        action = ActionRef.from_wire(gcd_row["action_ref"])
        prefix = actions[left:position]
        gcd_guard = _guard(gcd_row, target_index)
        off = tuple(GuardedActionV1(ActionRef.from_wire(row["action_ref"]), _guard(row, target_index))
                    for row in prefix if row["lane"] == "off_gcd")
        queues = tuple(_queue_rule(row, target_index=target_index,
            reserve=_BASE_RAGE_COST.get(action.spell_id, 0)) for row in prefix if row["lane"] == "queue")
        interval = (gcd_row["elapsed_ms"] - previous_elapsed if previous_elapsed is not None else 0)
        local_budget = min(3000, max(1500, interval + 250))
        # Inapplicable execute phases do not seize the whole opening. The
        # same donor's legal-current-target suffix can execute later.
        entry = gcd_guard if action.spell_id in (20662, 25289) else None
        result.append(FeedbackFragmentV1(
            fragment_id=f"{group['source_ref']}:d15-gcd-{index}",
            gcd_rules=(GuardedActionV1(action, gcd_guard),), queue_rules=queues,
            off_gcd_once=off, accepted_gcd_limit=1,
            max_elapsed_ms=1500 if action.spell_id == 20662 else local_budget,
            entry_guard=entry, source_refs=tuple(dict.fromkeys(
                (group["source_ref"], *(row["source_ref"] for row in actions[left:position + 1]))))))
        previous_elapsed, left = gcd_row["elapsed_ms"], position + 1
    return tuple(result)


def _tail(group: Mapping[str, Any], target_index: int) -> FeedbackFragmentV1 | None:
    """Infer a reactive suffix solely from this actor-wave's own actions."""
    observed = group["suffix_rows"]
    gcd_rows, queue_rows = [], []
    seen_gcd, seen_queue = set(), set()
    for row in observed:
        action = ActionRef.from_wire(row["action_ref"])
        if row["lane"] == "gcd" and action.spell_id in _REPEATING_GCD_SPELLS and action not in seen_gcd:
            seen_gcd.add(action)
            gcd_rows.append(row)
        elif row["lane"] == "queue" and action not in seen_queue:
            seen_queue.add(action)
            queue_rows.append(row)
    if not gcd_rows and not queue_rows:
        return None
    # Execute is a legal-phase branch, not an unconditional opening action.
    gcd_rows.sort(key=lambda row: ActionRef.from_wire(row["action_ref"]).spell_id != 20662)
    reserve = max((_BASE_RAGE_COST.get(ActionRef.from_wire(row["action_ref"]).spell_id, 0)
                   for row in gcd_rows), default=0)
    return FeedbackFragmentV1(fragment_id=f"{group['source_ref']}:d15-observed-action-suffix",
        gcd_rules=tuple(GuardedActionV1(ActionRef.from_wire(row["action_ref"]), _guard(row, target_index))
                        for row in gcd_rows),
        queue_rules=tuple(_queue_rule(row, target_index=target_index, reserve=reserve) for row in queue_rows),
        source_refs=tuple(dict.fromkeys((group["source_ref"], *(row["source_ref"] for row in (*gcd_rows, *queue_rows))))))


def _wave_diversity(waves: Sequence[Mapping[str, Any]]) -> tuple[int, int, int]:
    instance_counts = Counter(wave["descriptor"]["instance_id"] for wave in waves)
    return (len(instance_counts), -sum(count * count for count in instance_counts.values()),
            len({group["player_guid"] for wave in waves for group in wave["groups"]}))


def _retain_wave(selected: list[dict[str, Any]], incoming: dict[str, Any], max_waves: int) -> None:
    if len(selected) < max_waves:
        selected.append(incoming)
        return
    current = _wave_diversity(selected)
    # The anchor stays fixed. Prefer raid coverage, then equal instance quota,
    # then actor diversity; the first partition cannot monopolize the budget.
    proposals = [(index, _wave_diversity((*selected[:index], incoming, *selected[index + 1:])))
                 for index in range(1, len(selected))]
    if proposals:
        index, improved = max(proposals, key=lambda value: (value[1], -value[0]))
        if improved > current:
            selected[index] = incoming


def _guide(group: Mapping[str, Any], descriptor: Mapping[str, Any]) -> dict[str, Any]:
    previous = None
    sequence = []
    for row in group["actions"]:
        sequence.append({key: deepcopy(row[key]) for key in (
            "action_ref", "lane", "source_ref", "trace_index", "target_guid", "elapsed_ms", "prefix_context")})
        for key in ("canonical_action_lane_before_native_alignment", "action_lane_alignment_basis"):
            if key in row:
                sequence[-1][key] = row[key]
        sequence[-1]["observed_inter_action_ms"] = None if previous is None else row["elapsed_ms"] - previous
        previous = row["elapsed_ms"]
    return {"schema": GUIDE_SCHEMA, "source_ref": group["source_ref"],
        "player_guid": group["player_guid"], "source_wave": deepcopy(dict(descriptor)),
        "knowledge_status": "INFERRED_CONTROLLER_FROM_CONFIRMED_GO_AND_STRICT_PREFIX_CONTEXT",
        "action_lane_status": "INFERRED_CURRENT_NATIVE_ACTION_SEMANTICS_NOT_OBSERVED_GCD_TRACE",
        "confirmed_sequence": sequence, "donor_build_observation": deepcopy(group["donor_build_observation"]),
        "missing_observed_state_fields": list(_UNOBSERVED_STATE),
        "historical_elapsed_is_execution_schedule": False,
        "observed_gaps_are_intentional_wait_labels": False,
        "queue_request_time_observed": False,
        "queue_rage_reservation_status": "INFERRED_BASE_COST_NOT_OBSERVED_RAGE",
        "battle_shout_refresh_rule_status": "INFERRED_CURRENT_AURA_ABSENT_OR_AT_MOST_5000_MS",
        "execute_phase_rule_status": "INFERRED_NATIVE_CURRENT_SELECTED_TARGET_LEGALITY_NOT_OBSERVED_HP",
        "ordinary_action_target_guard": "NATIVE_SELECTED_LIVE_TARGET_LEGALITY",
        "tail_derivation": "THIS_ACTOR_WAVE_OBSERVED_REPEATING_ACTIONS_WITH_NATIVE_CURRENT_TARGET_LEGALITY",
        "source_prefix_truncated": group["source_prefix_truncated"],
        "source_gcd_count": group["source_gcd_count"]}


def build_d15_source_pool_v1(
    records: Iterable[Mapping[str, Any]], *, anchor_wave_id: str,
    route_owned_action_refs: Sequence[ActionRef | Mapping[str, Any]] = (),
    max_waves: int = 32, max_fragments: int = 128, max_parents: int = 16,
    target_index: int = 0, max_parent_gcd_actions: int = 24,
    anchor_record: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a bounded pool, balanced by actor and wave rather than first GUID.

    A collector supplies anchor_record so records may stream. Small direct
    fixture callers without it are materialized to locate their anchor.
    """
    for name, value in (("max_waves", max_waves), ("max_fragments", max_fragments),
                        ("max_parents", max_parents), ("max_parent_gcd_actions", max_parent_gcd_actions)):
        if type(value) is not int or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    owned = frozenset(ref if isinstance(ref, ActionRef) else ActionRef.from_wire(ref)
                      for ref in route_owned_action_refs)
    if anchor_record is None:
        records = tuple(records)
        anchor_record = next((record for record in records if record["wave"]["wave_id"] == anchor_wave_id), None)
        if anchor_record is None:
            raise ValueError("anchor wave is absent from the Stage5 records")
    anchor = _compact(anchor_record, owned, max_parent_gcd_actions)
    descriptor = anchor["descriptor"]
    if descriptor["wave_id"] != anchor_wave_id or not descriptor["candidate_filter_passed"]:
        raise ValueError("anchor must be the exact clean candidate-filtered wave")
    if descriptor["voting_enemy_count"] < 1 or descriptor["boundary_duration_ms"] <= 0:
        raise ValueError("anchor needs observed enemies and a positive combat boundary duration")
    selected, seen = [anchor], {(descriptor["instance_id"], descriptor["wave_id"])}
    scanned, eligible_count, rejected = 0, 1, Counter()
    for record in records:
        scanned += 1
        candidate = _descriptor(record)
        identity = (candidate["instance_id"], candidate["wave_id"])
        if identity in seen:
            continue
        seen.add(identity)
        if not _matches(candidate, descriptor):
            rejected["NOT_CLEAN_OR_ENEMY_COUNT_DURATION_MISMATCH"] += 1
            continue
        compact = _compact(record, owned, max_parent_gcd_actions)
        if not compact["groups"]:
            rejected["NO_CONFIRMED_FURY_GCD_SEQUENCE"] += 1
            continue
        eligible_count += 1
        _retain_wave(selected, compact, max_waves)

    rows = []
    for wave in selected:
        for group in wave["groups"]:
            rows.append((wave["descriptor"], group, _fragments(group, target_index), _tail(group, target_index)))
    # Round robin across player identities, then waves, not the first GUID in
    # each raid's roster. Dedup behavior only after fair source visitation.
    pending = list(rows)
    actor_use, wave_use = Counter(), Counter()
    ordered = []
    while pending:
        index = min(range(len(pending)), key=lambda i: (
            actor_use[pending[i][1]["player_guid"]],
            wave_use[(pending[i][0]["instance_id"], pending[i][0]["wave_id"])], i))
        row = pending.pop(index)
        ordered.append(row)
        actor_use[row[1]["player_guid"]] += 1
        wave_use[(row[0]["instance_id"], row[0]["wave_id"])] += 1

    library, library_indexes = [], {}
    for position in range(max((len(row[2]) for row in ordered), default=0)):
        for _, _, fragments, _ in ordered:
            if position >= len(fragments):
                continue
            fragment = fragments[position]
            key = json.dumps(fragment.behavior_dict(), sort_keys=True, separators=(",", ":"))
            if key in library_indexes:
                index = library_indexes[key]
                prior = library[index]
                library[index] = replace(prior, source_refs=tuple(dict.fromkeys((*prior.source_refs, *fragment.source_refs))))
            elif len(library) < max_fragments:
                library_indexes[key] = len(library)
                library.append(fragment)
    parent_manifests, parent_keys, no_tail = [], set(), 0
    for source_wave, group, fragments, tail in ordered:
        if tail is None:
            no_tail += 1
            continue
        program = FragmentWaveProgramV1(program_id=f"d15-offline-inferred::{group['source_ref']}",
            fragments=fragments, tail=tail, source_refs=(group["source_ref"],))
        if program.behavior_key() in parent_keys:
            continue
        parent_keys.add(program.behavior_key())
        parent_manifests.append({"candidate_id": program.program_id, "role": "SEARCHED",
            "behavior_key": program.behavior_key(), "program": program.to_dict(),
            "source_guide": _guide(group, source_wave)})
        if len(parent_manifests) == max_parents:
            break
    if not library or not parent_manifests:
        raise ValueError("matched offline waves supply no confirmed Fury guide with an observed-action suffix")
    return {"schema": SCHEMA, "fragments": [fragment.to_dict() for fragment in library],
        "parent_manifests": parent_manifests,
        "coverage": {"anchor_wave": descriptor, "scanned_wave_count": scanned,
            "similarity_rule": "SAME_OBSERVED_VOTING_ENEMY_COUNT_AND_0.5_TO_2X_BOUNDARY_DURATION",
            "matched_waves": [wave["descriptor"] for wave in selected],
            "matched_wave_count": len(selected), "eligible_matched_wave_count": eligible_count,
            "matched_instance_count": len({wave["descriptor"]["instance_id"] for wave in selected}),
            "matched_actor_count": len({group["player_guid"] for _, group, _, _ in rows}),
            "source_parent_actor_count": len({manifest["source_guide"]["player_guid"] for manifest in parent_manifests}),
            "source_parent_wave_count": len({(manifest["source_guide"]["source_wave"]["instance_id"],
                manifest["source_guide"]["source_wave"]["wave_id"]) for manifest in parent_manifests}),
            "source_parent_actor_counts": dict(Counter(manifest["source_guide"]["player_guid"] for manifest in parent_manifests)),
            "wave_cap_reached": len(selected) == max_waves,
            "rejected_wave_counts": dict(rejected), "confirmed_fury_sequence_count": len(rows),
            "confirmed_go_action_count": sum(len(group["actions"]) for _, group, _, _ in rows),
            "route_owned_go_actions_removed_count": sum(wave["route_owned_removed_count"] for wave in selected),
            "source_prefix_truncated_count": sum(group["source_prefix_truncated"] for _, group, _, _ in rows),
            "sequences_without_observed_repeating_suffix": no_tail,
            "library_fragment_count": len(library), "source_parent_count": len(parent_manifests),
            "parent_selection": "LEAST_USED_PLAYER_THEN_LEAST_USED_WAVE_BEHAVIOR_DEDUP",
            "donor_build_matching_established": False, "same_current_evaluation_build_required": True,
            "missing_observed_state_fields": list(_UNOBSERVED_STATE),
            "npc_identity_hp_armor_equivalence_inferred": False, "target_selection_not_transferred": True,
            "tail_is_source_plugin_composition": False, "independent_controller_is_complete_observed_policy": False,
            "historical_elapsed_is_execution_schedule": False}}


def refresh_d15_native_legality_guards_v1(source_pool: Mapping[str, Any]) -> dict[str, Any]:
    """Rebind the already extracted D15 guides without reopening large Stage5.

    Used by this preparation run after the multi-target smoke exposed the
    fixed-first-target predicate. This operates on D15 proposals only; frozen
    D12 guides, runtime semantics and historical evidence are untouched.
    """
    if source_pool.get("schema") != SCHEMA:
        raise ValueError("native-legality refresh requires the extracted D15 source pool")
    result = deepcopy(dict(source_pool))

    def fragment(raw: Mapping[str, Any], *, finite: bool = True) -> FeedbackFragmentV1:
        original = feedback_fragment_from_dict_v1(raw)
        gcd = tuple(replace(rule, guard=_guard({"action_ref": rule.action_ref.to_wire()}, 0))
                    for rule in original.gcd_rules)
        off = tuple(replace(rule, guard=_guard({"action_ref": rule.action_ref.to_wire()}, 0))
                    for rule in original.off_gcd_once)
        queue = tuple(replace(rule, guard=ObservableCausalGuardV1(rage_gte=rule.guard.rage_gte))
                      if rule.guard is not None else rule for rule in original.queue_rules)
        entry = (gcd[0].guard if finite and gcd and gcd[0].action_ref.spell_id in (20662, 25289) else None)
        return replace(original, gcd_rules=gcd, queue_rules=queue, off_gcd_once=off, entry_guard=entry)

    result["fragments"] = [fragment(raw).to_dict() for raw in source_pool["fragments"]]
    for manifest in result["parent_manifests"]:
        original = fragment_wave_program_from_dict_v1(manifest["program"])
        program = replace(original, fragments=tuple(fragment(raw) for raw in manifest["program"]["fragments"]),
                          tail=fragment(manifest["program"]["tail"], finite=False))
        manifest["program"], manifest["behavior_key"] = program.to_dict(), program.behavior_key()
        manifest["source_guide"].update(
            execute_phase_rule_status="INFERRED_NATIVE_CURRENT_SELECTED_TARGET_LEGALITY_NOT_OBSERVED_HP",
            ordinary_action_target_guard="NATIVE_SELECTED_LIVE_TARGET_LEGALITY",
            tail_derivation="THIS_ACTOR_WAVE_OBSERVED_REPEATING_ACTIONS_WITH_NATIVE_CURRENT_TARGET_LEGALITY")
    return result


def normalize_existing_d15_source_pool_v1(source_pool: Mapping[str, Any]) -> dict[str, Any]:
    """Realign already extracted action lanes; preserve source actions and tails.

    No large raw scan is needed. Parent sequences retain the recorded GO order;
    the independent library splits a mislabelled prefix into its own finite
    GCD block. The original pool is left intact for the failed G1 evidence.
    """
    if source_pool.get("schema") != SCHEMA:
        raise ValueError("native action-lane normalization requires the D15 source pool")
    result = deepcopy(dict(source_pool))

    def split(fragment: FeedbackFragmentV1) -> tuple[tuple[FeedbackFragmentV1, ...], int]:
        pending, blocks, moved = [], [], 0
        for rule in fragment.off_gcd_once:
            if rule.action_ref.spell_id not in _NATIVE_GCD_REALIGNED_SPELLS:
                pending.append(rule)
                continue
            blocks.append(replace(fragment,
                fragment_id=f"{fragment.fragment_id}:native-gcd-{moved}",
                gcd_rules=(rule,), queue_rules=(), off_gcd_once=tuple(pending),
                accepted_gcd_limit=1, max_elapsed_ms=1500, entry_guard=None, exit_guard=None))
            pending = []
            moved += 1
        if moved:
            blocks.append(replace(fragment, off_gcd_once=tuple(pending)))
            return tuple(blocks), moved
        return (fragment,), 0

    library, library_keys, moved_library = [], {}, 0
    for raw in source_pool["fragments"]:
        fragments, moved = split(feedback_fragment_from_dict_v1(raw))
        moved_library += moved
        for fragment in fragments:
            key = json.dumps(fragment.behavior_dict(), sort_keys=True, separators=(",", ":"))
            if key in library_keys:
                index = library_keys[key]
                prior = library[index]
                library[index] = replace(prior, source_refs=tuple(dict.fromkeys((*prior.source_refs, *fragment.source_refs))))
            else:
                library_keys[key] = len(library)
                library.append(fragment)
    moved_parent, moved_sequence = 0, 0
    for manifest in result["parent_manifests"]:
        original = fragment_wave_program_from_dict_v1(manifest["program"])
        guide = manifest["source_guide"]
        sequence = []
        for row in guide["confirmed_sequence"]:
            aligned = _native_action_lane_v1(row)
            moved_sequence += aligned["lane"] != row["lane"]
            sequence.append(aligned)
        guide["confirmed_sequence"] = sequence
        # The cached prefix contains the finite trajectory. The cached tail
        # contains its full donor suffix, possibly beyond that prefix cap.
        # Rebuilding the tail from only the prefix would discard that evidence.
        moved = sum(rule.action_ref.spell_id in _NATIVE_GCD_REALIGNED_SPELLS
            for fragment in original.fragments for rule in fragment.off_gcd_once)
        moved_parent += moved
        if moved:
            fragments = _fragments({"source_ref": guide["source_ref"], "actions": sequence}, 0)
            program = replace(original, fragments=fragments)
        else:
            program = original
        if program.action_refs() != original.action_refs():
            raise ValueError("D15 native lane repair discarded or invented a source action")
        manifest.update(program=program.to_dict(), behavior_key=program.behavior_key())
        guide["action_lane_status"] = "INFERRED_CURRENT_NATIVE_ACTION_SEMANTICS_NOT_OBSERVED_GCD_TRACE"
        guide["native_lane_alignment"] = {"gcd_action_spell_ids": sorted(_NATIVE_GCD_REALIGNED_SPELLS),
            "moved_finite_prefix_action_count": moved, "cached_donor_tail_preserved": True}
    result["fragments"] = [fragment.to_dict() for fragment in library]
    result["coverage"].update(library_fragment_count=len(library), native_lane_alignment={
        "basis": "NATIVE_AVAILABLE_ACTION_TRIGGERS_GCD_TRUE",
        "gcd_action_spell_ids": sorted(_NATIVE_GCD_REALIGNED_SPELLS),
        "moved_parent_off_gcd_rule_count": moved_parent,
        "moved_library_off_gcd_rule_count": moved_library,
        "moved_confirmed_sequence_action_count": moved_sequence,
        "source_action_refs_preserved": True, "cached_donor_tails_preserved": True,
        "raw_stage5_rescanned": False})
    return result


def collect_d15_source_pool_gzip_v1(stage5_path: str | Path | Sequence[str | Path], *,
                                  anchor_wave_id: str, **kwargs: Any) -> dict[str, Any]:
    """Two streaming passes over one or more server-side Stage5 partitions."""
    paths = (stage5_path,) if isinstance(stage5_path, (str, Path)) else tuple(stage5_path)
    anchor = None
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                if anchor_wave_id in line:
                    candidate = json.loads(line)
                    if candidate["wave"]["wave_id"] == anchor_wave_id:
                        anchor = candidate
                        break
        if anchor is not None:
            break
    if anchor is None:
        raise ValueError("anchor wave is absent from the Stage5 partitions")
    max_waves = kwargs.get("max_waves", 32)
    partition_quota = max(1, (max_waves + len(paths) - 1) // len(paths))
    anchor_descriptor = _descriptor(anchor)
    owned = frozenset(ref if isinstance(ref, ActionRef) else ActionRef.from_wire(ref)
                      for ref in kwargs.get("route_owned_action_refs", ()))

    def records() -> Iterable[Mapping[str, Any]]:
        for path in paths:
            matched = 0
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                for line in stream:
                    record = json.loads(line)
                    yield record
                    if _matches(_descriptor(record), anchor_descriptor) and any(
                        row["lane"] == "gcd" and ActionRef.from_wire(row["action_ref"]) not in owned
                        for group in confirmed_actions_from_stage5_wave_v1(record) for row in group["actions"]):
                        matched += 1
                        if matched >= partition_quota:
                            break

    result = build_d15_source_pool_v1(records(), anchor_wave_id=anchor_wave_id,
                                    anchor_record=anchor, **kwargs)
    result["coverage"]["stage5_partition_count"] = len(paths)
    result["coverage"]["matched_wave_budget_per_partition"] = partition_quota
    return result
