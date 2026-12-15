"""Full source incumbents plus short accepted-action replacement neighborhoods."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping, Sequence

from .offline_route_baseline_program_v1 import CAT, imported_baseline_wave_program_from_dict_v1
from .offline_route_d12_search_v1 import _family_proposals
from .offline_route_d6_selection_v1 import build_two_wave_selection_contract_from_manifests_v1
from .offline_route_program_v1 import route_wave_program_from_dict_v1
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, fragment_wave_program_from_dict_v1,
    feedback_fragment_from_dict_v1,
)
from .offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1

SCHEMA = "offline_route_d13_full_source_search/v1"
FULL_SOURCE_IDS = tuple(f"d12-native-inventory-full-source::{name}"
                        for name in ("CAT", "CONTRA_NEW", "CONTRA_DEPLOYED"))


def _manifest(program: Any, role: str = "SEARCHED") -> dict[str, Any]:
    return {"candidate_id": program.program_id, "role": role,
            "behavior_key": program.behavior_key(), "program": program.to_dict()}


def baseline_manifests_v1(panel: Mapping[str, Any]) -> list[dict[str, Any]]:
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    result = []
    for candidate_id in FULL_SOURCE_IDS:
        row = deepcopy(by_id[candidate_id])
        program = imported_baseline_wave_program_from_dict_v1(row["program"])
        if program.program_id != candidate_id or program.behavior_key() != row["behavior_key"]:
            raise ValueError("D13 source descriptor differs from the corrected frozen baseline")
        row["role"] = "RETENTION" if program.baseline_id == CAT else "SEARCHED"
        result.append(row)
    return result


def _skill_fragment(fragment: FeedbackFragmentV1) -> FeedbackFragmentV1 | None:
    # Source controllers own all bursts/items in this experiment. Donor items
    # are not converted into additional automatic uses or resource owners.
    if not fragment.gcd_rules and not fragment.queue_rules:
        return None
    return replace(fragment, off_gcd_once=())


def build_d13_source_block_panel_v1(baseline_panel: Mapping[str, Any],
        source_pool: Mapping[str, Any], frozen_d12_nominee: Mapping[str, Any],
        old_retention: Mapping[str, Any], *, block_budget: int = 128) -> dict[str, Any]:
    baselines = baseline_manifests_v1(baseline_panel)
    sources = [imported_baseline_wave_program_from_dict_v1(row["program"]) for row in baselines]
    library = tuple(item for row in source_pool["fragments"]
                    if (item := _skill_fragment(feedback_fragment_from_dict_v1(row))) is not None)
    if not library:
        raise ValueError("D13 needs confirmed/source skill fragments")
    old_program = fragment_wave_program_from_dict_v1(frozen_d12_nominee["program"])
    parents = [old_program, *(fragment_wave_program_from_dict_v1(row["program"])
                             for row in source_pool["parent_manifests"])]
    parents = [replace(parent, fragments=tuple(item for row in parent.fragments
                     if (item := _skill_fragment(row)) is not None), tail=library[0])
               for parent in parents]
    programs, seen, families, origins = [], set(), Counter(), {}

    def add(source: Any, fragments: Sequence[FeedbackFragmentV1], parent_id: str,
            family: str) -> None:
        if len(programs) >= block_budget or not fragments:
            return
        program = SourceFragmentWaveProgramV1(
            program_id=f"d13-source-block-candidate-{len(programs):04d}",
            source_program=source, fragments=tuple(fragments), parent_program_id=parent_id,
            source_refs=(SCHEMA, source.program_id, parent_id))
        key = program.behavior_key()
        if key in seen:
            return
        seen.add(key)
        programs.append(program)
        families[family] += 1
        origins[program.program_id] = {"full_source": source.baseline_id,
            "guide_parent": parent_id, "operation_family": family}

    # A direct confirmed-Slam block is also the first nonempty native probe;
    # its presence is independent of any diagnostic or evaluation outcome.
    slam = next((row for row in library if any(rule.action_ref.spell_id == 45961
                                             for rule in row.gcd_rules)), library[0])
    add(sources[0], (slam,), slam.fragment_id, "confirmed_single_block")
    for parent in parents:
        for source in sources:
            add(source, parent.fragments, parent.program_id, "exact_guide_blocks")
    for fragment in library:
        for source in sources:
            add(source, (fragment,), fragment.fragment_id, "confirmed_single_block")
        if len(programs) >= block_budget // 2:
            break

    # Block edits are round-robin across sources, guide parents and positions;
    # no single parent's pool head can consume the whole bounded neighborhood.
    generators = []
    for index, parent in enumerate(parents):
        for source in sources:
            for family, iterator in _family_proposals(parent, library,
                    donor_offset=(index * 5) % len(library)).items():
                if family != "replace_tail":
                    generators.append((source, parent, family, iterator))
    while generators and len(programs) < block_budget:
        pending = []
        for source, parent, family, iterator in generators:
            before = len(programs)
            for proposal, _label, _positions in iterator:
                add(source, proposal.fragments, parent.program_id, family)
                if len(programs) > before:
                    pending.append((source, parent, family, iterator))
                    break
            if len(programs) >= block_budget:
                break
        generators = pending
    if len(programs) != block_budget:
        raise ValueError("D13 neighborhood cannot supply its frozen block budget")
    references = [deepcopy(frozen_d12_nominee), deepcopy(old_retention)]
    for row in references:
        row["role"] = "SEARCHED"
        row["behavior_key"] = route_wave_program_from_dict_v1(row["program"]).behavior_key()
    manifests = [*baselines, *references, *(_manifest(program) for program in programs)]
    if len({row["behavior_key"] for row in manifests}) != len(manifests):
        raise ValueError("D13 panel repeats an exact behavior")
    return {"schema": f"{SCHEMA}/panel", "manifests": manifests,
        "coverage": {"complete_source_candidate_ids": list(FULL_SOURCE_IDS),
            "primary_floor": baselines[0]["candidate_id"],
            "zero_edit_complete_sources_always_retained": True,
            "source_burst_configuration_unchanged": True, "block_off_gcd_actions_removed": True,
            "block_candidate_count": len(programs), "library_skill_fragment_count": len(library),
            "source_pool_coverage": deepcopy(source_pool["coverage"]),
            "operation_family_candidate_counts": dict(families), "candidate_origins": origins,
            "old_d12_nominee_and_offline_retention_are_reference_lanes": True}}


def diverse_finalists_v1(summary: Mapping[str, Any], panel: Mapping[str, Any],
                         *, count: int = 8) -> dict[str, Any]:
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    group_by_id = {candidate_id: group["group_id"]
        for group in summary["runtime_equivalence_groups"]["groups"]
        for candidate_id in group["member_candidate_ids"]}
    used = {group_by_id[row] for row in FULL_SOURCE_IDS}
    ranked = sorted((row for row in summary["selection_receipt"]["candidate_summaries"]
        if row["candidate_id"] not in FULL_SOURCE_IDS
        and row["all_seed_endpoints_technically_valid"]),
        key=lambda row: (-row["mean_successor_focal_effective_damage"], row["candidate_id"]))
    selected = []
    for score in ranked:
        candidate_id = score["candidate_id"]
        group = group_by_id[candidate_id]
        if group not in used:
            used.add(group)
            selected.append(deepcopy(by_id[candidate_id]))
        if len(selected) == count:
            break
    if len(selected) != count:
        raise ValueError("D13 training supplies fewer than eight new native execution groups")
    fixed = [deepcopy(by_id[row]) for row in FULL_SOURCE_IDS]
    return {"manifests": [*fixed, *selected], "coverage": {
        "complete_source_candidate_ids": list(FULL_SOURCE_IDS),
        "finalist_ids": [row["candidate_id"] for row in selected],
        "finalists_are_distinct_from_each_other_and_complete_sources_on_training_seeds": True,
        "heldout_rows_consumed": 0, "training_equivalence_not_future_equivalence": True}}


def derive_d13_campaign_authority_v1(base: Mapping[str, Any], panel: Mapping[str, Any],
                                    *, profile: Any) -> dict[str, Any]:
    from scripts import development_offline_route_d6_remote_v1 as remote
    old = base["selection_contract"]
    route = old["route"]
    manifests = panel["manifests"]
    if len(manifests) != profile.selection.lane_count:
        raise ValueError("D13 panel differs from its frozen lane count")
    retention = next(row for row in manifests if row["role"] == "RETENTION")
    if retention["candidate_id"] != FULL_SOURCE_IDS[0]:
        raise ValueError("D13 primary reference must be the complete corrected Cat")
    contract = build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=profile.campaign_id, predecessor_wave_id=route["predecessor_wave_id"],
        successor_wave_id=route["successor_wave_id"],
        route_cooldown_schedule_id=old["route_cooldown_schedule_id"],
        retention_candidate=retention,
        searched_candidate_manifests=[row for row in manifests if row["role"] == "SEARCHED"],
        selection_seed_pairs=profile.selection.seed_pairs(profile.partner_seed_offset),
        heldout_seed_pairs=profile.heldout.seed_pairs(profile.partner_seed_offset),
        gate_gap_ms=route["gate_gap_ms"], successor_horizon_ms=route["successor_horizon_ms"])
    authority = remote.build_campaign_authority_v1(selection_contract=contract,
        native_route_case=deepcopy(base["native_route_case"]), profile=profile)
    authority["derivation_receipt"] = {"schema": f"{SCHEMA}/authority_derivation",
        "same_native_route_build_and_cooldown_owner_as_d12": True,
        "complete_source_floor": retention["candidate_id"],
        "panel_coverage": deepcopy(panel["coverage"]), "earlier_512_pairs_used_for_tuning": False}
    return remote.validate_campaign_authority_v1(authority, profile=profile)
