"""Multi-generation whole-program edits over exact source and offline guides.

Training ranks native execution groups, not eight wire variants of one prefix.
Finite interventions can enter after an accepted-GCD checkpoint or a current
state guard while the complete source controller runs between interventions.
Independent offline fragment programs remain searchable as complete programs.
"""
from __future__ import annotations

from collections import Counter, deque
from copy import deepcopy
from dataclasses import replace
import json
from typing import Any, Iterator, Mapping, Sequence

from .causal_guard_v1 import ObservableCausalGuardV1
from .offline_route_d12_search_v1 import _family_proposals
from .offline_route_d13_search_v1 import (
    FULL_SOURCE_IDS, baseline_manifests_v1, derive_d13_campaign_authority_v1,
)
from .offline_route_program_v1 import route_wave_program_from_dict_v1
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, feedback_fragment_from_dict_v1,
)
from .offline_wave_source_fragment_program_v1 import (
    SourceFragmentBlockEntryV1, SourceFragmentWaveProgramV1,
)


SCHEMA = "offline_route_d14_multigeneration_block_search/v1"
Proposal = tuple[Any, str, tuple[int, ...]]


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _manifest(program: Any) -> dict[str, Any]:
    return {"candidate_id": program.program_id, "role": "SEARCHED",
            "behavior_key": program.behavior_key(), "program": program.to_dict()}


def _parent(manifest: Mapping[str, Any]) -> Any:
    program = route_wave_program_from_dict_v1(manifest["program"])
    if not isinstance(program, (FragmentWaveProgramV1, SourceFragmentWaveProgramV1)):
        raise ValueError("D14 search parent must be a complete fragment or source-block program")
    if manifest.get("role") != "SEARCHED" or manifest["candidate_id"] != program.program_id:
        raise ValueError("D14 search parent identity differs from its manifest")
    if manifest.get("behavior_key", program.behavior_key()) != program.behavior_key():
        raise ValueError("D14 search parent behavior differs from its manifest")
    return program


def _clean_fragment(fragment: FeedbackFragmentV1, owned: frozenset, *,
                    source_owned_off_gcd: bool) -> FeedbackFragmentV1 | None:
    gcd = tuple(rule for rule in fragment.gcd_rules if rule.action_ref not in owned)
    queue = tuple(rule for rule in fragment.queue_rules if rule.action_ref not in owned)
    off = () if source_owned_off_gcd else tuple(
        rule for rule in fragment.off_gcd_once if rule.action_ref not in owned)
    if not (gcd or queue or off):
        return None
    return replace(fragment, gcd_rules=gcd, queue_rules=queue, off_gcd_once=off)


def _entries(program: SourceFragmentWaveProgramV1) -> tuple[SourceFragmentBlockEntryV1, ...]:
    return program.block_entries or tuple(SourceFragmentBlockEntryV1() for _ in program.fragments)


def _reversal_proposals(parent: Any) -> Iterator[Proposal]:
    for left in range(len(parent.fragments)):
        for right in range(left + 2, len(parent.fragments) + 1):
            yield (replace(parent, fragments=parent.fragments[:left]
                           + tuple(reversed(parent.fragments[left:right]))
                           + parent.fragments[right:]), f"reverse-{left}-{right}",
                   tuple(range(left, right)))


def _position_feedback_proposals(parent: Any, rotation: int) -> Iterator[Proposal]:
    positions = tuple(range(len(parent.fragments)))
    if positions:
        offset = rotation % len(positions)
        positions = positions[offset:] + positions[:offset]
    for position in positions:
        changed = list(parent.fragments)
        duration = 500 if changed[position].max_elapsed_ms != 500 else 1_000
        changed[position] = replace(changed[position], max_elapsed_ms=duration)
        yield replace(parent, fragments=tuple(changed)), f"position-{position}-timeout-{duration}", (position,)


