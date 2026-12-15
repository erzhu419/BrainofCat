"""Freeze source-fragment neighborhoods before paired-seed D10 evaluation.

Offline GO sequences are guides, not evidence of an optimal controller. Every
source parent has a zero-edit lane (identical parents share that lane), and the
old successor retention remains an independent comparison lane.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping, Sequence

from .offline_route_d6_selection_v1 import build_two_wave_selection_contract_from_manifests_v1
from .offline_route_d7_campaign_authority_v1 import (
    D6_AUTHORITY_RELATIVE_PATH, _retention_manifest,
    validate_d6_compact_base_authority_v1,
)
from .offline_wave_feedback_fragment_library_v1 import (
    build_fury_source_fragment_library_v1, fragments_from_accepted_actions_v1,
)
from .offline_wave_feedback_fragments_v1 import (
    FragmentWaveProgramV1, build_feedback_fragment_variants_v1,
    build_fragment_neighborhood_v1,
)
from .sim_bridge import ActionRef


SCHEMA = "offline_route_d10_fragment_panel/v1"
SEARCHED_COUNT = 256


def build_fragment_panel_v1(
    confirmed_groups: Sequence[Mapping[str, Any]], *, target_index: int = 0,
    target_is_boss: bool = False, candidate_budget: int = SEARCHED_COUNT,
    route_owned_action_refs: Sequence[ActionRef] = (),
) -> dict[str, Any]:
    """Round-robin donors and edit families; never use only the first GUID.

    Before broader neighborhood variants, try each original library fragment
    in each donor's opening slot. This prevents the finite budget being spent
    on threshold variants of the first Cat branch while later donors/sources
    never enter a candidate. Whole-program behavior dedup removes redundant
    lanes without losing the source-parent-to-no-edit-candidate mapping.
    """
    if isinstance(candidate_budget, bool) or not isinstance(candidate_budget, int) or candidate_budget < 1:
        raise ValueError("candidate_budget must be a positive integer")
    groups = sorted(confirmed_groups, key=lambda group: group["player_guid"])
    if not groups or len({group["player_guid"] for group in groups}) != len(groups):
        raise ValueError("confirmed groups must contain distinct observed actors")
    for group in groups:
        if not group.get("source_ref") or any(
            row.get("accepted") is not True or row.get("phase") != "GO"
            or not row.get("source_ref") for row in group["actions"]
        ):
            raise ValueError("offline guides require confirmed GO actions with source refs")
    removed = []
    filtered_groups = []
    owned = frozenset(route_owned_action_refs)
    for group in groups:
        rows = []
        for row in group["actions"]:
            ref = row["action_ref"]
            action = ref if isinstance(ref, ActionRef) else ActionRef.from_wire(ref)
            if action in owned:
                removed.append({"player_guid": group["player_guid"],
                                "source_ref": row["source_ref"], "action_ref": action.to_wire()})
            else:
                rows.append(row)
        filtered_groups.append({**group, "actions": tuple(rows)})

    source = build_fury_source_fragment_library_v1(
        target_index=target_index, target_is_boss=target_is_boss,
    )
    normal, execute, contra = source[:3]
    tail = replace(
        normal, fragment_id="d10.source-composed-tail",
        gcd_rules=normal.gcd_rules + execute.gcd_rules,
        queue_rules=contra.queue_rules,
        source_refs=tuple(dict.fromkeys((*normal.source_refs, *execute.source_refs, *contra.source_refs))),
    )
    library = list(source)
    parents = []
    gcdless = []
    for group in filtered_groups:
        fragments = fragments_from_accepted_actions_v1(
            group["actions"], source_ref=group["source_ref"], max_gcd_actions=1,
            target_index=target_index,
        )
        library.extend(fragments)
        if not fragments:
            gcdless.append(group["player_guid"])
            continue
        parents.append(FragmentWaveProgramV1(
            program_id=f"d10-source-parent-{group['player_guid']}",
            fragments=fragments, tail=tail, source_refs=(group["source_ref"],),
        ))
    if not parents:
        raise ValueError("confirmed actors supply no GCD sequence parent")
    if candidate_budget < len(parents):
        raise ValueError("candidate budget cannot retain every source parent")

    programs: list[FragmentWaveProgramV1] = []
    by_behavior: dict[str, str] = {}
    aliases: dict[str, str] = {}
    families: Counter[str] = Counter()
    donors: Counter[str] = Counter()

    def add(program: FragmentWaveProgramV1, parent_id: str, family: str) -> str:
        key = program.behavior_key()
        if key in by_behavior:
            return by_behavior[key]
        candidate_id = f"d10-fragment-candidate-{len(programs):04d}"
        programs.append(replace(program, program_id=candidate_id,
                                parent_program_id=parent_id))
        by_behavior[key] = candidate_id
        families[family] += 1
        donors[parent_id] += 1
        return candidate_id

    for parent in parents:
        aliases[parent.program_id] = add(parent, parent.program_id, "zero_edit")
    for fragment in library:
        for parent in parents:
            if len(programs) == candidate_budget:
                break
            proposal = replace(
                parent, fragments=(fragment, *parent.fragments[1:]),
                source_refs=tuple(dict.fromkeys((
                    *parent.source_refs, "fragment-neighborhood:replace-0-1",
                    *fragment.source_refs,
                ))),
            )
            add(proposal, parent.program_id, "source_replace")
        if len(programs) == candidate_budget:
            break

    variants = [build_feedback_fragment_variants_v1(fragment) for fragment in library]
    # Interleave original sources, then first variants of all sources, etc.
    pool = tuple(variant[index] for index in range(max(map(len, variants)))
                 for variant in variants if index < len(variant))
    neighborhoods = [iter(build_fragment_neighborhood_v1(
        parent, pool, max_candidates=candidate_budget + 1,
    )[1:]) for parent in parents]
    while neighborhoods and len(programs) < candidate_budget:
        pending = []
        for parent, neighborhood in zip(parents, neighborhoods):
            try:
                proposal = next(neighborhood)
            except StopIteration:
                continue
            pending.append((parent, neighborhood))
            operation = next(ref.split(":", 1)[1] for ref in proposal.source_refs
                             if ref.startswith("fragment-neighborhood:"))
            family = "replace_tail" if operation == "replace-tail" else operation.split("-")[0]
            add(proposal, parent.program_id, family)
            if len(programs) == candidate_budget:
                break
        parents = [pair[0] for pair in pending]
        neighborhoods = [pair[1] for pair in pending]
    if len(programs) != candidate_budget:
        raise ValueError("source neighborhoods do not supply the requested distinct candidate budget")
    return {
        "schema": SCHEMA,
        "candidate_count": len(programs),
        "manifests": [{"candidate_id": program.program_id, "role": "SEARCHED",
                       "behavior_key": program.behavior_key(), "program": program.to_dict()}
                      for program in programs],
        "coverage": {
            "confirmed_offline_actor_count": len(groups),
            "confirmed_offline_go_action_count": sum(len(group["actions"]) for group in groups),
            "route_owned_source_go_actions_removed": removed,
            "gcdless_actor_guids": gcdless,
            "source_parent_ids": list(aliases),
            "source_parent_no_edit_candidate_ids": aliases,
            "source_parent_candidate_counts": dict(sorted(donors.items())),
            "source_branch_fragment_count": len(source),
            "offline_single_gcd_fragment_count": len(library) - len(source),
            "library_fragment_count": len(library),
            "derived_fragment_variant_count": len(pool),
            "operation_family_candidate_counts": dict(sorted(families.items())),
            "distinct_behavior_count": len(by_behavior),
            "tail_is_partial_source_composition_not_full_cat_or_contra": True,
            "offline_go_is_guide_not_counterfactual_success": True,
        },
    }


def derive_d10_campaign_authority_v1(
    d6_base_authority: Mapping[str, Any],
    confirmed_groups: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Rebuild successor programs/cohorts; retain native route and CD owners."""
    from .offline_route_campaign_profile_v1 import D10_PROFILE
    from scripts import development_offline_route_d6_remote_v1 as remote

    base = validate_d6_compact_base_authority_v1(d6_base_authority)
    original = base["selection_contract"]
    route = original["route"]
    retention = _retention_manifest(base)
    panel = build_fragment_panel_v1(
        confirmed_groups, route_owned_action_refs=tuple(
            ActionRef.from_wire(row) for row in base["native_route_case"]["route_template"].get(
                "route_owned_action_refs", (),
            )
        ),
    )
    contract = build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=D10_PROFILE.campaign_id,
        predecessor_wave_id=route["predecessor_wave_id"],
        successor_wave_id=route["successor_wave_id"],
        route_cooldown_schedule_id=original["route_cooldown_schedule_id"],
        retention_candidate=retention, searched_candidate_manifests=panel["manifests"],
        selection_seed_pairs=D10_PROFILE.selection.seed_pairs(D10_PROFILE.partner_seed_offset),
        heldout_seed_pairs=D10_PROFILE.heldout.seed_pairs(D10_PROFILE.partner_seed_offset),
        gate_gap_ms=route["gate_gap_ms"], successor_horizon_ms=route["successor_horizon_ms"],
    )
    authority = remote.build_campaign_authority_v1(
        selection_contract=contract, native_route_case=deepcopy(base["native_route_case"]),
        profile=D10_PROFILE,
    )
    authority["derivation_receipt"] = {
        "schema": "offline_route_d10_campaign_authority/v1/derivation_receipt",
        "base_d6_authority": D6_AUTHORITY_RELATIVE_PATH,
        "panel_coverage": panel["coverage"],
        "same_native_route_and_cooldown_owner_as_d6": True,
        "same_focal_build_for_all_lanes": True,
        "source_offline_go_not_start": True,
        "accepted_gcd_feedback_not_absolute_source_timing": True,
        "all_source_parents_preserved_as_zero_edit_candidates": True,
        "retention_manifest_preserved": True,
    }
    return remote.validate_campaign_authority_v1(authority, profile=D10_PROFILE)
