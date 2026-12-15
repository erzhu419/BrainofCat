"""Joint trajectory edits with persistent offline-guide search allocation.

D15 reuses the frozen fragment/source-block execution and wire contracts. Its
changes are proposal coverage and training allocation, not new runtime rules:
mixed action pairs and their reversals precede repeated donors, waiting remains
an explicit option, and independent guides cannot disappear merely because a
source-composed branch has the higher training mean. Finalists use no branch
quota and still compare with the three unchanged complete source controllers.
"""
from __future__ import annotations

from collections import Counter, deque
from copy import deepcopy
from dataclasses import replace
from itertools import combinations
import json
from math import ceil
from typing import Any, Iterator, Mapping, Sequence

from .offline_route_d12_search_v1 import _family_proposals
from .offline_route_d13_search_v1 import (
    FULL_SOURCE_IDS, baseline_manifests_v1, derive_d13_campaign_authority_v1,
)
from .offline_route_d14_search_v1 import (
    _clean_fragment, _diversity_label, _entries, _parent,
    _position_feedback_proposals, _reversal_proposals, _source_families,
)
from .offline_route_program_v1 import route_wave_program_from_dict_v1
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, feedback_fragment_from_dict_v1,
)
from .offline_wave_source_fragment_program_v1 import (
    SourceFragmentBlockEntryV1, SourceFragmentWaveProgramV1,
)


SCHEMA = "offline_route_d15_joint_trajectory_search/v1"
Proposal = tuple[Any, str, tuple[int, ...]]


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _action_signature(fragment: FeedbackFragmentV1) -> str:
    """One representative per action choice before guard/queue variants."""
    lane = ("gcd_rules" if fragment.gcd_rules else
            "queue_rules" if fragment.queue_rules else "off_gcd_once")
    return _canonical({lane: [rule.action_ref.to_wire() if rule.action_ref else None
        for rule in getattr(fragment, lane)]})


def _action_donors(pool: tuple[FeedbackFragmentV1, ...], offset: int) -> tuple[FeedbackFragmentV1, ...]:
    rotated = pool[offset % len(pool):] + pool[:offset % len(pool)]
    unique: dict[str, FeedbackFragmentV1] = {}
    for fragment in rotated:
        unique.setdefault(_action_signature(fragment), fragment)
    return tuple(unique.values())


def _mixed_donor_pairs(pool: tuple[FeedbackFragmentV1, ...], offset: int = 0
                       ) -> Iterator[tuple[FeedbackFragmentV1, FeedbackFragmentV1]]:
    """Round-robin different actions, immediately followed by reversed order.

    A small neighborhood must not encounter product(pool, repeat=2)'s diagonal
    first. Guard/timeout variants of the same action also cannot exhaust its
    opening. Repeated-action pairs remain searchable after all mixed pairs.
    """
    donors = _action_donors(pool, offset)
    seen: set[tuple[int, int]] = set()
    for gap in range(1, len(donors)):
        for left in range(len(donors)):
            right = (left + gap) % len(donors)
            pair = tuple(sorted((left, right)))
            if pair in seen:
                continue
            seen.add(pair)
            yield donors[left], donors[right]
            yield donors[right], donors[left]
    for donor in donors:
        yield donor, donor


def _mixed_two_proposals(parent: Any, library: tuple[FeedbackFragmentV1, ...],
                         offset: int) -> Iterator[Proposal]:
    positions = list(combinations(range(len(parent.fragments)), 2))
    if not positions:
        return
    positions = positions[offset % len(positions):] + positions[:offset % len(positions)]
    # Consume a pair and its reverse at the same positions before moving on.
    pairs = iter(_mixed_donor_pairs(library, offset))
    for first, second in pairs:
        reverse = next(pairs, None) if first != second else None
        for left, right in positions:
            orders = ((first, second),) if reverse is None else ((first, second), reverse)
            for order_index, (a, b) in enumerate(orders):
                changed = list(parent.fragments)
                changed[left], changed[right] = a, b
                yield replace(parent, fragments=tuple(changed)), (
                    f"mixed-{left}-{right}-{a.fragment_id}-{b.fragment_id}-order-{order_index}"), (left, right)