def _source_families(parent: SourceFragmentWaveProgramV1,
                     library: tuple[FeedbackFragmentV1, ...], *,
                     donor_offset: int) -> dict[str, Iterator[Proposal]]:
    entries = _entries(parent)
    # The old fragment neighborhood supplies skill/queue/wait edits. Its tail
    # is only a generator placeholder; the exact full source remains the tail.
    proxy = FragmentWaveProgramV1(parent.program_id, parent.fragments, library[0])

    def convert(family: str, proposals: Iterator[Proposal]) -> Iterator[Proposal]:
        for changed, label, positions in proposals:
            mapped = entries
            if family == "insert":
                position = positions[0]
                checkpoint = (entries[position].after_accepted_gcd_count
                              if position < len(entries) else
                              entries[-1].after_accepted_gcd_count + 1 if entries else 0)
                mapped = entries[:position] + (SourceFragmentBlockEntryV1(checkpoint),) + entries[position:]
            elif family == "delete":
                position, width = positions[0], len(positions)
                mapped = entries[:position] + entries[position + width:]
            elif family == "repeat":
                position, width = positions[0], len(positions)
                copied = tuple(replace(entry, after_accepted_gcd_count=entries[position].after_accepted_gcd_count)
                               for entry in entries[position:position + width])
                mapped = entries[:position] + copied + entries[position:]
            if not changed.fragments:
                continue  # The exact zero-edit full source already has its own lane.
            yield replace(parent, fragments=changed.fragments, block_entries=mapped), label, positions

    result = {family: convert(family, proposals) for family, proposals in
              _family_proposals(proxy, library, donor_offset=donor_offset).items()
              if family != "replace_tail"}
    result["two_opt_reversal"] = _reversal_proposals(parent)
    result["position_feedback"] = _position_feedback_proposals(parent, donor_offset)

    def checkpoints() -> Iterator[Proposal]:
        for shift in (1, -1, 2, -2):
            for position, entry in enumerate(entries):
                checkpoint = max(0, entry.after_accepted_gcd_count + shift)
                if position > 0:
                    checkpoint = max(checkpoint, entries[position - 1].after_accepted_gcd_count)
                if position + 1 < len(entries):
                    checkpoint = min(checkpoint, entries[position + 1].after_accepted_gcd_count)
                if checkpoint == entry.after_accepted_gcd_count:
                    continue
                changed = list(entries)
                changed[position] = replace(entry, after_accepted_gcd_count=checkpoint)
                yield replace(parent, block_entries=tuple(changed)), f"checkpoint-{position}-{shift}", (position,)

    def entry_states() -> Iterator[Proposal]:
        guards = (None, *(ObservableCausalGuardV1(target_index=0, target_hp_pct_lte=hp)
                          for hp in (70, 40, 20)),
                  *(ObservableCausalGuardV1(rage_gte=rage) for rage in (30, 60)),
                  ObservableCausalGuardV1(attackable_target_count_gte=2))
        for index, guard in enumerate(guards):
            for position, entry in enumerate(entries):
                if guard == entry.guard:
                    continue
                changed = list(entries)
                changed[position] = replace(entry, guard=guard)
                yield replace(parent, block_entries=tuple(changed)), f"entry-state-{position}-{index}", (position,)

    result["checkpoint_shift"] = checkpoints()
    result["block_entry_state"] = entry_states()
    return result


