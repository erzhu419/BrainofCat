"""Bounded confirmed-GO guides from waves with observed matching load/duration.

This pool proposes action fragments, not NPC mechanics or an equipment model.
Enemy counts and retrospective durations select demonstrations only; neither
recorded timestamps nor outcomes enter the policy observation at execution.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
import gzip
import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .offline_route_wave_inventory_v1 import (
    _source_observed_window, _voting_enemy_target_guids,
)
from .offline_wave_feedback_fragment_library_v1 import (
    build_fury_source_fragment_library_v1, confirmed_actions_from_stage5_wave_v1,
    fragments_from_accepted_actions_v1,
)
from .offline_wave_feedback_fragments_v1 import FeedbackFragmentV1, FragmentWaveProgramV1
from .sim_bridge import ActionRef


SCHEMA = "offline_route_d12_source_pool/v1"


def _descriptor(record: Mapping[str, Any]) -> dict[str, Any]:
    if record.get("schema") != "chronicle_external_team_wave_model_wave/v2":
        raise ValueError("source pool requires Stage5 v2 records")
    wave = record["wave"]
    contamination = record.get("raid_provenance", {}).get("contamination", {})
    return {
        "instance_id": wave["instance_id"], "wave_id": wave["wave_id"],
        "voting_enemy_count": len(_voting_enemy_target_guids(record)),
        "boundary_duration_ms": _source_observed_window(record)["boundary_duration_ms"],
        "candidate_filter_passed": contamination.get("candidate_filter_passed") is True,
    }


def _compact(record: Mapping[str, Any], owned: frozenset[ActionRef],
             max_parent_gcd_actions: int) -> dict[str, Any]:
    descriptor = _descriptor(record)
    groups = []
    removed = 0
    for group in sorted(confirmed_actions_from_stage5_wave_v1(record),
                        key=lambda value: value["player_guid"]):
        chronological = sorted(enumerate(group["actions"]),
                               key=lambda pair: (pair[1]["elapsed_ms"], pair[0]))
        actions = []
        for _, row in chronological:
            ref = ActionRef.from_wire(row["action_ref"])
            if ref in owned:
                removed += 1
            else:
                actions.append(row)
        gcd_positions = [i for i, row in enumerate(actions) if row["lane"] == "gcd"]
        total_gcd = len(gcd_positions)
        if total_gcd > max_parent_gcd_actions:
            actions = actions[:gcd_positions[max_parent_gcd_actions]]
        if total_gcd:
            groups.append({**group, "actions": tuple(actions),
                           "source_gcd_count": total_gcd,
                           "source_prefix_truncated": total_gcd > max_parent_gcd_actions})
    return {"descriptor": descriptor, "groups": groups, "route_owned_removed_count": removed}


def _matches(descriptor: Mapping[str, Any], anchor: Mapping[str, Any]) -> bool:
    duration = descriptor["boundary_duration_ms"]
    return (descriptor["candidate_filter_passed"] is True
            and descriptor["voting_enemy_count"] == anchor["voting_enemy_count"]
            and anchor["boundary_duration_ms"] / 2 <= duration <= anchor["boundary_duration_ms"] * 2)


def build_d12_source_pool_v1(
    records: Iterable[Mapping[str, Any]], *, anchor_wave_id: str,
    route_owned_action_refs: Sequence[ActionRef | Mapping[str, Any]] = (),
    max_waves: int = 32, max_fragments: int = 128, max_parents: int = 8,
    target_index: int = 0, max_parent_gcd_actions: int = 12,
    anchor_record: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return small wire fragments and source parents, never source records.

    Parents preferentially cover additional waves, one actor per wave before
    additional actors. Anchor-wave experts remain in the fragment pool. The
    node-side gzip collector supplies anchor_record and streams candidates;
    direct iterable callers may locate the anchor from compact action groups.
    """
    for name, value in (("max_waves", max_waves), ("max_fragments", max_fragments),
                        ("max_parents", max_parents), ("max_parent_gcd_actions", max_parent_gcd_actions)):
        if type(value) is not int or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    owned = frozenset(ref if isinstance(ref, ActionRef) else ActionRef.from_wire(ref)
                      for ref in route_owned_action_refs)
    scanned = 0
    rejected: Counter[str] = Counter()
    if anchor_record is None:
        compact = [_compact(record, owned, max_parent_gcd_actions) for record in records]
        scanned = len(compact)
        anchor = next((row for row in compact if row["descriptor"]["wave_id"] == anchor_wave_id), None)
        if anchor is None:
            raise ValueError("anchor wave is absent from the Stage5 records")
        candidates = iter(compact)
    else:
        anchor = _compact(anchor_record, owned, max_parent_gcd_actions)
        candidates = (_compact(record, owned, max_parent_gcd_actions) for record in records)
    descriptor = anchor["descriptor"]
    if descriptor["wave_id"] != anchor_wave_id or not descriptor["candidate_filter_passed"]:
        raise ValueError("anchor must be the exact clean candidate-filtered wave")
    if descriptor["voting_enemy_count"] < 1 or descriptor["boundary_duration_ms"] <= 0:
        raise ValueError("anchor needs observed enemies and a positive combat boundary duration")
    selected = [anchor]
    seen = {(descriptor["instance_id"], anchor_wave_id)}
    if max_waves == 1:
        candidates = iter(())
    for compact in candidates:
        if anchor_record is not None:
            scanned += 1
        candidate = compact["descriptor"]
        identity = (candidate["instance_id"], candidate["wave_id"])
        if identity in seen:
            continue
        if not _matches(candidate, descriptor):
            rejected["NOT_CLEAN_OR_ENEMY_COUNT_DURATION_MISMATCH"] += 1
            continue
        if not compact["groups"]:
            rejected["NO_CONFIRMED_FURY_GCD_SEQUENCE"] += 1
            continue
        seen.add(identity)
        selected.append(compact)
        if len(selected) == max_waves:
            break

    source = build_fury_source_fragment_library_v1(target_index=target_index)
    normal, execute, contra = source[:3]
    tail = replace(normal, fragment_id="d12.source-composed-tail",
        gcd_rules=normal.gcd_rules + execute.gcd_rules, queue_rules=contra.queue_rules,
        source_refs=tuple(dict.fromkeys((*normal.source_refs, *execute.source_refs, *contra.source_refs))))
    group_fragments = []
    for wave in selected:
        for group in wave["groups"]:
            fragments = fragments_from_accepted_actions_v1(group["actions"],
                source_ref=group["source_ref"], max_gcd_actions=1, target_index=target_index)
            group_fragments.append((wave["descriptor"], group, fragments))

    library: list[FeedbackFragmentV1] = []
    by_behavior: dict[str, int] = {}
    # Every actor's first fragment participates before its second fragment.
    for position in range(max((len(row[2]) for row in group_fragments), default=0)):
        for _, _, fragments in group_fragments:
            if position >= len(fragments):
                continue
            fragment = fragments[position]
            key = json.dumps(fragment.behavior_dict(), sort_keys=True, separators=(",", ":"))
            index = by_behavior.get(key)
            if index is not None:
                prior = library[index]
                library[index] = replace(prior, source_refs=tuple(dict.fromkeys(
                    (*prior.source_refs, *fragment.source_refs))))
            elif len(library) < max_fragments:
                by_behavior[key] = len(library)
                library.append(fragment)

    # Prefer cross-wave guides. Round-robin actors across waves prevents the
    # first raid wave's whole roster exhausting the source-parent budget.
    parent_groups = [wave["groups"] for wave in (*selected[1:], selected[0])]
    fragments_by_source = {group["source_ref"]: fragments for _, group, fragments in group_fragments}
    parent_manifests = []
    parent_keys = set()
    for position in range(max(map(len, parent_groups), default=0)):
        for groups in parent_groups:
            if position >= len(groups):
                continue
            group = groups[position]
            program = FragmentWaveProgramV1(
                program_id=f"d12-offline-source::{group['source_ref']}",
                fragments=fragments_by_source[group["source_ref"]], tail=tail,
                source_refs=(group["source_ref"],))
            key = program.behavior_key()
            if key in parent_keys:
                continue
            parent_keys.add(key)
            parent_manifests.append({"candidate_id": program.program_id, "role": "SEARCHED",
                "behavior_key": key, "program": program.to_dict()})
            if len(parent_manifests) == max_parents:
                break
        if len(parent_manifests) == max_parents:
            break
    if not library or not parent_manifests:
        raise ValueError("matched offline waves supply no confirmed Fury GCD fragments")
    return {
        "schema": SCHEMA, "fragments": [fragment.to_dict() for fragment in library],
        "parent_manifests": parent_manifests,
        "coverage": {
            "anchor_wave": descriptor, "scanned_wave_count": scanned,
            "similarity_rule": "SAME_OBSERVED_VOTING_ENEMY_COUNT_AND_0.5_TO_2X_BOUNDARY_DURATION",
            "npc_identity_hp_armor_equivalence_inferred": False,
            "matched_waves": [wave["descriptor"] for wave in selected],
            "matched_wave_count": len(selected), "additional_matched_wave_count": len(selected) - 1,
            "wave_cap_reached": len(selected) == max_waves,
            "rejected_wave_counts": dict(rejected),
            "confirmed_fury_sequence_count": len(group_fragments),
            "confirmed_go_action_count": sum(len(group["actions"]) for _, group, _ in group_fragments),
            "route_owned_go_actions_removed_count": sum(wave["route_owned_removed_count"] for wave in selected),
            "source_prefix_truncated_count": sum(group["source_prefix_truncated"] for _, group, _ in group_fragments),
            "library_fragment_count": len(library), "source_parent_count": len(parent_manifests),
            "target_selection_not_transferred": True,
            "same_current_evaluation_build_required": True,
            "tail_is_partial_source_composition_not_full_cat_or_contra": True,
        },
    }


def collect_d12_source_pool_gzip_v1(stage5_path: str | Path, *, anchor_wave_id: str,
                                  **kwargs: Any) -> dict[str, Any]:
    """Two streaming node-side passes; return only the bounded source pool."""
    anchor = None
    with gzip.open(stage5_path, "rt", encoding="utf-8") as stream:
        for line in stream:
            if anchor_wave_id in line:
                candidate = json.loads(line)
                if candidate["wave"]["wave_id"] == anchor_wave_id:
                    anchor = candidate
                    break
    if anchor is None:
        raise ValueError("anchor wave is absent from the Stage5 partition")
    with gzip.open(stage5_path, "rt", encoding="utf-8") as stream:
        return build_d12_source_pool_v1((json.loads(line) for line in stream),
            anchor_wave_id=anchor_wave_id, anchor_record=anchor, **kwargs)