def _replace_chain(parent: Any, position: int, width: int,
                   chain: tuple[FeedbackFragmentV1, ...]) -> Any:
    fragments = parent.fragments[:position] + chain + parent.fragments[position + width:]
    if isinstance(parent, FragmentWaveProgramV1):
        return replace(parent, fragments=fragments)
    entries = _entries(parent)
    checkpoint = (entries[position].after_accepted_gcd_count if position < len(entries)
                  else entries[-1].after_accepted_gcd_count + 1 if entries else 0)
    next_checkpoint = (entries[position + width].after_accepted_gcd_count
                       if position + width < len(entries) else None)
    inserted = tuple(SourceFragmentBlockEntryV1(
        min(checkpoint + index, next_checkpoint) if next_checkpoint is not None
        else checkpoint + index) for index in range(len(chain)))
    return replace(parent, fragments=fragments,
                   block_entries=entries[:position] + inserted + entries[position + width:])


def _joint_short_chain_proposals(parent: Any, library: tuple[FeedbackFragmentV1, ...],
                                offset: int) -> Iterator[Proposal]:
    donors = _action_donors(library, offset)
    if len(donors) < 2:
        return
    positions = list(range(len(parent.fragments) + 1))
    positions = positions[offset % len(positions):] + positions[:offset % len(positions)]
    for pair_index, (first, second) in enumerate(_mixed_donor_pairs(library, offset)):
        if first == second:
            continue
        third = next((donor for donor in donors[pair_index % len(donors):]
                      + donors[:pair_index % len(donors)] if donor not in (first, second)), None)
        chains = ((first, second),) if third is None else ((first, second), (first, second, third))
        for position in positions:
            for chain in chains:
                width = min(len(chain), len(parent.fragments) - position)
                yield _replace_chain(parent, position, width, chain), (
                    f"chain-{position}-" + "-".join(fragment.fragment_id for fragment in chain)), tuple(
                        range(position, position + len(chain)))


def _wait_fallback_proposals(parent: Any, library: tuple[FeedbackFragmentV1, ...],
                            offset: int) -> Iterator[Proposal]:
    """Compare reserving the main action with explicit native-legal fillers.

    The existing runtime chooses the first legal guarded GCD. A single rule
    deliberately waits when unavailable; adding later rules is the searched
    fallback, not a runtime-wide cancellation of intentional waiting.
    """
    donors = _action_donors(library, offset)
    positions = list(range(len(parent.fragments)))
    if positions:
        positions = positions[offset % len(positions):] + positions[:offset % len(positions)]
    for position in positions:
        fragment = parent.fragments[position]
        if not fragment.gcd_rules:
            continue
        primary = fragment.gcd_rules[0]
        choices = [("wait-only", (primary,), fragment.accepted_gcd_limit)]
        for donor in donors:
            if not donor.gcd_rules or donor.gcd_rules[0].action_ref == primary.action_ref:
                continue
            filler = donor.gcd_rules[0]
            choices.extend((
                (f"fallback-{donor.fragment_id}", (primary, filler), fragment.accepted_gcd_limit),
                (f"fallback-first-{donor.fragment_id}", (filler, primary), fragment.accepted_gcd_limit),
                (f"fallback-two-gcd-{donor.fragment_id}", (primary, filler), 2),
            ))
        for label, rules, limit in choices:
            changed = list(parent.fragments)
            changed[position] = replace(fragment, gcd_rules=rules, accepted_gcd_limit=limit)
            yield replace(parent, fragments=tuple(changed)), f"{label}-at-{position}", (position,)


def _proposal_families(parent: Any, library: tuple[FeedbackFragmentV1, ...],
                       offset: int) -> dict[str, Iterator[Proposal]]:
    if isinstance(parent, SourceFragmentWaveProgramV1):
        families = _source_families(parent, library, donor_offset=offset)
    else:
        families = _family_proposals(parent, library, donor_offset=offset)
        families["two_opt_reversal"] = _reversal_proposals(parent)
        families["position_feedback"] = _position_feedback_proposals(parent, offset)
    families["replace_two"] = _mixed_two_proposals(parent, library, offset)
    families["joint_short_chain"] = _joint_short_chain_proposals(parent, library, offset)
    families["wait_or_fallback"] = _wait_fallback_proposals(parent, library, offset)
    # Joint/action-order coverage gets a turn before optional scalar tuning.
    order = ("replace_two", "joint_short_chain", "wait_or_fallback", "two_opt_reversal")
    return {**{family: families[family] for family in order},
            **{family: iterator for family, iterator in families.items() if family not in order}}