def build_d14_block_panel_v1(
    generation: int, parent_manifests: Sequence[Mapping[str, Any]],
    source_pool: Mapping[str, Any], baseline_panel: Mapping[str, Any], *,
    candidate_budget: int = 128,
) -> dict[str, Any]:
    """Keep exact parents and sources, then search balanced whole-program edits."""
    if type(generation) is not int or generation < 1:
        raise ValueError("generation must be a positive integer")
    if type(candidate_budget) is not int or candidate_budget < 1:
        raise ValueError("candidate_budget must be a positive integer")
    baselines = baseline_manifests_v1(baseline_panel)
    sources = [route_wave_program_from_dict_v1(row["program"]) for row in baselines]
    owned = frozenset(ref for source in sources for ref in source.route_owned_action_refs)
    supplied = [_parent(row) for row in parent_manifests]
    if not supplied or len({program.program_id for program in supplied}) != len(supplied):
        raise ValueError("D14 needs distinct exact search parents")
    if len(supplied) > candidate_budget:
        raise ValueError("candidate budget cannot retain all exact parents")
    if any(program.action_refs() & owned for program in supplied):
        raise ValueError("D14 exact search parent contains a route-owned action")
    raw_library = tuple(feedback_fragment_from_dict_v1(row) for row in source_pool["fragments"])
    # Preserve source provenance even when several donors produce one behavior.
    skill_by_key: dict[str, FeedbackFragmentV1] = {}
    independent_by_key: dict[str, FeedbackFragmentV1] = {}
    for fragment in raw_library:
        for source_owned, destination in ((True, skill_by_key), (False, independent_by_key)):
            cleaned = _clean_fragment(fragment, owned, source_owned_off_gcd=source_owned)
            if cleaned is not None:
                key = _canonical(cleaned.behavior_dict())
                prior = destination.get(key)
                destination[key] = cleaned if prior is None else replace(prior,
                    source_refs=tuple(dict.fromkeys((*prior.source_refs, *cleaned.source_refs))))
    skills, independent_library = tuple(skill_by_key.values()), tuple(independent_by_key.values())
    if not skills:
        raise ValueError("D14 needs confirmed/source skill fragments")
    programs: list[Any] = []
    by_behavior = {row["behavior_key"]: row["candidate_id"] for row in baselines}
    operations, aliases = [], {}
    families, parents, positions = Counter(), Counter(), Counter()
    used_fragments: set[str] = set()

    def add(program: Any, parent_id: str, family: str, label: str,
            edited: tuple[int, ...] = (), *, exact_manifest: Mapping[str, Any] | None = None) -> str | None:
        key = program.behavior_key()
        if key in by_behavior:
            return by_behavior[key]
        if len(programs) == candidate_budget:
            return None
        if exact_manifest is None:
            candidate_id = f"d14-g{generation}-block-candidate-{len(programs):04d}"
            refs = tuple(dict.fromkeys((*program.source_refs, SCHEMA,
                f"d14:g{generation}:{family}:{label}",
                *(ref for fragment in program.fragments for ref in fragment.source_refs))))
            program = replace(program, program_id=candidate_id,
                              parent_program_id=parent_id, source_refs=refs)
        candidate_id = program.program_id
        if candidate_id in {row.program_id for row in programs} or candidate_id in FULL_SOURCE_IDS:
            raise ValueError("D14 candidate identity collides with another program")
        programs.append(program)
        by_behavior[key] = candidate_id
        families[family] += 1
        parents[parent_id] += 1
        positions.update(f"{parent_id}:{position}" for position in edited)
        used_fragments.update(fragment.fragment_id for fragment in program.fragments)
        operations.append({"candidate_id": candidate_id, "parent_program_id": parent_id,
            "operation_family": family, "operation": label, "edited_positions": list(edited),
            "program_kind": "FULL_SOURCE_COMPOSITION" if isinstance(program, SourceFragmentWaveProgramV1)
                            else "INDEPENDENT_OFFLINE_FRAGMENT_PROGRAM"})
        return candidate_id

    for manifest, parent in zip(parent_manifests, supplied):
        aliases[parent.program_id] = add(parent, parent.program_id, "zero_edit", "exact-parent",
                                         exact_manifest=manifest)
    guides = []
    for manifest in source_pool["parent_manifests"]:
        original = _parent(manifest)
        if not isinstance(original, FragmentWaveProgramV1):
            raise ValueError("offline guides must be independent complete fragment programs")
        fragments = tuple(cleaned for fragment in original.fragments
            if (cleaned := _clean_fragment(fragment, owned, source_owned_off_gcd=False)) is not None)
        tail = _clean_fragment(original.tail, owned, source_owned_off_gcd=False)
        if tail is None:
            raise ValueError("offline guide has no non-route-owned continuous tail")
        guide = replace(original, fragments=fragments, tail=tail)
        if guide.behavior_key() != original.behavior_key():
            guide = replace(guide, program_id=f"{original.program_id}::route-owned-filtered")
        guides.append(guide)
    mutation_parents = list(supplied)
    if generation == 1:
        # Complete independent guide lanes and full-source compositions are
        # seeds, not another set of only first-action donor replacements.
        for guide in guides:
            add(guide, guide.program_id, "whole_offline_guide", "complete-guide", exact_manifest=_manifest(guide))
            mutation_parents.append(guide)
        for guide_index, guide in enumerate(guides):
            fragments = tuple(cleaned for fragment in guide.fragments
                if (cleaned := _clean_fragment(fragment, owned, source_owned_off_gcd=True)) is not None)
            if not fragments:
                continue
            for source_index, source in enumerate(sources):
                # Rotate entry checkpoints across sources and guide actors.
                start = (guide_index + source_index) % 4
                entries = tuple(SourceFragmentBlockEntryV1(start + index) for index in range(len(fragments)))
                program = SourceFragmentWaveProgramV1(
                    f"d14-guide-seed-{guide_index}-{source_index}", source, fragments,
                    source_refs=guide.source_refs, parent_program_id=guide.program_id,
                    block_entries=entries)
                candidate_id = add(program, guide.program_id, "whole_guide_source_blocks", "complete-guide-scheduled")
                if candidate_id is not None and candidate_id not in FULL_SOURCE_IDS:
                    mutation_parents.append(next(row for row in programs if row.program_id == candidate_id))
    # Every generation also has a multi-block entry seed for each controller;
    # checkpoints 0/1/2/3 occur across the deterministic source/seed rotation.
    for index, source in enumerate(sources):
        rotation = ((generation - 1) * 13 + index * 5) % len(skills)
        fragments = tuple(skills[(rotation + position) % len(skills)] for position in range(3))
        entries = tuple(SourceFragmentBlockEntryV1((index + generation - 1) % 4 + position)
                        for position in range(3))
        program = SourceFragmentWaveProgramV1(f"d14-source-seed-{index}", source, fragments,
            source_refs=(source.program_id,), block_entries=entries)
        candidate_id = add(program, source.program_id, "scheduled_multiblock_seed", "three-block-entry")
        if candidate_id is not None and candidate_id not in FULL_SOURCE_IDS:
            mutation_parents.append(next(row for row in programs if row.program_id == candidate_id))
    # A family takes one turn, then changes parent; a duplicate consumes no
    # candidate slot. This covers families without letting the first actor's
    # many positions exhaust the finite generation budget.
    family_queues: dict[str, deque] = {}
    rotations = {}
    unique_parents = {parent.behavior_key(): parent for parent in mutation_parents}
    for index, parent in enumerate(unique_parents.values()):
        library = skills if isinstance(parent, SourceFragmentWaveProgramV1) else independent_library
        offset = ((generation - 1) * 13 + index * 5) % len(library)
        rotations[parent.program_id] = offset
        if isinstance(parent, SourceFragmentWaveProgramV1):
            proposals = _source_families(parent, library, donor_offset=offset)
        else:
            proposals = _family_proposals(parent, library, donor_offset=offset)
            proposals["two_opt_reversal"] = _reversal_proposals(parent)
            proposals["position_feedback"] = _position_feedback_proposals(parent, offset)
        for family, iterator in proposals.items():
            family_queues.setdefault(family, deque()).append((parent, iterator))
    # Families start at different actors/program kinds, not all at elite zero.
    # Position feedback similarly rotates the edited checkpoint within a guide.
    for index, queue in enumerate(family_queues.values()):
        queue.rotate(-((generation - 1) * 7 + index * 3) % len(queue))
    while family_queues and len(programs) < candidate_budget:
        for family in tuple(family_queues):
            queue = family_queues[family]
            while queue:
                parent, iterator = queue.popleft()
                before = len(programs)
                for proposal, label, edited in iterator:
                    add(proposal, parent.program_id, family, label, edited)
                    if len(programs) != before:
                        queue.append((parent, iterator))
                        break
                if len(programs) != before:
                    break
            if not queue:
                del family_queues[family]
            if len(programs) == candidate_budget:
                break
    if len(programs) != candidate_budget:
        raise ValueError("D14 neighborhoods cannot supply the requested distinct candidate budget")
    manifests = [*baselines, *(_manifest(program) for program in programs)]
    # Exact elites keep their original complete manifest, including provenance.
    for manifest in parent_manifests:
        candidate_id = aliases[manifest["candidate_id"]]
        if candidate_id == manifest["candidate_id"]:
            manifests[next(index for index, row in enumerate(manifests)
                           if row["candidate_id"] == candidate_id)] = deepcopy(dict(manifest))
    return {"schema": f"{SCHEMA}/panel", "generation": generation,
        "candidate_count": len(programs), "manifests": manifests,
        "coverage": {"complete_source_candidate_ids": list(FULL_SOURCE_IDS),
            "primary_floor": FULL_SOURCE_IDS[0], "zero_edit_complete_sources_always_retained": True,
            "source_burst_configuration_unchanged": True, "block_off_gcd_actions_removed": True,
            "parent_program_ids": [program.program_id for program in supplied],
            "parent_no_edit_candidate_ids": aliases, "all_search_parents_retained": True,
            "independent_whole_offline_guides_seeded": generation == 1,
            "offline_guide_count": len(guides), "library_skill_fragment_count": len(skills),
            "source_pool_coverage": deepcopy(source_pool["coverage"]),
            "source_pool_rotation_offsets_by_parent": rotations,
            "operation_family_candidate_counts": dict(families),
            "parent_candidate_counts": dict(parents), "position_edit_candidate_counts": dict(positions),
            "candidate_operations": operations, "used_library_fragment_ids": sorted(used_fragments),
            "heldout_rows_consumed": 0,
            "behavior_dedup_is_wire_equality_not_runtime_equivalence": True}}


