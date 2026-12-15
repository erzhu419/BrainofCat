"""Small, whole-wave successor programs guided by same-wave Fury STARTs.

The Chronicle rows are demonstrations, not counterfactual outcomes under the
focal build.  Every resulting program is frozen before simulator seeds run;
the simulator's exact action surface decides whether a donor action is legal.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from .offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from .sim_bridge import ActionRef


SCHEMA = "offline_route_d8_donor_panel/v1"
SOURCE_SCHEMA = "offline_route_d8_fury_start_donors/v1"
FOCAL_GUID = "0x0000000000576754"
DONOR_COUNT = 5
SEARCHED_COUNT = 16
ANCHOR_MS = 500


class OfflineRouteD8DonorPanelV1Error(ValueError):
    pass


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteD8DonorPanelV1Error(f"{label} must be an object")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise OfflineRouteD8DonorPanelV1Error(f"{label} must be nonempty text")
    return value


def _priority(
    steps: tuple[SearchedWaveStepV1, ...],
    lane: str,
    fallback: tuple[str, ...],
) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            [step.action_key for step in steps if step.lane == lane] + list(fallback)
        )
    )


def _donor_actions(
    player: Mapping[str, Any], *, target_guid: str, horizon_ms: int
) -> tuple[tuple[int, str, ActionRef, str], ...]:
    raw_starts = player.get("starts")
    if not isinstance(raw_starts, list):
        raise OfflineRouteD8DonorPanelV1Error("donor starts must be an array")
    actions: list[tuple[int, str, ActionRef, str]] = []
    for row in raw_starts:
        start = _mapping(row, "donor START")
        at_ms = start.get("wave_elapsed_ms")
        if isinstance(at_ms, bool) or not isinstance(at_ms, int) or not 0 <= at_ms <= horizon_ms:
            raise OfflineRouteD8DonorPanelV1Error("donor START lies outside the wave")
        observed = _mapping(start.get("observed_action"), "observed action")
        exact_target = observed.get("target_guid")
        if exact_target is not None and exact_target.casefold() != target_guid.casefold():
            raise OfflineRouteD8DonorPanelV1Error("donor targets another creature")
        mapped = _mapping(start.get("derived_action_mapping"), "action mapping")
        if mapped.get("status") != "MAPPED":
            continue
        key = _text(mapped.get("action_key"), "mapped action_key")
        if not key.startswith("warrior."):
            # Other players' equipment, racials, and consumable permissions are
            # not evidence that the focal character owns those actuators.
            continue
        ref = ActionRef.from_wire(_mapping(mapped.get("action_ref"), "action_ref"))
        lane = _text(mapped.get("lane"), "action lane")
        actions.append((at_ms, key, ref, lane))
    if not actions or not any(lane == "gcd" for _, _, _, lane in actions):
        raise OfflineRouteD8DonorPanelV1Error("donor has no mapped GCD action")
    if [row[0] for row in actions] != sorted(row[0] for row in actions):
        raise OfflineRouteD8DonorPanelV1Error("donor START order is not chronological")
    return tuple(actions)


def _donor_program(
    retention: SearchedWaveProgramV1,
    *,
    candidate_id: str,
    donor_guid: str,
    actions: tuple[tuple[int, str, ActionRef, str], ...],
    timing: str,
    gap: SearchedWaveGapBehaviorV1,
    horizon_ms: int,
    wave_id: str,
) -> SearchedWaveProgramV1:
    offset = ANCHOR_MS - actions[0][0] if timing == "FIRST_ACTION_AT_500_MS" else 0
    steps = tuple(
        SearchedWaveStepV1(
            step_id=f"d8-donor-step-{index:03d}",
            kind=SearchedWaveStepKindV1.ACTION,
            at_or_after_ms=min(horizon_ms, max(0, at_ms + offset)),
            max_lateness_ms=500,
            proposal_source="CHRONICLE_OTHER_FURY_START_GUIDE",
            action_key=key,
            action_ref=ref,
            lane=lane,
            target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.CURRENT),
        )
        for index, (at_ms, key, ref, lane) in enumerate(actions)
    )
    return SearchedWaveProgramV1(
        program_id=candidate_id,
        parent_program_id=retention.program_id,
        source_refs=tuple(
            dict.fromkeys(
                (*retention.source_refs, f"chronicle:{wave_id}:{donor_guid}")
            )
        ),
        applied_edit_ids=(f"d8-donor-{timing.lower()}-{gap.value.lower()}",),
        gap_behavior=gap,
        steps=steps,
        tail_gcd_priority=_priority(steps, "gcd", retention.tail_gcd_priority),
        tail_queue_priority=_priority(steps, "queue", retention.tail_queue_priority),
        tail_off_gcd_once=_priority(
            steps, "off_gcd", retention.tail_off_gcd_once
        ),
    )


def build_d8_donor_panel_v1(
    retention: SearchedWaveProgramV1,
    d7_fast_program: SearchedWaveProgramV1,
    donor_source: Mapping[str, Any],
    *,
    target_guid: str,
    horizon_ms: int,
) -> dict[str, Any]:
    """Build 15 donor full sequences plus the D7 fast-sequence diagnostic."""

    if not isinstance(retention, SearchedWaveProgramV1) or not isinstance(
        d7_fast_program, SearchedWaveProgramV1
    ):
        raise TypeError("retention and D7 fast program must be searched programs")
    if donor_source.get("schema") != SOURCE_SCHEMA:
        raise OfflineRouteD8DonorPanelV1Error("donor source schema differs")
    source = _mapping(donor_source.get("source"), "donor source")
    wave_id = _text(source.get("wave_id"), "donor source wave_id")
    _text(target_guid, "target_guid")
    if isinstance(horizon_ms, bool) or not isinstance(horizon_ms, int) or horizon_ms <= 0:
        raise OfflineRouteD8DonorPanelV1Error("horizon_ms must be positive")
    players = donor_source.get("players")
    if not isinstance(players, list):
        raise OfflineRouteD8DonorPanelV1Error("donor players must be an array")
    donors = sorted(
        (
            _mapping(player, "donor player")
            for player in players
            if _mapping(player, "donor player").get("player_guid") != FOCAL_GUID
        ),
        key=lambda player: str(player["player_guid"]),
    )
    if len(donors) != DONOR_COUNT or any(
        player.get("observed_spec") != "Fury" for player in donors
    ):
        raise OfflineRouteD8DonorPanelV1Error("expected five exact Fury donors")
    programs: list[SearchedWaveProgramV1] = []
    fast_id = f"{retention.program_id}::d8-candidate-0000"
    programs.append(
        replace(
            d7_fast_program,
            program_id=fast_id,
            parent_program_id=retention.program_id,
            source_refs=tuple(
                dict.fromkeys((*d7_fast_program.source_refs, "D7_FAST_DIAGNOSTIC"))
            ),
        )
    )
    for donor in donors:
        guid = _text(donor.get("player_guid"), "donor player_guid")
        actions = _donor_actions(donor, target_guid=target_guid, horizon_ms=horizon_ms)
        for timing, gap in (
            ("SOURCE_TIME", SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP),
            ("SOURCE_TIME", SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP),
            ("FIRST_ACTION_AT_500_MS", SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP),
        ):
            candidate_id = f"{retention.program_id}::d8-candidate-{len(programs):04d}"
            programs.append(
                _donor_program(
                    retention,
                    candidate_id=candidate_id,
                    donor_guid=guid,
                    actions=actions,
                    timing=timing,
                    gap=gap,
                    horizon_ms=horizon_ms,
                    wave_id=wave_id,
                )
            )
    if len(programs) != SEARCHED_COUNT:
        raise AssertionError("D8 donor panel has the wrong searched count")
    behaviors = [program.behavior_key() for program in (retention, *programs)]
    if len(behaviors) != len(set(behaviors)):
        raise OfflineRouteD8DonorPanelV1Error("D8 includes a duplicate behavior")
    manifests = [
        {
            "candidate_id": program.program_id,
            "behavior_key": program.behavior_key(),
            "role": "SEARCHED",
            "program": program.to_dict(),
        }
        for program in programs
    ]
    return {
        "schema": SCHEMA,
        "source_wave_id": wave_id,
        "focal_player_guid": FOCAL_GUID,
        "donor_player_guids": [player["player_guid"] for player in donors],
        "candidate_count": SEARCHED_COUNT,
        "manifests": manifests,
        "coverage": {
            "distinct_behavior_count_including_retention": len(behaviors),
            "whole_wave_donor_program_count": 15,
            "d7_fast_diagnostic_program_count": 1,
            "other_fury_start_action_vocabulary_used": sorted(
                {
                    step.action_key
                    for program in programs[1:]
                    for step in program.steps
                }
            ),
            "historical_strict_prefix_used_as_runtime_state": False,
            "source_future_events_visible_to_runtime": False,
        },
    }