def build_d15_block_panel_v1(
    generation: int, parent_manifests: Sequence[Mapping[str, Any]],
    source_pool: Mapping[str, Any], baseline_panel: Mapping[str, Any], *,
    candidate_budget: int = 128,
) -> dict[str, Any]:
    """Keep exact elites/guides, then allocate joint edits across both branches."""
    if type(generation) is not int or generation < 1:
        raise ValueError("generation must be a positive integer")
    if type(candidate_budget) is not int or candidate_budget < 1:
        raise ValueError("candidate_budget must be a positive integer")
    baselines = baseline_manifests_v1(baseline_panel)
    sources = [route_wave_program_from_dict_v1(row["program"]) for row in baselines]
    owned = frozenset(ref for source in sources for ref in source.route_owned_action_refs)
    supplied = [_parent(row) for row in parent_manifests]
    if not supplied or len({program.program_id for program in supplied}) != len(supplied):
        raise ValueError("D15 needs distinct exact search parents")
    if any(program.action_refs() & owned for program in supplied):
        raise ValueError("D15 exact search parent contains a route-owned action")
    library_by_kind: dict[str, dict[str, FeedbackFragmentV1]] = {"source": {}, "independent": {}}
    for raw in source_pool["fragments"]:
        fragment = feedback_fragment_from_dict_v1(raw)
        for kind, destination in library_by_kind.items():
            cleaned = _clean_fragment(fragment, owned, source_owned_off_gcd=kind == "source")
            if cleaned is None:
                continue
            key = _canonical(cleaned.behavior_dict())
            prior = destination.get(key)
            destination[key] = cleaned if prior is None else replace(prior,
                source_refs=tuple(dict.fromkeys((*prior.source_refs, *cleaned.source_refs))))
    libraries = {kind: tuple(rows.values()) for kind, rows in library_by_kind.items()}
    if not libraries["source"]:
        raise ValueError("D15 needs observed/source skill fragments")
    programs: list[Any] = []
    manifests: dict[str, dict[str, Any]] = {}
    by_behavior = {row["behavior_key"]: row["candidate_id"] for row in baselines}
    operations: list[dict[str, Any]] = []
    families, branch_counts, parent_counts, positions = Counter(), Counter(), Counter(), Counter()
    aliases: dict[str, str] = {}

    def add(program: Any, parent_id: str, family: str, label: str,
            edited: tuple[int, ...] = (), *, exact: Mapping[str, Any] | None = None) -> str | None:
        key = program.behavior_key()
        if key in by_behavior:
            return by_behavior[key]
        if len(programs) >= candidate_budget:
            return None
        if exact is None:
            program = replace(program, program_id=f"d15-g{generation}-trajectory-candidate-{len(programs):04d}",
                parent_program_id=parent_id, source_refs=tuple(dict.fromkeys((*program.source_refs,
                    SCHEMA, f"d15:g{generation}:{family}:{label}",
                    *(ref for fragment in program.fragments for ref in fragment.source_refs)))))
        candidate_id = program.program_id
        if candidate_id in manifests or candidate_id in FULL_SOURCE_IDS:
            raise ValueError("D15 candidate identity collides with another program")
        branch = "source" if isinstance(program, SourceFragmentWaveProgramV1) else "independent"
        if exact is not None:
            manifest = deepcopy(dict(exact))
        else:
            manifest = {"candidate_id": candidate_id, "role": "SEARCHED",
                "behavior_key": key, "program": program.to_dict(),
                "search_lineage": {"branch": branch, "parent_candidate_id": parent_id}}
            parent_metadata = manifests.get(parent_id, {})
            if "source_guide" in parent_metadata:
                manifest["source_guide"] = deepcopy(parent_metadata["source_guide"])
        programs.append(program)
        manifests[candidate_id] = manifest
        by_behavior[key] = candidate_id
        families[family] += 1
        branch_counts[branch] += 1
        parent_counts[parent_id] += 1
        positions.update(f"{parent_id}:{position}" for position in edited)
        operations.append({"candidate_id": candidate_id, "parent_program_id": parent_id,
            "operation_family": family, "operation": label, "edited_positions": list(edited),
            "program_kind": "FULL_SOURCE_COMPOSITION" if branch == "source"
                            else "INDEPENDENT_OFFLINE_FRAGMENT_PROGRAM"})
        return candidate_id

    for manifest, parent in zip(parent_manifests, supplied):
        alias = add(parent, parent.program_id, "zero_edit", "exact-parent", exact=manifest)
        if alias is None:
            raise ValueError("candidate budget cannot retain all exact search parents")
        aliases[parent.program_id] = alias
    guides = []
    for manifest in source_pool["parent_manifests"]:
        original = _parent(manifest)
        if not isinstance(original, FragmentWaveProgramV1):
            raise ValueError("offline guides must be independent fragment programs")
        fragments = tuple(cleaned for fragment in original.fragments
            if (cleaned := _clean_fragment(fragment, owned, source_owned_off_gcd=False)) is not None)
        tail = _clean_fragment(original.tail, owned, source_owned_off_gcd=False)
        if tail is None:
            raise ValueError("offline guide has no non-route-owned observed tail")
        guide = replace(original, fragments=fragments, tail=tail)
        exact = deepcopy(dict(manifest))
        if guide.behavior_key() != original.behavior_key():
            guide = replace(guide, program_id=f"{guide.program_id}::route-owned-filtered")
            exact.update(candidate_id=guide.program_id, behavior_key=guide.behavior_key(), program=guide.to_dict())
        candidate_id = add(guide, guide.program_id, "whole_offline_guide", "observed-guide", exact=exact)
        if candidate_id is None:
            raise ValueError("candidate budget cannot retain exact parents and independent guide seeds")
        guides.append(guide)
    mandatory_count = len(programs)
    mandatory_independent_count = branch_counts["independent"]
    independent_edit_minimum = ceil((candidate_budget - mandatory_count) / 4)

    # Small source seeds give source-only parents a genuine multi-action joint
    # neighborhood. Independent guides are reseeded every generation, not just
    # the first generation; no performance claim is attached to these seeds.
    for index, source in enumerate(sources):
        if len(programs) >= candidate_budget - independent_edit_minimum:
            break
        donors = _action_donors(libraries["source"], (generation - 1) * 5 + index)
        chain = tuple(donors[position % len(donors)] for position in range(3))
        entries = tuple(SourceFragmentBlockEntryV1((index + generation - 1) % 4 + position)
                        for position in range(3))
        add(SourceFragmentWaveProgramV1(f"d15-source-seed-{index}", source, chain,
            source_refs=(source.program_id,), block_entries=entries), source.program_id,
            "scheduled_multiblock_seed", "three-action-blocks")

    mutation_parents = {program.behavior_key(): program for program in programs}
    queues: dict[str, dict[str, deque]] = {"independent": {}, "source": {}}
    rotations = {}
    for index, parent in enumerate(mutation_parents.values()):
        branch = "source" if isinstance(parent, SourceFragmentWaveProgramV1) else "independent"
        library = libraries[branch]
        offset = ((generation - 1) * 13 + index * 5) % len(library)
        rotations[parent.program_id] = offset
        for family, iterator in _proposal_families(parent, library, offset).items():
            queues[branch].setdefault(family, deque()).append((parent, iterator))
    for branch_queues in queues.values():
        for index, queue in enumerate(branch_queues.values()):
            queue.rotate(-((generation - 1) * 7 + index * 3) % len(queue))

    def turn(branch: str, family: str, *, pair_turn: bool = False) -> bool:
        queue = queues[branch].get(family)
        if not queue:
            return False
        while queue:
            parent, iterator = queue.popleft()
            before = len(programs)
            for proposal, label, edited in iterator:
                add(proposal, parent.program_id, family, label, edited)
                if len(programs) != before:
                    # A mixed replacement's reverse receives the same turn.
                    # Thus two free slots suffice, rather than needing another
                    # complete family/parent round to reach its reversed order.
                    if pair_turn and "-order-0" in label and len(programs) < candidate_budget:
                        following = next(iterator, None)
                        if following is not None:
                            add(following[0], parent.program_id, family, following[1], following[2])
                    queue.append((parent, iterator))
                    return True
                if len(programs) == candidate_budget:
                    return False
        del queues[branch][family]
        return False

    # Mixed actions must get real budget before the much larger threshold and
    # timeout families. Both branches get the forward/reverse pair if possible.
    for branch in ("independent", "source"):
        independent_shortfall = max(0, mandatory_independent_count + independent_edit_minimum
                                    - branch_counts["independent"])
        if len(programs) < candidate_budget and (
                branch == "independent" or candidate_budget - len(programs) >= independent_shortfall + 2):
            turn(branch, "replace_two", pair_turn=True)
    while branch_counts["independent"] < mandatory_independent_count + independent_edit_minimum:
        before = len(programs)
        for family in tuple(queues["independent"]):
            turn("independent", family, pair_turn=family == "replace_two")
            if branch_counts["independent"] >= mandatory_independent_count + independent_edit_minimum:
                break
        if len(programs) == before or len(programs) == candidate_budget:
            break
    while len(programs) < candidate_budget and any(queues.values()):
        before = len(programs)
        families_to_visit = tuple(dict.fromkeys(family for branch in ("source", "independent")
                                                for family in queues[branch]))
        for family in families_to_visit:
            for branch in ("source", "independent"):
                turn(branch, family, pair_turn=family == "replace_two")
                if len(programs) == candidate_budget:
                    break
            if len(programs) == candidate_budget:
                break
        if len(programs) == before:
            break
    if len(programs) != candidate_budget:
        raise ValueError("D15 neighborhoods cannot supply the requested distinct candidate budget")
    if branch_counts["independent"] < mandatory_independent_count + independent_edit_minimum:
        raise ValueError("D15 independent guide neighborhood cannot supply its search allocation")
    return {"schema": f"{SCHEMA}/panel", "generation": generation,
        "candidate_count": len(programs), "manifests": [*baselines, *manifests.values()],
        "coverage": {"complete_source_candidate_ids": list(FULL_SOURCE_IDS),
            "primary_floor": FULL_SOURCE_IDS[0], "zero_edit_complete_sources_always_retained": True,
            "source_burst_configuration_unchanged": True, "block_off_gcd_actions_removed": True,
            "parent_program_ids": [program.program_id for program in supplied],
            "parent_no_edit_candidate_ids": aliases, "all_search_parents_retained": True,
            "independent_whole_offline_guides_seeded": True, "offline_guide_count": len(guides),
            "independent_guide_seeded_every_generation": True,
            "independent_mutation_slot_minimum": independent_edit_minimum,
            "independent_mutation_slots_used": branch_counts["independent"] - mandatory_independent_count,
            "search_branch_candidate_counts": dict(branch_counts),
            "branch_quota_is_search_allocation_not_promotion": True,
            "mixed_action_pairs_precede_repeated_donors": True,
            "mixed_action_reverse_gets_same_budget_turn": True,
            "wait_only_retained_as_explicit_legal_choice": True,
            "library_skill_fragment_count": len(libraries["source"]),
            "source_pool_coverage": deepcopy(source_pool["coverage"]),
            "source_pool_rotation_offsets_by_parent": rotations,
            "operation_family_candidate_counts": dict(families),
            "parent_candidate_counts": dict(parent_counts), "position_edit_candidate_counts": dict(positions),
            "candidate_operations": operations, "heldout_rows_consumed": 0,
            "behavior_dedup_is_wire_equality_not_runtime_equivalence": True}}


