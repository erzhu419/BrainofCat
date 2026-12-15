from __future__ import annotations

from copy import deepcopy
import gzip
import json
from pathlib import Path

import pytest

from o2o_dps.offline_route_wave_inventory_v1 import (
    FOCAL_ACTIONS_OBSERVED,
    FOCAL_MISSING,
    FOCAL_NO_ACTIONS,
    OfflineRouteWaveInventoryV1Error,
    build_route_wave_inventory_v1,
    summarize_route_wave_record_v1,
)


FOCAL = "Player-1-0000ABCDEF01"
OTHER = "Player-1-0000ABCDEF02"


def _transition(
    *,
    order: int,
    elapsed_ms: int,
    event_type: str,
    spell_id: int,
    spell_name: str,
    target_guid: str = "Creature-0-1-target-a",
    voting: bool = True,
    item_id: int | None = None,
    direct: bool = True,
) -> dict[str, object]:
    return {
        "trace_index": order,
        "order_key": [0, 0, elapsed_ms, order, 0],
        "state_before": {"wave_elapsed_ms": elapsed_ms},
        "current_event_label": {
            "event_type": event_type,
            "spell": {"id": spell_id, "name": spell_name},
            "target": {
                "guid": target_guid,
                "lane": "HOSTILE_CREATURE",
                "voting_enemy_target": voting,
            },
            "source_lane": "FRIENDLY_PLAYER" if direct else "FRIENDLY_OBJECT",
            "attribution_kind": (
                "DIRECT_FRIENDLY_PLAYER" if direct else "OFFICIAL_OWNER"
            ),
            "action": {"phase": event_type, "item_id": item_id},
        },
        "feature_cutoff_is_strict_prefix": True,
        "current_event_present_in_state_before": False,
        "future_outcomes_in_state_before": False,
    }


def _player(
    guid: str, transitions: list[dict[str, object]]
) -> dict[str, object]:
    return {
        "player": {
            "guid": guid,
            "name": "Focal" if guid == FOCAL else "Other",
            "class": "WARRIOR",
            "race": "Orc",
        },
        "warrior_spec_lane": {
            "partition_key": "WARRIOR_FURY",
            "observed_spec": "Fury",
            "evidence_status": "EXACT_GUID_OBSERVED",
        },
        "prefix_transitions": transitions,
    }


def _trace_target(index: int, guid: str, *, voting: bool = True) -> dict[str, object]:
    return {
        "trace_index": index,
        "event": {
            "target": {
                "guid": guid,
                "lane": "HOSTILE_CREATURE",
                "voting_enemy_target": voting,
            }
        },
    }


def _record(
    *,
    encounter_ordinal: int,
    wave_ordinal: int,
    players: list[dict[str, object]],
    exact_trace: list[dict[str, object]] | None = None,
    instance_id: str = "instance-a",
) -> dict[str, object]:
    start_offset = encounter_ordinal * 100_000 + wave_ordinal * 10_000
    start_timestamp = 1_800_000_000_000 + start_offset
    return {
        "schema": "chronicle_external_team_wave_model_wave/v2",
        "wave": {
            "instance_id": instance_id,
            "encounter_id": f"encounter-{encounter_ordinal}",
            "encounter_ordinal": encounter_ordinal,
            "wave_id": f"wave-{encounter_ordinal}-{wave_ordinal}",
            "wave_ordinal": wave_ordinal,
        },
        "players": players,
        "unattributed_episode": {"prefix_transitions": []},
        "exact_trace": exact_trace or [],
        "descriptive_outcome": {
            "reconstruction_binding": {
                "window": {
                    "start_offset_ms": start_offset,
                    "last_hostile_creature_boundary_offset_ms": start_offset + 900,
                    "last_observed_context_offset_ms": start_offset + 1_000,
                    "boundary_duration_ms": 900,
                    "context_duration_ms": 1_000,
                    "first_anchor": {"timestamp_ms": start_timestamp},
                    "last_boundary_anchor": {
                        "timestamp_ms": start_timestamp + 900
                    },
                    "last_context_anchor": {
                        "timestamp_ms": start_timestamp + 1_000
                    },
                }
            }
        },
    }