def _diversity_label(program: Any) -> str:
    return _canonical({"kind": "source" if isinstance(program, SourceFragmentWaveProgramV1) else "independent",
        "source": program.source_program.baseline_id if isinstance(program, SourceFragmentWaveProgramV1) else None,
        "actions": [[rule.action_ref.to_wire() if rule.action_ref else None
                     for rule in (*fragment.gcd_rules, *fragment.queue_rules)] for fragment in program.fragments],
        "entries": [entry.to_dict() for entry in _entries(program)]
                   if isinstance(program, SourceFragmentWaveProgramV1) else []})


def select_d14_elites_v1(summary: Mapping[str, Any], panel: Mapping[str, Any], *, count: int = 8) -> dict[str, Any]:
    """Native-distinct diverse training parents; Cat superiority gates nomination."""
    if type(count) is not int or count < 1:
        raise ValueError("count must be a positive integer")
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    groups = {candidate_id: group["group_id"] for group in
              summary["runtime_equivalence_groups"]["groups"] for candidate_id in group["member_candidate_ids"]}
    source_groups = {groups[candidate_id] for candidate_id in FULL_SOURCE_IDS}
    ranked = sorted((row for row in summary["selection_receipt"]["candidate_summaries"]
        if row["candidate_id"] in by_id and row["candidate_id"] not in FULL_SOURCE_IDS
        and row["all_seed_endpoints_technically_valid"] is True
        and groups[row["candidate_id"]] not in source_groups),
        key=lambda row: (-row["mean_successor_focal_effective_damage"], row["candidate_id"]))
    unique, seen = [], set()
    for score in ranked:
        group = groups[score["candidate_id"]]
        if group not in seen:
            seen.add(group)
            unique.append((score, by_id[score["candidate_id"]], group,
                           _diversity_label(_parent(by_id[score["candidate_id"]]))))
    if len(unique) < count:
        raise ValueError(f"D14 training supplies only {len(unique)} distinct non-source native groups; needs {count}")
    selected = unique[:1]
    labels = {unique[0][3]}
    for item in unique[1:]:
        if item[3] not in labels and len(selected) < count:
            selected.append(item)
            labels.add(item[3])
    selected_ids = {item[0]["candidate_id"] for item in selected}
    for item in unique:
        if len(selected) == count:
            break
        if item[0]["candidate_id"] not in selected_ids:
            selected.append(item)
            selected_ids.add(item[0]["candidate_id"])
    eligible = [item[0]["candidate_id"] for item in selected
                if item[0].get("comparison_vs_retention", {}).get("eligible_for_heldout_nomination") is True]
    return {"schema": f"{SCHEMA}/elites", "parent_manifests": [deepcopy(item[1]) for item in selected],
        "coverage": {"elite_candidate_ids": [item[0]["candidate_id"] for item in selected],
            "elite_native_group_ids": [item[2] for item in selected],
            "distinct_native_group_count": len(selected), "distinct_structural_label_count": len(labels),
            "all_elites_distinct_from_complete_sources_on_training_seeds": True,
            "heldout_rows_consumed": 0, "positive_mean_delta_required_for_search_parent": False,
            "cat_floor_eligible_elite_ids": eligible, "training_equivalence_not_future_equivalence": True}}


def diverse_finalists_v1(summary: Mapping[str, Any], panel: Mapping[str, Any], *, count: int = 8) -> dict[str, Any]:
    result = select_d14_elites_v1(summary, panel, count=count)
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    return {"manifests": [*(deepcopy(by_id[candidate_id]) for candidate_id in FULL_SOURCE_IDS),
                           *result["parent_manifests"]],
            "coverage": {**result["coverage"], "complete_source_candidate_ids": list(FULL_SOURCE_IDS),
                         "finalist_ids": result["coverage"]["elite_candidate_ids"]}}


def derive_d14_campaign_authority_v1(base: Mapping[str, Any], panel: Mapping[str, Any], *, profile: Any) -> dict[str, Any]:
    authority = derive_d13_campaign_authority_v1(base, panel, profile=profile)
    authority["derivation_receipt"]["schema"] = f"{SCHEMA}/authority_derivation"
    authority["derivation_receipt"]["generation"] = panel.get("generation")
    authority["derivation_receipt"]["earlier_512_pairs_used_for_tuning"] = False
    return authority