def _ranked_native_items(summary: Mapping[str, Any], panel: Mapping[str, Any]
                         ) -> list[tuple[Mapping[str, Any], Mapping[str, Any], str, Any]]:
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    groups = {candidate_id: group["group_id"] for group in
              summary["runtime_equivalence_groups"]["groups"] for candidate_id in group["member_candidate_ids"]}
    source_groups = {groups[candidate_id] for candidate_id in FULL_SOURCE_IDS if candidate_id in groups}
    ranked = sorted((row for row in summary["selection_receipt"]["candidate_summaries"]
        if row["candidate_id"] in by_id and row["candidate_id"] not in FULL_SOURCE_IDS
        and row["all_seed_endpoints_technically_valid"] is True
        and row.get("mean_successor_focal_effective_dps") is not None
        and row["candidate_id"] in groups
        and groups[row["candidate_id"]] not in source_groups),
        key=lambda row: (-row["mean_successor_focal_effective_dps"], row["candidate_id"]))
    return [(score, by_id[score["candidate_id"]], groups[score["candidate_id"]],
             _parent(by_id[score["candidate_id"]])) for score in ranked]


def select_d15_elites_v1(summary: Mapping[str, Any], panel: Mapping[str, Any], *,
                         count: int = 8, independent_slots: int = 2) -> dict[str, Any]:
    """Reserve independent trajectories among the native groups actually found.

    A short wave can collapse all proposals onto source behavior. Return an
    explicit source-only fallback, rather than inventing eight search parents.
    """
    if type(count) is not int or count < 1:
        raise ValueError("count must be a positive integer")
    if type(independent_slots) is not int or independent_slots < 0:
        raise ValueError("independent_slots must be a nonnegative integer")
    ranked = _ranked_native_items(summary, panel)
    native_count = len({item[2] for item in ranked})
    requested_count, count = count, min(count, native_count)
    selected = [ranked[0]] if count else []
    seen = {item[2] for item in selected}
    target = min(independent_slots, count - bool(selected and isinstance(selected[0][3], SourceFragmentWaveProgramV1)))
    for item in ranked:
        independent_count = sum(isinstance(row[3], FragmentWaveProgramV1) for row in selected)
        if independent_count >= target:
            break
        if isinstance(item[3], FragmentWaveProgramV1) and item[2] not in seen:
            selected.append(item)
            seen.add(item[2])
    labels = {_diversity_label(item[3]) for item in selected}
    for item in ranked:
        if len(selected) == count:
            break
        label = _diversity_label(item[3])
        if item[2] not in seen and label not in labels:
            selected.append(item)
            seen.add(item[2])
            labels.add(label)
    for item in ranked:
        if len(selected) == count:
            break
        if item[2] not in seen:
            selected.append(item)
            seen.add(item[2])
    return {"schema": f"{SCHEMA}/elites", "parent_manifests": [deepcopy(item[1]) for item in selected],
        "coverage": {"elite_candidate_ids": [item[0]["candidate_id"] for item in selected],
            "elite_native_group_ids": [item[2] for item in selected],
            "distinct_native_group_count": len(selected),
            "elite_count_requested": requested_count, "available_non_source_native_group_count": native_count,
            "search_parent_status": "NATIVE_DISTINCT_PARENTS_SELECTED" if selected
                else "NO_NON_SOURCE_NATIVE_PARENT_RETAIN_FULL_BASELINES",
            "independent_branch_slots_requested": independent_slots,
            "independent_branch_slots_retained": sum(isinstance(item[3], FragmentWaveProgramV1) for item in selected),
            "branch_quota_is_search_allocation_not_promotion": True,
            "all_elites_distinct_from_complete_sources_on_training_seeds": True,
            "positive_mean_delta_required_for_search_parent": False,
            "heldout_rows_consumed": 0,
            "cat_floor_eligible_elite_ids": [item[0]["candidate_id"] for item in selected
                if item[0].get("comparison_vs_retention", {}).get("eligible_for_heldout_nomination") is True]}}