def _write_gzip(path: Path, rows: list[dict[str, object]]) -> None:
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def test_inventory_sorts_waves_and_keeps_only_direct_controllable_starts(
    tmp_path: Path,
) -> None:
    observed = _record(
        encounter_ordinal=1,
        wave_ordinal=1,
        players=[
            _player(
                FOCAL,
                [
                    _transition(
                        order=1,
                        elapsed_ms=100,
                        event_type="START",
                        spell_id=23894,
                        spell_name="Bloodthirst",
                    ),
                    _transition(
                        order=2,
                        elapsed_ms=200,
                        event_type="GO",
                        spell_id=12721,
                        spell_name="Deep Wounds",
                    ),
                    _transition(
                        order=3,
                        elapsed_ms=300,
                        event_type="START",
                        spell_id=12328,
                        spell_name="Death Wish",
                    ),
                    _transition(
                        order=4,
                        elapsed_ms=400,
                        event_type="START",
                        spell_id=17528,
                        spell_name="Mighty Rage",
                        item_id=13442,
                        target_guid=FOCAL,
                        voting=False,
                    ),
                    _transition(
                        order=5,
                        elapsed_ms=500,
                        event_type="START",
                        spell_id=1719,
                        spell_name="Recklessness",
                        direct=False,
                    ),
                ],
            )
        ],
        exact_trace=[
            _trace_target(0, "Creature-0-1-target-a"),
            _trace_target(1, "Creature-0-1-target-a"),
            _trace_target(2, "Creature-0-1-object", voting=False),
            _trace_target(3, "Creature-0-1-target-b"),
        ],
    )
    zero_action = _record(
        encounter_ordinal=1,
        wave_ordinal=2,
        players=[
            _player(
                FOCAL,
                [
                    _transition(
                        order=1,
                        elapsed_ms=250,
                        event_type="GO",
                        spell_id=12721,
                        spell_name="Deep Wounds",
                    )
                ],
            )
        ],
    )
    missing = _record(
        encounter_ordinal=2,
        wave_ordinal=1,
        players=[
            _player(
                OTHER,
                [
                    _transition(
                        order=1,
                        elapsed_ms=750,
                        event_type="START",
                        spell_id=23894,
                        spell_name="Bloodthirst",
                    )
                ],
            )
        ],
    )
    source = tmp_path / "team-wave-v2.jsonl.gz"
    _write_gzip(source, [missing, zero_action, observed])

    inventory = build_route_wave_inventory_v1(source, focal_player_guid=FOCAL)

    waves = inventory["waves"]
    assert [
        (row["encounter_ordinal"], row["wave_ordinal"]) for row in waves
    ] == [(1, 1), (1, 2), (2, 1)]
    first = waves[0]
    assert first["status"] == FOCAL_ACTIONS_OBSERVED
    assert first["focal"]["player"]["guid"] == FOCAL
    assert first["focal"]["spec"]["partition_key"] == "WARRIOR_FURY"
    assert [
        row["action_key"] for row in first["focal_controllable_start_actions"]
    ] == [
        "warrior.bloodthirst",
        "warrior.death_wish",
        "item.mighty_rage_potion",
    ]
    assert first["excluded_focal_action_label_counts"] == {
        "EXCLUDED_GO": 1,
        "EXCLUDED_NON_DIRECT_START": 1,
    }
    assert first["distinct_voting_enemy_target_guids"] == [
        "Creature-0-1-target-a",
        "Creature-0-1-target-b",
    ]
    assert [
        row["resource_id"]
        for row in first["long_cooldown_or_item_candidates"]
    ] == ["cooldown.death_wish", "potion.combat"]
    assert first["observed_duration_ms"] == 500
    assert first["source_observed_window"] == {
        "start_timestamp_ms": 1_800_000_110_000,
        "end_timestamp_ms": 1_800_000_111_000,
        "start_instance_offset_ms": 110_000,
        "end_instance_offset_ms": 111_000,
        "combat_boundary_end_timestamp_ms": 1_800_000_110_900,
        "combat_boundary_end_instance_offset_ms": 110_900,
        "boundary_duration_ms": 900,
        "context_duration_ms": 1_000,
        "source": "EXACT_RECONSTRUCTION_WINDOW_ANCHORS_AND_INSTANCE_OFFSETS",
    }
    assert waves[1]["status"] == FOCAL_NO_ACTIONS
    assert waves[1]["focal_controllable_start_actions"] == []
    assert waves[2]["status"] == FOCAL_MISSING
    assert waves[2]["focal"]["player"] is None
    assert inventory["summary"] == {
        "wave_count": 3,
        "status_counts": {
            FOCAL_ACTIONS_OBSERVED: 1,
            FOCAL_MISSING: 1,
            FOCAL_NO_ACTIONS: 1,
        },
        "focal_controllable_start_action_count": 3,
        "long_cooldown_or_item_candidate_count": 2,
    }
    assert inventory["contracts"]["simulation_executable_authorized"] is False
    assert inventory["contracts"]["comparison_authorized"] is False


def test_exact_guid_does_not_match_suffix() -> None:
    record = _record(
        encounter_ordinal=0,
        wave_ordinal=1,
        players=[_player(FOCAL, [])],
    )

    summary = summarize_route_wave_record_v1(
        record, focal_player_guid="0000ABCDEF01"
    )

    assert summary["status"] == FOCAL_MISSING


def test_empty_transition_wave_reports_unavailable_duration() -> None:
    record = _record(
        encounter_ordinal=0,
        wave_ordinal=1,
        players=[_player(FOCAL, [])],
    )

    summary = summarize_route_wave_record_v1(record, focal_player_guid=FOCAL)

    assert summary["status"] == FOCAL_NO_ACTIONS
    assert summary["observed_duration_ms"] is None
    assert (
        summary["observed_duration_source"]
        == "UNAVAILABLE_NO_PREFIX_TRANSITIONS"
    )


def test_weakened_prefix_contract_is_rejected() -> None:
    transition = _transition(
        order=1,
        elapsed_ms=100,
        event_type="START",
        spell_id=23894,
        spell_name="Bloodthirst",
    )
    transition["future_outcomes_in_state_before"] = True
    record = _record(
        encounter_ordinal=0,
        wave_ordinal=1,
        players=[_player(FOCAL, [transition])],
    )

    with pytest.raises(
        OfflineRouteWaveInventoryV1Error, match="strict-prefix boundary"
    ):
        summarize_route_wave_record_v1(record, focal_player_guid=FOCAL)


def test_source_window_is_not_inferred_when_anchor_is_missing() -> None:
    record = _record(
        encounter_ordinal=0,
        wave_ordinal=1,
        players=[_player(FOCAL, [])],
    )
    broken = deepcopy(record)
    del broken["descriptive_outcome"]["reconstruction_binding"]["window"][
        "last_context_anchor"
    ]

    with pytest.raises(
        OfflineRouteWaveInventoryV1Error, match="last_context_anchor"
    ):
        summarize_route_wave_record_v1(broken, focal_player_guid=FOCAL)
