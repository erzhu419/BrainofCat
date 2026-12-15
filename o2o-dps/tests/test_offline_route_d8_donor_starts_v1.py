from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from o2o_dps.offline_route_d8_donor_starts_v1 import (
    D900_FOCAL_PLAYER_GUID,
    D900_WAVE70_ID,
    OfflineRouteD8DonorStartsV1Error,
    extract_d900_wave70_fury_starts_v1,
)


OTHER_FURY = "0x0000000000000001"
TARGET = "0xF13000F241276D09"


def _transition(
    index: int,
    *,
    player_guid: str,
    event_type: str = "START",
    spell_id: int = 23894,
    item_id: int | None = None,
    direct: bool = True,
    voting_enemy: bool = True,
) -> dict[str, object]:
    order = [0, 0, index * 100, index, 0]
    background = {
        "filter_contract": "exclude strict-prefix focal player DMG",
        "focal_player_guid": player_guid,
        "excluded_focal_damage": index * 10,
        "included_explicit_other_player_damage": 400 + index,
        "included_unattributed_damage": 20,
        "included_background_damage": 420 + index,
        "prefix_elapsed_average_background_dps": 100.0,
    }
    return {
        "trace_index": index,
        "order_key": order,
        "state_before": {
            "cutoff_semantics": "strictly before current exact EventMeta order_key",
            "cutoff_exclusive_order_key": order,
            "wave_elapsed_ms": index * 100,
            "prefix_trace_exclusive_index": index,
            "prefix_trace_event_count": index,
            "observed_target_prefix_state_ref": {
                "observed_target_count": 2,
                "observed_dead_target_count": 1 if index > 1 else 0,
            },
            "actor_last_observed_target_guid": TARGET if index > 1 else None,
            "leave_one_player_out_background_before": background,
        },
        "current_event_label": {
            "event_type": event_type,
            "spell": {"id": spell_id, "name": f"spell-{spell_id}"},
            "action": {"phase": event_type, "item_id": item_id},
            "target": {
                "guid": TARGET if voting_enemy else player_guid,
                "lane": "HOSTILE_CREATURE" if voting_enemy else "FRIENDLY_PLAYER",
                "voting_enemy_target": voting_enemy,
            },
            "source_lane": "FRIENDLY_PLAYER" if direct else "FRIENDLY_OBJECT",
            "attribution_kind": (
                "DIRECT_FRIENDLY_PLAYER" if direct else "OFFICIAL_OWNER"
            ),
        },
        "feature_cutoff_is_strict_prefix": True,
        "current_event_present_in_state_before": False,
        "future_outcomes_in_state_before": False,
    }


def _player(
    guid: str,
    *,
    spec: str = "Fury",
    transitions: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "player": {"guid": guid, "name": guid, "class": "WARRIOR"},
        "warrior_spec_lane": {
            "partition_key": f"WARRIOR_{spec.upper()}",
            "observed_spec": spec,
            "evidence_status": "OBSERVED",
            "exact_guid_match": True,
            "fury_or_arms_conflict_free_observation": True,
        },
        "prefix_transitions": transitions or [],
    }


def _wave(players: list[dict[str, object]], wave_id: str = D900_WAVE70_ID) -> dict[str, object]:
    return {
        "schema": "chronicle_external_team_wave_model_wave/v2",
        "wave": {
            "instance_id": "d900-instance",
            "encounter_id": "encounter-70",
            "wave_id": wave_id,
            "wave_ordinal": 70,
        },
        "players": players,
    }


def _write(path: Path, rows: list[dict[str, object]]) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def test_extracts_all_fury_starts_with_exact_action_and_strict_prefix(
    tmp_path: Path,
) -> None:
    path = tmp_path / "stage5.jsonl.gz"
    _write(
        path,
        [
            _wave([], wave_id="other-wave"),
            _wave(
                [
                    _player(
                        D900_FOCAL_PLAYER_GUID,
                        transitions=[
                            _transition(1, player_guid=D900_FOCAL_PLAYER_GUID),
                            _transition(
                                2,
                                player_guid=D900_FOCAL_PLAYER_GUID,
                                event_type="GO",
                            ),
                            _transition(
                                3,
                                player_guid=D900_FOCAL_PLAYER_GUID,
                                spell_id=17528,
                                item_id=13442,
                                voting_enemy=False,
                            ),
                            _transition(
                                4,
                                player_guid=D900_FOCAL_PLAYER_GUID,
                                spell_id=1719,
                                direct=False,
                            ),
                        ],
                    ),
                    _player(
                        OTHER_FURY,
                        transitions=[
                            _transition(
                                5, player_guid=OTHER_FURY, spell_id=999999
                            )
                        ],
                    ),
                    _player("arms-player", spec="Arms"),
                ]
            ),
        ],
    )
    manifest = extract_d900_wave70_fury_starts_v1(path)

    assert manifest["source"]["record_line_number"] == 2
    assert manifest["source"]["wave_id"] == D900_WAVE70_ID
    assert manifest["fury_player_count"] == 2
    assert manifest["start_count"] == 4
    by_guid = {player["player_guid"]: player for player in manifest["players"]}
    assert set(by_guid) == {D900_FOCAL_PLAYER_GUID, OTHER_FURY}
    starts = by_guid[D900_FOCAL_PLAYER_GUID]["starts"]
    assert [row["wave_elapsed_ms"] for row in starts] == [100, 300, 400]
    assert starts[0]["observed_action"]["spell_id"] == 23894
    assert starts[0]["observed_action"]["target_guid"] == TARGET
    assert starts[0]["derived_action_mapping"] == {
        "status": "MAPPED",
        "reason": "KNOWN_ONTOLOGY_SERVER_START",
        "action_key": "warrior.bloodthirst",
        "action_ref": {"spell_id": 23894},
        "lane": "gcd",
    }
    assert starts[0]["strict_prefix_before"]["observed_target_count"] == 2
    assert starts[0]["strict_prefix_before"]["actor_last_observed_target_guid"] is None
    potion = starts[1]
    assert potion["observed_action"]["item_id"] == 13442
    assert potion["observed_action"]["target_guid"] is None
    assert potion["observed_action"]["exact_target"]["guid"] == D900_FOCAL_PLAYER_GUID
    assert potion["derived_action_mapping"]["action_key"] == "item.mighty_rage_potion"
    assert potion["strict_prefix_before"]["observed_dead_target_count"] == 1
    assert potion["strict_prefix_before"]["leave_one_player_out_background_before"][
        "included_background_damage"
    ] == 423
    assert starts[2]["derived_action_mapping"]["status"] == "UNMAPPED"
    assert by_guid[OTHER_FURY]["starts"][0]["derived_action_mapping"]["status"] == "UNMAPPED"
    assert manifest["contract"]["offline_donor_is_not_a_reconstructed_feedback_policy"]


def test_rejects_noncausal_prefix_and_unobserved_fury_spec(tmp_path: Path) -> None:
    transition = _transition(1, player_guid=OTHER_FURY)
    transition["future_outcomes_in_state_before"] = True
    path = tmp_path / "noncausal.jsonl.gz"
    _write(path, [_wave([_player(OTHER_FURY, transitions=[transition])])])
    with pytest.raises(OfflineRouteD8DonorStartsV1Error, match="strict-prefix"):
        extract_d900_wave70_fury_starts_v1(path)

    player = _player(OTHER_FURY)
    player["warrior_spec_lane"]["exact_guid_match"] = False
    _write(path, [_wave([player])])
    with pytest.raises(OfflineRouteD8DonorStartsV1Error, match="exact conflict-free"):
        extract_d900_wave70_fury_starts_v1(path)