def diverse_finalists_v1(summary: Mapping[str, Any], panel: Mapping[str, Any], *, count: int = 8) -> dict[str, Any]:
    """Best available native-distinct DPS proposals plus all three references."""
    if type(count) is not int or count < 1:
        raise ValueError("count must be a positive integer")
    ranked = _ranked_native_items(summary, panel)
    selected, seen = [], set()
    for item in ranked:
        if item[2] not in seen:
            selected.append(item)
            seen.add(item[2])
        if len(selected) == count:
            break
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    return {"manifests": [*(deepcopy(by_id[candidate_id]) for candidate_id in FULL_SOURCE_IDS),
                           *(deepcopy(item[1]) for item in selected)],
        "coverage": {"complete_source_candidate_ids": list(FULL_SOURCE_IDS),
            "finalist_ids": [item[0]["candidate_id"] for item in selected],
            "finalist_native_group_ids": [item[2] for item in selected],
            "finalist_count_requested": count, "finalist_count_available": len(selected),
            "finalist_status": "NATIVE_DISTINCT_FINALISTS_SELECTED" if selected
                else "NO_NON_SOURCE_NATIVE_FINALIST_RETAIN_FULL_BASELINES",
            "branch_quota_used_for_finalists": False, "ranked_by_training_mean": True,
            "training_objective": "MEAN_FOCAL_EFFECTIVE_DPS",
            "heldout_rows_consumed": 0}}


def derive_d15_campaign_authority_v1(base: Mapping[str, Any], panel: Mapping[str, Any], *, profile: Any) -> dict[str, Any]:
    """Compile D15 proposals against an explicitly supplied registered profile.

    The profile supplies the transport schema, lane count and exact seed
    cohorts; this helper neither registers a D15 campaign nor creates fresh
    cohorts. Reusing an existing profile is compilation/smoke evidence, not a
    newly independent D15 search or confirmation experiment.
    """
    authority = derive_d13_campaign_authority_v1(base, panel, profile=profile)
    authority["derivation_receipt"]["schema"] = f"{SCHEMA}/authority_derivation"
    authority["derivation_receipt"]["generation"] = panel.get("generation")
    authority["derivation_receipt"]["earlier_512_pairs_used_for_tuning"] = False
    return authority
