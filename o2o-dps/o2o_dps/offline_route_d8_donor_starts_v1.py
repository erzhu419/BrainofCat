"""Extract observed Fury START donors from the exact d900 Stage-5 wave.

This is a compact source manifest, not a reconstructed player policy.  The
current START label and its strictly preceding observation are kept separate.
"""

from __future__ import annotations

from copy import deepcopy
import gzip
import json
from pathlib import Path
from typing import Any, Mapping

from .offline_route_wave_inventory_v1 import _canonical_start
from .offline_team_wave_policy_v1 import KNOWN_TEAM_WAVE_SCHEMA_V2


JSONMap = dict[str, Any]
SCHEMA = "offline_route_d8_fury_start_donors/v1"
D900_WAVE70_ID = "2accf012-8c67-48f1-bec8-6766ded4d3f4:external-v2-wave:1"
D900_FOCAL_PLAYER_GUID = "0x0000000000576754"


class OfflineRouteD8DonorStartsV1Error(ValueError):
    """The selected Stage-5 record cannot support an exact donor manifest."""


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteD8DonorStartsV1Error(f"{label} must be an object")
    return value


def _array(value: object, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise OfflineRouteD8DonorStartsV1Error(f"{label} must be an array")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise OfflineRouteD8DonorStartsV1Error(f"{label} must be nonempty text")
    return value


def _count(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OfflineRouteD8DonorStartsV1Error(
            f"{label} must be a nonnegative integer"
        )
    return value


def _observed_guid(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _mapping_status(label: Mapping[str, Any]) -> JSONMap:
    """Map only direct player STARTs to native simulator identities."""

    if (
        label.get("source_lane") != "FRIENDLY_PLAYER"
        or label.get("attribution_kind") != "DIRECT_FRIENDLY_PLAYER"
    ):
        return {
            "status": "UNMAPPED",
            "reason": "NOT_DIRECT_FRIENDLY_PLAYER_START",
            "action_key": None,
            "action_ref": None,
            "lane": None,
        }
    canonical = _canonical_start(label)
    if canonical is None:
        return {
            "status": "UNMAPPED",
            "reason": "NOT_IN_CURRENT_NATIVE_ACTION_ONTOLOGY",
            "action_key": None,
            "action_ref": None,
            "lane": None,
        }
    action_key, action_ref, lane, evidence_status = canonical
    return {
        "status": "MAPPED",
        "reason": evidence_status,
        "action_key": action_key,
        "action_ref": action_ref.to_wire(),
        "lane": lane,
    }


def _start(
    transition: Mapping[str, Any], *, ordinal: int, player_guid: str
) -> JSONMap | None:
    label = _mapping(transition.get("current_event_label"), "current_event_label")
    if label.get("event_type") != "START":
        return None
    if (
        transition.get("feature_cutoff_is_strict_prefix") is not True
        or transition.get("current_event_present_in_state_before") is not False
        or transition.get("future_outcomes_in_state_before") is not False
    ):
        raise OfflineRouteD8DonorStartsV1Error(
            "START lacks a strict-prefix observation boundary"
        )
    state = _mapping(transition.get("state_before"), "state_before")
    target_ref = _mapping(
        state.get("observed_target_prefix_state_ref"),
        "state_before.observed_target_prefix_state_ref",
    )
    background = _mapping(
        state.get("leave_one_player_out_background_before"),
        "state_before.leave_one_player_out_background_before",
    )
    if background.get("focal_player_guid") != player_guid:
        raise OfflineRouteD8DonorStartsV1Error(
            "leave-one-out prefix names a different player"
        )
    spell = _mapping(label.get("spell"), "current_event_label.spell")
    action = _mapping(label.get("action"), "current_event_label.action")
    target = _mapping(label.get("target"), "current_event_label.target")
    order_key = _array(transition.get("order_key"), "transition.order_key")
    if not order_key:
        raise OfflineRouteD8DonorStartsV1Error("START has no order_key")
    order = [_count(value, "order_key component") for value in order_key]
    if state.get("cutoff_exclusive_order_key") != order:
        raise OfflineRouteD8DonorStartsV1Error(
            "START state cutoff differs from its exact order_key"
        )
    trace_index = _count(transition.get("trace_index"), "trace_index")
    if state.get("prefix_trace_exclusive_index") != trace_index:
        raise OfflineRouteD8DonorStartsV1Error(
            "START trace index differs from its strict-prefix cutoff"
        )
    raw_target_guid = _observed_guid(target.get("guid"))
    enemy_target_guid = (
        raw_target_guid if target.get("voting_enemy_target") is True else None
    )
    spell_id = spell.get("id")
    if spell_id is not None:
        spell_id = _count(spell_id, "spell.id")
    item_id = action.get("item_id")
    if item_id is not None:
        item_id = _count(item_id, "action.item_id")
    return {
        "ordinal": ordinal,
        "wave_elapsed_ms": _count(
            state.get("wave_elapsed_ms"), "state_before.wave_elapsed_ms"
        ),
        "order_key": order,
        "trace_index": trace_index,
        "observed_action": {
            "spell_id": spell_id,
            "spell_name": spell.get("name"),
            "item_id": item_id,
            "spell": deepcopy(dict(spell)),
            "action": deepcopy(dict(action)),
            "target_guid": enemy_target_guid,
            "exact_target": deepcopy(dict(target)),
            "source_lane": label.get("source_lane"),
            "attribution_kind": label.get("attribution_kind"),
        },
        "strict_prefix_before": {
            "cutoff_semantics": state.get("cutoff_semantics"),
            "prefix_trace_exclusive_index": trace_index,
            "prefix_trace_event_count": _count(
                state.get("prefix_trace_event_count"),
                "state_before.prefix_trace_event_count",
            ),
            "observed_target_count": _count(
                target_ref.get("observed_target_count"),
                "observed_target_count",
            ),
            "observed_dead_target_count": _count(
                target_ref.get("observed_dead_target_count"),
                "observed_dead_target_count",
            ),
            "actor_last_observed_target_guid": _observed_guid(
                state.get("actor_last_observed_target_guid")
            ),
            "leave_one_player_out_background_before": deepcopy(dict(background)),
        },
        "derived_action_mapping": _mapping_status(label),
    }


def _extract_record(
    record: Mapping[str, Any], *, source: Path, line_number: int
) -> JSONMap:
    if record.get("schema") != KNOWN_TEAM_WAVE_SCHEMA_V2:
        raise OfflineRouteD8DonorStartsV1Error(
            "selected wave has an unsupported Stage-5 schema"
        )
    wave = _mapping(record.get("wave"), "wave")
    players: list[JSONMap] = []
    seen_guids: set[str] = set()
    for raw in _array(record.get("players"), "players"):
        player = _mapping(raw, "player record")
        identity = _mapping(player.get("player"), "player identity")
        if identity.get("class") != "WARRIOR":
            continue
        lane = _mapping(player.get("warrior_spec_lane"), "warrior_spec_lane")
        if lane.get("partition_key") != "WARRIOR_FURY":
            continue
        if (
            lane.get("observed_spec") != "Fury"
            or lane.get("evidence_status") != "OBSERVED"
            or lane.get("exact_guid_match") is not True
            or lane.get("fury_or_arms_conflict_free_observation") is not True
        ):
            raise OfflineRouteD8DonorStartsV1Error(
                "Fury lane lacks exact conflict-free observed spec evidence"
            )
        guid = _text(identity.get("guid"), "Fury player GUID")
        if guid in seen_guids:
            raise OfflineRouteD8DonorStartsV1Error("duplicate Fury player GUID")
        seen_guids.add(guid)
        starts: list[JSONMap] = []
        previous_order: list[int] | None = None
        for raw_transition in _array(
            player.get("prefix_transitions"), "player.prefix_transitions"
        ):
            transition = _mapping(raw_transition, "prefix transition")
            current = _start(transition, ordinal=len(starts), player_guid=guid)
            if current is None:
                continue
            if previous_order is not None and current["order_key"] <= previous_order:
                raise OfflineRouteD8DonorStartsV1Error(
                    "Fury START order is not strictly increasing"
                )
            previous_order = current["order_key"]
            starts.append(current)
        players.append(
            {
                "player_guid": guid,
                "player_name": identity.get("name"),
                "observed_spec": "Fury",
                "spec_evidence": {
                    "status": "EXACT_GUID_CONFLICT_FREE_OBSERVED",
                    "source_partition_key": lane.get("partition_key"),
                },
                "is_d900_focal_player": guid == D900_FOCAL_PLAYER_GUID,
                "start_count": len(starts),
                "starts": starts,
            }
        )
    if not players:
        raise OfflineRouteD8DonorStartsV1Error(
            "selected wave has no exact observed Fury warrior"
        )
    players.sort(key=lambda row: row["player_guid"])
    return {
        "schema": SCHEMA,
        "source": {
            "partition_locator": str(source),
            "record_line_number": line_number,
            "stage5_schema": KNOWN_TEAM_WAVE_SCHEMA_V2,
            "instance_id": _text(wave.get("instance_id"), "wave.instance_id"),
            "encounter_id": _text(wave.get("encounter_id"), "wave.encounter_id"),
            "wave_id": _text(wave.get("wave_id"), "wave.wave_id"),
            "wave_ordinal": _count(wave.get("wave_ordinal"), "wave.wave_ordinal"),
        },
        "analysis_binding": {"focal_player_guid": D900_FOCAL_PLAYER_GUID},
        "fury_player_count": len(players),
        "start_count": sum(row["start_count"] for row in players),
        "players": players,
        "contract": {
            "start_labels_are_observed_not_client_intent": True,
            "strict_prefix_before_excludes_current_action_and_future_outcomes": True,
            "derived_action_mapping_is_not_an_observation": True,
            "offline_donor_is_not_a_reconstructed_feedback_policy": True,
        },
    }


def extract_d900_wave70_fury_starts_v1(
    path: str | Path, *, wave_id: str = D900_WAVE70_ID
) -> JSONMap:
    """Stream the compressed Stage-5 partition until one exact wave is found."""

    source = Path(path)
    wanted = _text(wave_id, "wave_id")
    opener = gzip.open if source.suffix.casefold() == ".gz" else open
    with opener(source, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise OfflineRouteD8DonorStartsV1Error(
                    f"invalid Stage-5 JSON on line {line_number}: {exc}"
                ) from exc
            if not isinstance(row, Mapping):
                raise OfflineRouteD8DonorStartsV1Error(
                    f"Stage-5 line {line_number} must be an object"
                )
            wave = row.get("wave")
            if isinstance(wave, Mapping) and wave.get("wave_id") == wanted:
                return _extract_record(row, source=source, line_number=line_number)
    raise OfflineRouteD8DonorStartsV1Error(f"wave_id {wanted!r} not found in {source}")


__all__ = (
    "D900_FOCAL_PLAYER_GUID",
    "D900_WAVE70_ID",
    "OfflineRouteD8DonorStartsV1Error",
    "SCHEMA",
    "extract_d900_wave70_fury_starts_v1",
)
