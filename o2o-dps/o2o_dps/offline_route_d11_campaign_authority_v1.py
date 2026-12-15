"""Freeze a balanced local fragment neighborhood around the D10 nominee.

The old nominee supplies a search parent, not a promoted retention policy.
Its held-out results do not select any D11 candidate or change the gates.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from typing import Any, Iterator, Mapping, Sequence

from .causal_guard_v1 import ObservableCausalGuardV1
from .offline_route_d10_campaign_authority_v1 import build_fragment_panel_v1
from .offline_route_d6_selection_v1 import build_two_wave_selection_contract_from_manifests_v1
from .offline_route_d7_campaign_authority_v1 import (
    D6_AUTHORITY_RELATIVE_PATH, _retention_manifest, validate_d6_compact_base_authority_v1,
)
from .offline_wave_feedback_fragment_library_v1 import build_fury_source_fragment_library_v1
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedQueueV1,
    build_feedback_fragment_variants_v1, fragment_wave_program_from_dict_v1,
)
from .sim_bridge import ActionRef


SCHEMA = "offline_route_d11_fragment_panel/v1"
SEARCHED_COUNT = 128
TIMEOUTS_MS = (500, 1_000, 1_500, 3_000, 5_000)
QUEUE_RAGE_FLOORS = (20, 30, 45, 60)
HS = ActionRef(spell_id=25286, tag=1)


def _selection_parent(summary: Mapping[str, Any]) -> FragmentWaveProgramV1:
    receipt = summary["selection_receipt"]
    frozen = receipt["frozen_candidate"]
    if receipt["nomination_decision"] != "SEARCHED_CANDIDATE_FROZEN_FOR_HELDOUT":
        raise ValueError("D11 needs the frozen D10 selection nominee")
    parent = fragment_wave_program_from_dict_v1(frozen["program"])
    if frozen["role"] != "SEARCHED" or frozen["candidate_id"] != parent.program_id:
        raise ValueError("D10 selection nominee identity differs from its program")
    if len(parent.fragments) != 2 or not any(
        rule.action_ref == ActionRef(spell_id=20662) for rule in parent.fragments[1].gcd_rules
    ):
        raise ValueError("D11 local panel requires the two-fragment D10 Execute successor")
    return parent


def build_d11_fragment_panel_v1(
    d10_selection_summary: Mapping[str, Any],
    confirmed_groups: Sequence[Mapping[str, Any]], *,
    target_index: int = 0, target_is_boss: bool = False,
    candidate_budget: int = SEARCHED_COUNT,
    route_owned_action_refs: Sequence[ActionRef] = (),
) -> dict[str, Any]:
    """Keep exact parents, then explore queue/wait coupling and source blocks.

    Critical mutations are fully enumerated before the remaining budget is
    shared by source replacements, insertions, swaps, deletions and tail edits.
    Source replacements and insertions interleave positions, not just families.
    """
    if candidate_budget != SEARCHED_COUNT:
        raise ValueError("D11 freezes exactly 128 searched candidates")
    parent = _selection_parent(d10_selection_summary)
    owned = frozenset(route_owned_action_refs)
    if parent.action_refs() & owned:
        raise ValueError("D10 seed parent still contains a route-owned action")
    source_panel = build_fragment_panel_v1(
        confirmed_groups, target_index=target_index, target_is_boss=target_is_boss,
        candidate_budget=candidate_budget, route_owned_action_refs=route_owned_action_refs,
    )
    source_coverage = source_panel["coverage"]
    source_by_id = {row["candidate_id"]: fragment_wave_program_from_dict_v1(row["program"])
                    for row in source_panel["manifests"]}
    source_parents = {
        parent_id: replace(source_by_id[candidate_id], program_id=parent_id)
        for parent_id, candidate_id in source_coverage["source_parent_no_edit_candidate_ids"].items()
    }
    library = list(build_fury_source_fragment_library_v1(
        target_index=target_index, target_is_boss=target_is_boss,
    ))
    library.extend(fragment for source_parent in source_parents.values()
                   for fragment in source_parent.fragments)
    composed = replace(parent.tail, fragment_id="d11.source-composed-prefix",
        accepted_gcd_limit=1, max_elapsed_ms=5_000,
        source_refs=tuple(dict.fromkeys((*parent.tail.source_refs, "d11:source-composed-prefix"))))

    programs: list[FragmentWaveProgramV1] = []
    behavior_ids: dict[str, str] = {}
    families: Counter[str] = Counter()
    positions: Counter[str] = Counter()
    timeout_positions: Counter[str] = Counter()
    queue_ids: dict[str, str] = {}
    metadata: list[dict[str, Any]] = []

    def add(program: FragmentWaveProgramV1, family: str, label: str,
            edited_positions: tuple[int, ...] = (), *, ancestor: str | None = None) -> str:
        key = program.behavior_key()
        if key in behavior_ids:
            return behavior_ids[key]
        candidate_id = f"d11-fragment-candidate-{len(programs):04d}"
        refs = tuple(dict.fromkeys((*program.source_refs,
            *((f"d11-fragment-neighborhood:{label}",) if family not in {"seed_parent", "zero_edit"} else ()),
            *(ref for fragment in (*program.fragments, program.tail) for ref in fragment.source_refs))))
        programs.append(replace(program, program_id=candidate_id,
            parent_program_id=ancestor or parent.program_id, source_refs=refs))
        behavior_ids[key] = candidate_id
        families[family] += 1
        positions.update(str(position) for position in edited_positions)
        if family == "timeout":
            timeout_positions.update(str(position) for position in edited_positions)
        metadata.append({"candidate_id": candidate_id, "operation_family": family,
                         "operation": label, "edited_positions": list(edited_positions)})
        return candidate_id

    def mutation(fragments: tuple[FeedbackFragmentV1, ...], *,
                 tail: FeedbackFragmentV1 | None = None) -> FragmentWaveProgramV1:
        return replace(parent, fragments=fragments, tail=tail or parent.tail)

    def change(position: int, fragment: FeedbackFragmentV1) -> FragmentWaveProgramV1:
        changed = list(parent.fragments)
        changed[position] = fragment
        return mutation(tuple(changed))

    seed_candidate_id = add(parent, "seed_parent", "exact-d10-selection-parent")
    aliases = {parent_id: add(source_parent, "zero_edit", parent_id, ancestor=parent_id)
               for parent_id, source_parent in source_parents.items()}

    # Interleave the two positions so finite budgets cannot hide Execute waits.
    for timeout in TIMEOUTS_MS:
        for position, fragment in enumerate(parent.fragments):
            add(change(position, replace(fragment, max_elapsed_ms=timeout)),
                "timeout", f"timeout-{position}-{timeout}", (position,))
    for count in (1, 2, 3):
        for position, fragment in enumerate(parent.fragments):
            add(change(position, replace(fragment, accepted_gcd_limit=count)),
                "accepted_gcd_limit", f"accepted-gcd-{position}-{count}", (position,))

    opening = parent.fragments[0]
    original_hs = next((rule for rule in opening.queue_rules if rule.action_ref == HS), None)
    queue_guard = (original_hs.guard if original_hs is not None else None) or (
        ObservableCausalGuardV1(target_index=target_index, target_attackable_is=True))
    queue_choices = (
        ("original", opening.queue_rules),
        ("keep", ()),
        ("cancel", (GuardedQueueV1(None, queue_guard),)),
        *((f"heroic-rage-{floor}", (GuardedQueueV1(HS,
            replace(queue_guard, rage_gte=float(floor))),)) for floor in QUEUE_RAGE_FLOORS),
    )
    for label, rules in queue_choices:
        queue_ids[label] = add(change(0, replace(opening, queue_rules=rules)),
            "opening_queue", f"queue-{label}", (0,))
    # Joint edits are important: reducing a wait and changing the rage sink can
    # be helpful together even if neither isolated mutation wins.
    for timeout in TIMEOUTS_MS:
        for label, rules in queue_choices:
            add(mutation((replace(opening, queue_rules=rules),
                replace(parent.fragments[1], max_elapsed_ms=timeout))),
                "queue_timeout_joint", f"queue-{label}-execute-timeout-{timeout}", (0, 1))

    Proposal = tuple[FragmentWaveProgramV1, str, str, tuple[int, ...]]

    def replacements() -> Iterator[Proposal]:
        for fragment in library:
            for position in range(len(parent.fragments)):
                yield change(position, fragment), "source_replace", f"source-replace-{position}-{fragment.fragment_id}", (position,)

    def insertions() -> Iterator[Proposal]:
        for fragment in library:
            for position in range(len(parent.fragments) + 1):
                fragments = parent.fragments[:position] + (fragment,) + parent.fragments[position:]
                yield mutation(fragments), "insert", f"insert-{position}-{fragment.fragment_id}", (position,)

    def deletions() -> Iterator[Proposal]:
        for width in (1, 2):
            for position in range(len(parent.fragments) - width + 1):
                fragments = parent.fragments[:position] + parent.fragments[position + width:]
                yield mutation(fragments), "delete", f"delete-{position}-{width}", tuple(range(position, position + width))

    families_to_share = [
        replacements(), insertions(), deletions(),
        iter(((mutation(tuple(reversed(parent.fragments))), "swap", "swap-0-1", (0, 1)),)),
        iter((mutation(parent.fragments, tail=fragment), "replace_tail", f"tail-{fragment.fragment_id}", ())
             for fragment in library),
        iter((change(position, composed), "source_composed_prefix", f"composed-prefix-{position}", (position,))
             for position in range(len(parent.fragments))),
    ]
    while families_to_share and len(programs) < candidate_budget:
        remaining = []
        for family in families_to_share:
            try:
                proposal, operation_family, label, edited = next(family)
            except StopIteration:
                continue
            remaining.append(family)
            add(proposal, operation_family, label, edited)
            if len(programs) == candidate_budget:
                break
        families_to_share = remaining
    # Small observed libraries can contain repeated BT/WW fragments. Once all
    # original block families have participated, use their existing small
    # threshold/count/time variants, still interleaving the two positions.
    variants = [build_feedback_fragment_variants_v1(fragment) for fragment in library]
    for variant_index in range(1, max(map(len, variants))):
        for source_variants in variants:
            if variant_index >= len(source_variants):
                continue
            fragment = source_variants[variant_index]
            for position in range(len(parent.fragments)):
                if len(programs) == candidate_budget:
                    break
                add(change(position, fragment), "source_variant_replace",
                    f"source-variant-replace-{position}-{fragment.fragment_id}", (position,))
            if len(programs) == candidate_budget:
                break
        if len(programs) == candidate_budget:
            break
    if len(programs) != candidate_budget:
        raise ValueError("D11 sources do not supply 128 distinct candidate behaviors")
    return {
        "schema": SCHEMA, "candidate_count": len(programs),
        "manifests": [{"candidate_id": program.program_id, "role": "SEARCHED",
                       "behavior_key": program.behavior_key(), "program": program.to_dict()}
                      for program in programs],
        "coverage": {
            "seed_parent_program_id": parent.program_id,
            "seed_parent_candidate_id": seed_candidate_id,
            "seed_parent_from_d10_selection_only": True,
            "seed_parent_was_promoted": False,
            "source_parent_ids": list(aliases), "source_parent_no_edit_candidate_ids": aliases,
            "confirmed_offline_actor_count": source_coverage["confirmed_offline_actor_count"],
            "route_owned_source_go_actions_removed": source_coverage["route_owned_source_go_actions_removed"],
            "library_fragment_count": len(library),
            "operation_family_candidate_counts": dict(sorted(families.items())),
            "position_edit_candidate_counts": dict(sorted(positions.items())),
            "timeout_edit_candidate_counts_by_position": dict(sorted(timeout_positions.items())),
            "opening_queue_choice_candidate_ids": queue_ids,
            "candidate_operations": metadata,
            "distinct_behavior_count": len(behavior_ids),
            "tail_is_partial_source_composition_not_full_cat_or_contra": True,
        },
    }


def derive_d11_campaign_authority_v1(
    d6_base_authority: Mapping[str, Any],
    d10_selection_summary: Mapping[str, Any],
    confirmed_groups: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Reuse the native route and old retention, rebuilding fresh D11 cohorts."""
    from .offline_route_campaign_profile_v1 import D11_PROFILE
    from scripts import development_offline_route_d6_remote_v1 as remote

    base = validate_d6_compact_base_authority_v1(d6_base_authority)
    original = base["selection_contract"]
    route = original["route"]
    panel = build_d11_fragment_panel_v1(d10_selection_summary, confirmed_groups,
        route_owned_action_refs=tuple(ActionRef.from_wire(row)
            for row in base["native_route_case"]["route_template"].get("route_owned_action_refs", ())))
    contract = build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=D11_PROFILE.campaign_id,
        predecessor_wave_id=route["predecessor_wave_id"], successor_wave_id=route["successor_wave_id"],
        route_cooldown_schedule_id=original["route_cooldown_schedule_id"],
        retention_candidate=_retention_manifest(base), searched_candidate_manifests=panel["manifests"],
        selection_seed_pairs=D11_PROFILE.selection.seed_pairs(D11_PROFILE.partner_seed_offset),
        heldout_seed_pairs=D11_PROFILE.heldout.seed_pairs(D11_PROFILE.partner_seed_offset),
        gate_gap_ms=route["gate_gap_ms"], successor_horizon_ms=route["successor_horizon_ms"],
    )
    authority = remote.build_campaign_authority_v1(selection_contract=contract,
        native_route_case=deepcopy(base["native_route_case"]), profile=D11_PROFILE)
    authority["derivation_receipt"] = {
        "schema": "offline_route_d11_campaign_authority/v1/derivation_receipt",
        "base_d6_authority": D6_AUTHORITY_RELATIVE_PATH,
        "panel_coverage": panel["coverage"],
        "same_native_route_and_cooldown_owner_as_d6": True,
        "same_focal_build_for_all_lanes": True,
        "d10_selection_nominee_used_only_as_seed_parent": True,
        "old_d10_heldout_not_read_for_candidate_selection": True,
        "all_source_parents_preserved_as_zero_edit_candidates": True,
        "retention_manifest_preserved": True,
    }
    return remote.validate_campaign_authority_v1(authority, profile=D11_PROFILE)
