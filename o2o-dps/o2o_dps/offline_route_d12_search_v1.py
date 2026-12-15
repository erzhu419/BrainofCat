"""Multi-generation short-fragment search, separate from deployment evidence.

Every generation keeps its exact search parents and the authority keeps the
old retention as a separate lane. Parent selection uses training means and
aggregate safety, not the old nomination sign gate. Reused training seeds do
not become independent confirmation merely by changing generation IDs.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from itertools import product
import json
from typing import Any, Iterator, Mapping, Sequence

from .causal_guard_v1 import ObservableCausalGuardV1
from .offline_route_d6_selection_v1 import build_two_wave_selection_contract_from_manifests_v1
from .offline_route_d7_campaign_authority_v1 import (
    D6_AUTHORITY_RELATIVE_PATH, _retention_manifest, validate_d6_compact_base_authority_v1,
)
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedQueueV1,
    build_feedback_fragment_variants_v1, build_state_guard_fragment_variants_v1,
    fragment_wave_program_from_dict_v1,
)
from .sim_bridge import ActionRef


SCHEMA = "offline_route_d12_multigeneration_search/v1"
SEARCHED_COUNT = 128
ELITE_COUNT = 8
TIMEOUTS_MS = (500, 1_000, 1_500, 3_000, 5_000)
HS = ActionRef(spell_id=25286, tag=1)
Proposal = tuple[FragmentWaveProgramV1, str, tuple[int, ...]]


def _key(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _source_wave_ref(ref: str) -> str | None:
    # Stage5 wave IDs contain colons (encounter:external-v2-wave:index).
    # Remove the observed actor suffix, not part of that wave ID.
    source = ref.split(":trace:", 1)[0]
    if source.startswith("chronicle:") and len(source.split(":")) >= 4:
        return source.rsplit(":", 1)[0]
    return None


def _program(manifest: Mapping[str, Any]) -> FragmentWaveProgramV1:
    program = fragment_wave_program_from_dict_v1(manifest["program"])
    if manifest.get("role") != "SEARCHED" or manifest["candidate_id"] != program.program_id:
        raise ValueError("search parents must be matching SEARCHED program manifests")
    if manifest.get("behavior_key", program.behavior_key()) != program.behavior_key():
        raise ValueError("search parent behavior differs from its program")
    return program


def _queue_variants(fragment: FeedbackFragmentV1) -> tuple[FeedbackFragmentV1, ...]:
    queue_guard = next((rule.guard for rule in fragment.queue_rules if rule.guard), None)
    queue_guard = queue_guard or ObservableCausalGuardV1(target_index=0, target_attackable_is=True)
    variants = [replace(fragment, queue_rules=()),
                replace(fragment, queue_rules=(GuardedQueueV1(None, queue_guard),))]
    variants.extend(replace(fragment, queue_rules=(GuardedQueueV1(
        HS, replace(queue_guard, rage_gte=float(floor), rage_lte=None)),)) for floor in (45, 60, 30, 20))
    return tuple(variant for variant in variants if variant.queue_rules != fragment.queue_rules)


def _local_variants(fragment: FeedbackFragmentV1) -> tuple[FeedbackFragmentV1, ...]:
    variants = [*build_state_guard_fragment_variants_v1(fragment)[1:],
                *(replace(fragment, max_elapsed_ms=duration) for duration in TIMEOUTS_MS),
                *build_feedback_fragment_variants_v1(fragment)[1:], *_queue_variants(fragment)]
    seen = {_key(fragment.behavior_dict())}
    result = []
    for variant in variants:
        key = _key(variant.behavior_dict())
        if key not in seen:
            seen.add(key)
            result.append(variant)
    return tuple(result)


def _family_proposals(parent: FragmentWaveProgramV1,
                      pool: tuple[FeedbackFragmentV1, ...], *,
                      donor_offset: int) -> dict[str, Iterator[Proposal]]:
    original = parent.fragments

    def donor_pool(family_offset: int) -> tuple[FeedbackFragmentV1, ...]:
        start = (donor_offset + family_offset) % len(pool)
        return pool[start:] + pool[:start]

    def propose(fragments: tuple[FeedbackFragmentV1, ...], label: str,
                positions: tuple[int, ...], *, tail: FeedbackFragmentV1 | None = None) -> Proposal:
        return replace(parent, fragments=fragments, tail=tail or parent.tail), label, positions

    def blocks(width: int) -> Iterator[Proposal]:
        for block in product(donor_pool(0 if width == 1 else 7), repeat=width):
            for position in range(len(original) - width + 1):
                yield propose(original[:position] + block + original[position + width:],
                              f"replace-{position}-{width}", tuple(range(position, position + width)))

    def swaps() -> Iterator[Proposal]:
        for left in range(len(original)):
            for right in range(left + 1, len(original)):
                changed = list(original)
                changed[left], changed[right] = changed[right], changed[left]
                yield propose(tuple(changed), f"swap-{left}-{right}", (left, right))

    def insertions() -> Iterator[Proposal]:
        for fragment in donor_pool(17):
            for position in range(len(original) + 1):
                yield propose(original[:position] + (fragment,) + original[position:],
                              f"insert-{position}-{fragment.fragment_id}", (position,))

    def deletions() -> Iterator[Proposal]:
        for width in (1, 2):
            for position in range(len(original) - width + 1):
                yield propose(original[:position] + original[position + width:],
                              f"delete-{position}-{width}", tuple(range(position, position + width)))

    def repeats() -> Iterator[Proposal]:
        for width in (1, 2):
            for position in range(len(original) - width + 1):
                block = original[position:position + width]
                yield propose(original[:position] + block + original[position:],
                              f"repeat-{position}-{width}", tuple(range(position, position + width)))

    def local() -> Iterator[Proposal]:
        variants = [_local_variants(fragment) for fragment in original]
        for index in range(max(map(len, variants), default=0)):
            for position, choices in enumerate(variants):
                if index < len(choices):
                    changed = list(original)
                    changed[position] = choices[index]
                    yield propose(tuple(changed), f"local-{position}-{index}", (position,))

    def state_guards() -> Iterator[Proposal]:
        variants = [build_state_guard_fragment_variants_v1(fragment)[1:] for fragment in original]
        for index in range(max(map(len, variants), default=0)):
            for position, choices in enumerate(variants):
                if index < len(choices):
                    changed = list(original)
                    changed[position] = choices[index]
                    yield propose(tuple(changed), f"state-guard-{position}-{index}", (position,))

    def queue_resources() -> Iterator[Proposal]:
        variants = [_queue_variants(fragment) for fragment in original]
        for index in range(max(map(len, variants), default=0)):
            for position, choices in enumerate(variants):
                if index < len(choices):
                    changed = list(original)
                    changed[position] = choices[index]
                    yield propose(tuple(changed), f"queue-resource-{position}-{index}", (position,))

    def joint() -> Iterator[Proposal]:
        # Change a wait and a queue/resource/state rule together, even when an
        # isolated change was not better. Each proposal is evaluated as a whole.
        variants = [(*_queue_variants(fragment), *_local_variants(fragment)) for fragment in original]
        for duration in TIMEOUTS_MS:
            for index in range(max(map(len, variants), default=0)):
                for left in range(len(original)):
                    if original[left].max_elapsed_ms == duration:
                        continue
                    for right, choices in enumerate(variants):
                        if left == right or index >= len(choices):
                            continue
                        changed = list(original)
                        changed[left] = replace(original[left], max_elapsed_ms=duration)
                        changed[right] = choices[index]
                        yield propose(tuple(changed), f"joint-{left}-{right}-{duration}-{index}", (left, right))

    return {
        "replace_one": blocks(1), "replace_two": blocks(2), "swap": swaps(),
        "insert": insertions(), "delete": deletions(), "repeat": repeats(),
        "replace_tail": (propose(original, f"tail-{fragment.fragment_id}", (), tail=fragment)
                         for fragment in donor_pool(29)),
        "local_feedback": local(), "state_guard": state_guards(),
        "queue_resource": queue_resources(), "joint_feedback": joint(),
    }


def build_d12_fragment_panel_v1(
    generation: int, parent_manifests: Sequence[Mapping[str, Any]],
    fragment_library: Sequence[FeedbackFragmentV1], *, candidate_budget: int = SEARCHED_COUNT,
    route_owned_action_refs: Sequence[ActionRef] = (),
) -> dict[str, Any]:
    """Exact parents plus a balanced multi-source block/local neighborhood."""
    if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
        raise ValueError("generation must be a positive integer")
    if isinstance(candidate_budget, bool) or not isinstance(candidate_budget, int) or candidate_budget < 1:
        raise ValueError("candidate_budget must be a positive integer")
    parents = [_program(row) for row in parent_manifests]
    if not parents or len({p.program_id for p in parents}) != len(parents):
        raise ValueError("a generation needs distinct search parent identities")
    if len(parents) > candidate_budget:
        raise ValueError("candidate budget cannot retain every parent")
    owned = frozenset(route_owned_action_refs)
    if any(parent.action_refs() & owned for parent in parents):
        raise ValueError("search parent contains a route-owned action")
    pool_by_behavior = {}
    for fragment in (*fragment_library, *(f for p in parents for f in (*p.fragments, p.tail))):
        if not isinstance(fragment, FeedbackFragmentV1):
            raise TypeError("fragment library must contain FeedbackFragmentV1 values")
        if any(rule.action_ref in owned for rule in
               (*fragment.gcd_rules, *fragment.queue_rules, *fragment.off_gcd_once)):
            raise ValueError("fragment library contains a route-owned action")
        pool_by_behavior.setdefault(_key(fragment.behavior_dict()), fragment)
    pool = tuple(pool_by_behavior.values())
    programs, operations = [], []
    by_behavior, aliases = {}, {}
    families, donors, positions = Counter(), Counter(), Counter()
    used_library_fragments = {}
    donor_edit_library_fragments = {}

    def library_usage(fragments: Sequence[FeedbackFragmentV1], destination: dict[str, FeedbackFragmentV1]) -> None:
        for fragment in fragments:
            representative = pool_by_behavior.get(_key(fragment.behavior_dict()))
            if representative is not None:
                destination[representative.fragment_id] = representative

    def add(proposal: Proposal, parent: FragmentWaveProgramV1, family: str) -> str | None:
        program, label, edited = proposal
        key = program.behavior_key()
        if key in by_behavior:
            return by_behavior[key]
        candidate_id = f"d12-g{generation}-fragment-candidate-{len(programs):04d}"
        refs = program.source_refs if family == "zero_edit" else tuple(dict.fromkeys((
            *program.source_refs, f"d12:g{generation}:{family}:{label}",
            *(ref for fragment in (*program.fragments, program.tail) for ref in fragment.source_refs))))
        programs.append(replace(program, program_id=candidate_id,
                                parent_program_id=parent.program_id, source_refs=refs))
        library_usage((*program.fragments, program.tail), used_library_fragments)
        if family in {"replace_one", "replace_two", "insert"}:
            library_usage(tuple(program.fragments[position] for position in edited), donor_edit_library_fragments)
        elif family == "replace_tail":
            library_usage((program.tail,), donor_edit_library_fragments)
        by_behavior[key] = candidate_id
        families[family] += 1
        donors[parent.program_id] += 1
        positions.update(f"{parent.program_id}:{position}" for position in edited)
        operations.append({"candidate_id": candidate_id, "parent_program_id": parent.program_id,
                           "operation_family": family, "operation": label,
                           "edited_positions": list(edited)})
        return candidate_id

    for parent in parents:
        aliases[parent.program_id] = add((parent, "exact-parent", ()), parent, "zero_edit")
    # Explicitly touch every prefix position before optional families consume
    # the budget. A long donor sequence must not only mutate its opening.
    for position in range(max(len(parent.fragments) for parent in parents)):
        for parent in parents:
            if position >= len(parent.fragments) or len(programs) == candidate_budget:
                continue
            changed = list(parent.fragments)
            changed[position] = replace(changed[position], max_elapsed_ms=500)
            add((replace(parent, fragments=tuple(changed)), f"position-{position}-timeout-500", (position,)),
                parent, "position_feedback")

    rotation_offsets = {parent.program_id: ((generation - 1) * 13 + index * 5) % len(pool)
                        for index, parent in enumerate(parents)}
    # Different parents, generations and donor-edit families start at different
    # library positions. A finite panel must not reuse the same pool head for
    # every elite while expanded offline guides never enter any proposal.
    generators = [(parent, family, iterator) for parent in parents
                  for family, iterator in _family_proposals(
                      parent, pool, donor_offset=rotation_offsets[parent.program_id]).items()]
    # Each round gives every family of every parent one distinct proposal.
    # A duplicate does not consume a family's turn or the candidate budget.
    while generators and len(programs) < candidate_budget:
        pending = []
        for parent, family, iterator in generators:
            before = len(programs)
            for proposal in iterator:
                add(proposal, parent, family)
                if len(programs) != before:
                    pending.append((parent, family, iterator))
                    break
            if len(programs) == candidate_budget:
                break
        generators = pending
    if len(programs) != candidate_budget:
        raise ValueError("fragment neighborhoods do not supply the requested distinct candidate budget")
    used_wave_refs = sorted({wave for fragment in used_library_fragments.values()
                             for ref in fragment.source_refs if (wave := _source_wave_ref(ref)) is not None})
    donor_wave_refs = sorted({wave for fragment in donor_edit_library_fragments.values()
                              for ref in fragment.source_refs if (wave := _source_wave_ref(ref)) is not None})
    return {
        "schema": f"{SCHEMA}/panel", "generation": generation, "candidate_count": len(programs),
        "manifests": [{"candidate_id": p.program_id, "role": "SEARCHED",
                       "behavior_key": p.behavior_key(), "program": p.to_dict()} for p in programs],
        "coverage": {
            "parent_program_ids": list(aliases), "parent_no_edit_candidate_ids": aliases,
            "parent_candidate_counts": dict(donors), "library_fragment_count": len(pool),
            "source_pool_rotation_offsets_by_parent": rotation_offsets,
            "used_library_fragment_ids": sorted(used_library_fragments),
            "used_library_fragment_count": len(used_library_fragments),
            "used_library_source_wave_refs": used_wave_refs,
            "used_library_source_wave_count": len(used_wave_refs),
            "donor_edit_library_fragment_ids": sorted(donor_edit_library_fragments),
            "donor_edit_library_fragment_count": len(donor_edit_library_fragments),
            "donor_edit_library_source_wave_refs": donor_wave_refs,
            "donor_edit_library_source_wave_count": len(donor_wave_refs),
            "distinct_behavior_count": len(by_behavior),
            "operation_family_candidate_counts": dict(families),
            "position_edit_candidate_counts": dict(positions), "candidate_operations": operations,
            "all_search_parents_retained": True, "parents_are_search_seeds_not_promoted_policies": True,
            "individual_edits_need_not_improve_retention": True,
            "behavior_dedup_is_wire_equality_not_runtime_equivalence": True,
        },
    }


def _order_and_source(program: FragmentWaveProgramV1) -> tuple[str, str]:
    """Diversity labels are search allocation, not runtime-equivalence claims."""
    order = _key([[[rule.action_ref.to_wire() if rule.action_ref else None for rule in lane]
                   for lane in (fragment.gcd_rules, fragment.queue_rules, fragment.off_gcd_once)]
                  for fragment in (*program.fragments, program.tail)])
    sources = tuple(dict.fromkeys(ref.split(":trace:", 1)[0]
                                 for fragment in (*program.fragments, program.tail)
                                 for ref in fragment.source_refs
                                 if not ref.startswith(("fragment-", "d12:"))))
    return order, _key(sources)


def choose_d12_elites_v1(
    selection_summary: Mapping[str, Any], candidate_manifests: Sequence[Mapping[str, Any]],
    *, max_elites: int = ELITE_COUNT,
) -> dict[str, Any]:
    """Retain ranked and structurally diverse safe parents, without a p gate."""
    if isinstance(max_elites, bool) or not isinstance(max_elites, int) or max_elites < 1:
        raise ValueError("max_elites must be a positive integer")
    receipt = selection_summary.get("selection_receipt", selection_summary)
    by_id = {row["candidate_id"]: row for row in candidate_manifests if row.get("role") == "SEARCHED"}
    ranked = sorted((row for row in receipt["candidate_summaries"]
                     if row["candidate_id"] in by_id
                     and row["all_seed_endpoints_technically_valid"] is True
                     and row["comparison_vs_retention"]["feasible_vs_retention"] is True),
                    key=lambda row: (-row["mean_successor_focal_effective_damage"], row["candidate_id"]))
    unique, behaviors = [], set()
    for score in ranked:
        manifest = by_id[score["candidate_id"]]
        program = _program(manifest)
        if program.behavior_key() not in behaviors:
            behaviors.add(program.behavior_key())
            unique.append((score, manifest, _order_and_source(program)))
    if not unique:
        raise ValueError("training cohort supplies no technically valid aggregate-safe search parent")
    limit = min(max_elites, len(unique))
    selected = unique[:max(1, limit // 2)]
    selected_ids = {row[0]["candidate_id"] for row in selected}
    orders, sources = {row[2][0] for row in selected}, {row[2][1] for row in selected}
    for diversity in (0, 1):
        for row in unique:
            labels = orders if diversity == 0 else sources
            if len(selected) == limit:
                break
            if row[0]["candidate_id"] not in selected_ids and row[2][diversity] not in labels:
                selected.append(row)
                selected_ids.add(row[0]["candidate_id"])
                orders.add(row[2][0])
                sources.add(row[2][1])
    for row in unique:
        if len(selected) == limit:
            break
        if row[0]["candidate_id"] not in selected_ids:
            selected.append(row)
            selected_ids.add(row[0]["candidate_id"])
    return {
        "schema": f"{SCHEMA}/elite_selection",
        "parent_manifests": [deepcopy(row[1]) for row in selected],
        "coverage": {"eligible_search_parent_count": len(unique), "selected_parent_count": len(selected),
                     "ranked_parent_count": max(1, limit // 2), "distinct_action_orders": len(orders),
                     "distinct_source_groups": len(sources), "sign_gate_required": False,
                     "positive_mean_delta_required": False, "heldout_used": False,
                     "selection_is_search_allocation_not_promotion": True,
                     "candidate_mean_damage": {row[0]["candidate_id"]:
                         row[0]["mean_successor_focal_effective_damage"] for row in selected}},
    }


def derive_d12_campaign_authority_v1(
    d6_base_authority: Mapping[str, Any], panel: Mapping[str, Any], *, profile: Any,
) -> dict[str, Any]:
    """Reuse the native build, route/CD owners and old retention, not old gates."""
    from scripts import development_offline_route_d6_remote_v1 as remote

    base = validate_d6_compact_base_authority_v1(d6_base_authority)
    original = base["selection_contract"]
    route = original["route"]
    if len(panel["manifests"]) != profile.selection.lane_count - 1:
        raise ValueError("panel size differs from the frozen profile lane count")
    contract = build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=profile.campaign_id,
        predecessor_wave_id=route["predecessor_wave_id"], successor_wave_id=route["successor_wave_id"],
        route_cooldown_schedule_id=original["route_cooldown_schedule_id"],
        retention_candidate=_retention_manifest(base), searched_candidate_manifests=panel["manifests"],
        selection_seed_pairs=profile.selection.seed_pairs(profile.partner_seed_offset),
        heldout_seed_pairs=profile.heldout.seed_pairs(profile.partner_seed_offset),
        gate_gap_ms=route["gate_gap_ms"], successor_horizon_ms=route["successor_horizon_ms"],
    )
    authority = remote.build_campaign_authority_v1(
        selection_contract=contract, native_route_case=deepcopy(base["native_route_case"]), profile=profile)
    authority["derivation_receipt"] = {
        "schema": f"{SCHEMA}/derivation_receipt", "base_d6_authority": D6_AUTHORITY_RELATIVE_PATH,
        "generation": panel.get("generation"), "panel_coverage": deepcopy(panel.get("coverage", {})),
        "same_native_route_and_cooldown_owner_as_d6": True, "same_focal_build_for_all_lanes": True,
        "retention_manifest_preserved": True, "training_parent_selection_requires_sign_gate": False,
        "training_parent_selection_is_not_promotion": True,
    }
    return remote.validate_campaign_authority_v1(authority, profile=profile)
