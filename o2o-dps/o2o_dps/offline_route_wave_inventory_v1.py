"""Build a compact retrospective route-wave inventory from Chronicle v2 rows.

The inventory keeps the exact source wave order and exact focal-player GUID.
It is descriptive input for later route compilation: it neither claims that an
observed START is executable by a selected build nor authorizes a comparison.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
import gzip
import json
from pathlib import Path
from typing import Any

from . import chronicle_external_historical_fury_policy_v3 as policy_v3
from . import chronicle_external_team_wave_model_v2 as team_model_v2
from . import offline_wave_policy_v1 as wave_policy_v1


JSONMap = dict[str, Any]
SCHEMA = "offline_route_wave_inventory/v1"
WAVE_SCHEMA = "offline_route_wave_inventory_wave/v1"
STATUS = "RETROSPECTIVE_ROUTE_WAVE_INVENTORY_COMPLETE"

FOCAL_ACTIONS_OBSERVED = "FOCAL_CONTROLLABLE_START_ACTIONS_OBSERVED"
FOCAL_NO_ACTIONS = "FOCAL_PRESENT_NO_CONTROLLABLE_START_ACTIONS"
FOCAL_MISSING = "FOCAL_PLAYER_NOT_FOUND"


class OfflineRouteWaveInventoryV1Error(ValueError):
    """The Chronicle partition cannot satisfy the inventory contract."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteWaveInventoryV1Error(f"{label} must be an object")
    return value


def _array(value: Any, label: str) -> Sequence[Any]:
    if not isinstance(value, list):
        raise OfflineRouteWaveInventoryV1Error(f"{label} must be an array")
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise OfflineRouteWaveInventoryV1Error(f"{label} must be nonempty text")
    return value


def _nonnegative_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OfflineRouteWaveInventoryV1Error(
            f"{label} must be a nonnegative integer"
        )
    return value


def _optional_positive_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _strict_prefix_transition(
    value: Any, *, label: str
) -> Mapping[str, Any]:
    transition = _mapping(value, label)
    if (
        transition.get("feature_cutoff_is_strict_prefix") is not True
        or transition.get("current_event_present_in_state_before") is not False
        or transition.get("future_outcomes_in_state_before") is not False
    ):
        raise OfflineRouteWaveInventoryV1Error(
            f"{label} does not preserve the Chronicle strict-prefix boundary"
        )
    return transition


def _all_prefix_transitions(
    record: Mapping[str, Any]
) -> tuple[Mapping[str, Any], ...]:
    result: list[Mapping[str, Any]] = []
    for player_index, raw_player in enumerate(
        _array(record.get("players"), "players")
    ):
        player = _mapping(raw_player, f"players[{player_index}]")
        for transition_index, raw_transition in enumerate(
            _array(
                player.get("prefix_transitions"),
                f"players[{player_index}].prefix_transitions",
            )
        ):
            result.append(
                _strict_prefix_transition(
                    raw_transition,
                    label=(
                        f"players[{player_index}].prefix_transitions"
                        f"[{transition_index}]"
                    ),
                )
            )
    unattributed = _mapping(
        record.get("unattributed_episode"), "unattributed_episode"
    )
    for transition_index, raw_transition in enumerate(
        _array(
            unattributed.get("prefix_transitions"),
            "unattributed_episode.prefix_transitions",
        )
    ):
        result.append(
            _strict_prefix_transition(
                raw_transition,
                label=(
                    "unattributed_episode.prefix_transitions"
                    f"[{transition_index}]"
                ),
            )
        )
    return tuple(result)


def _observed_duration(
    transitions: Sequence[Mapping[str, Any]],
) -> tuple[int | None, str]:
    elapsed = [
        _nonnegative_int(
            _mapping(row.get("state_before"), "transition.state_before").get(
                "wave_elapsed_ms"
            ),
            "transition.state_before.wave_elapsed_ms",
        )
        for row in transitions
    ]
    if not elapsed:
        return None, "UNAVAILABLE_NO_PREFIX_TRANSITIONS"
    return max(elapsed), "MAX_STRICT_PREFIX_TRANSITION_WAVE_ELAPSED_MS"


def _source_observed_window(record: Mapping[str, Any]) -> JSONMap:
    outcome = _mapping(record.get("descriptive_outcome"), "descriptive_outcome")
    binding = _mapping(
        outcome.get("reconstruction_binding"),
        "descriptive_outcome.reconstruction_binding",
    )
    window = _mapping(
        binding.get("window"),
        "descriptive_outcome.reconstruction_binding.window",
    )
    first = _mapping(window.get("first_anchor"), "window.first_anchor")
    boundary = _mapping(
        window.get("last_boundary_anchor"), "window.last_boundary_anchor"
    )
    context = _mapping(
        window.get("last_context_anchor"), "window.last_context_anchor"
    )
    result = {
        "start_timestamp_ms": _nonnegative_int(
            first.get("timestamp_ms"), "window.first_anchor.timestamp_ms"
        ),
        "end_timestamp_ms": _nonnegative_int(
            context.get("timestamp_ms"),
            "window.last_context_anchor.timestamp_ms",
        ),
        "start_instance_offset_ms": _nonnegative_int(
            window.get("start_offset_ms"), "window.start_offset_ms"
        ),
        "end_instance_offset_ms": _nonnegative_int(
            window.get("last_observed_context_offset_ms"),
            "window.last_observed_context_offset_ms",
        ),
        "combat_boundary_end_timestamp_ms": _nonnegative_int(
            boundary.get("timestamp_ms"),
            "window.last_boundary_anchor.timestamp_ms",
        ),
        "combat_boundary_end_instance_offset_ms": _nonnegative_int(
            window.get("last_hostile_creature_boundary_offset_ms"),
            "window.last_hostile_creature_boundary_offset_ms",
        ),
        "boundary_duration_ms": _nonnegative_int(
            window.get("boundary_duration_ms"), "window.boundary_duration_ms"
        ),
        "context_duration_ms": _nonnegative_int(
            window.get("context_duration_ms"), "window.context_duration_ms"
        ),
        "source": "EXACT_RECONSTRUCTION_WINDOW_ANCHORS_AND_INSTANCE_OFFSETS",
    }
    if (
        result["end_timestamp_ms"] < result["start_timestamp_ms"]
        or result["end_instance_offset_ms"]
        < result["start_instance_offset_ms"]
        or result["combat_boundary_end_timestamp_ms"]
        < result["start_timestamp_ms"]
        or result["combat_boundary_end_instance_offset_ms"]
        < result["start_instance_offset_ms"]
    ):
        raise OfflineRouteWaveInventoryV1Error(
            "source reconstruction window ends before it starts"
        )
    return result


def _voting_enemy_target_guids(record: Mapping[str, Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw_trace in _array(record.get("exact_trace"), "exact_trace"):
        trace = _mapping(raw_trace, "exact_trace row")
        raw_event = trace.get("event")
        if not isinstance(raw_event, Mapping):
            continue
        target = raw_event.get("target")
        if not isinstance(target, Mapping):
            continue
        guid = target.get("guid")
        if (
            target.get("voting_enemy_target") is True
            and isinstance(guid, str)
            and guid
            and guid not in seen
        ):
            seen.add(guid)
            result.append(guid)
    return result


def _known_item_key(action_key: str, item_id: int | None) -> str:
    if item_id is None:
        return action_key
    for key, ref in wave_policy_v1._ACTION_REF_BY_KEY.items():
        if ref.item_id == item_id:
            return key
    return action_key


def _canonical_start(
    label: Mapping[str, Any],
) -> tuple[str, Any, str, str] | None:
    spell = _mapping(label.get("spell"), "current_event_label.spell")
    classification = policy_v3.classify_action_event(
        event_type="START", spell=spell
    )
    observed = {
        "phase": "START",
        "action_key": (
            classification.action_key
            if classification.role == policy_v3.ROLE_CONTROLLABLE_START
            else None
        ),
        "spell": spell,
        "action_payload": label.get("action"),
    }
    canonical = wave_policy_v1._canonical_action(observed)
    if canonical is None:
        return None
    action_key, action_ref, lane, evidence_status = canonical
    known_key = _known_item_key(
        action_key, action_ref.item_id if action_ref.item_id > 0 else None
    )
    if known_key != action_key:
        action_key = known_key
        action_ref = wave_policy_v1._ACTION_REF_BY_KEY[action_key]
        lane = wave_policy_v1._LANE_BY_KEY[action_key]
    return action_key, action_ref, lane, evidence_status


def _focal_actions(
    focal: Mapping[str, Any]
) -> tuple[list[JSONMap], list[JSONMap], dict[str, int]]:
    actions: list[JSONMap] = []
    candidates: list[JSONMap] = []
    excluded: Counter[str] = Counter()
    prior_order: tuple[int, ...] | None = None
    for index, raw_transition in enumerate(
        _array(focal.get("prefix_transitions"), "focal prefix_transitions")
    ):
        transition = _strict_prefix_transition(
            raw_transition, label=f"focal prefix_transitions[{index}]"
        )
        order_raw = _array(transition.get("order_key"), "transition.order_key")
        order = tuple(
            _nonnegative_int(value, "transition.order_key component")
            for value in order_raw
        )
        if not order or (prior_order is not None and order <= prior_order):
            raise OfflineRouteWaveInventoryV1Error(
                "focal transition order is not strictly increasing"
            )
        prior_order = order
        label = _mapping(
            transition.get("current_event_label"), "current_event_label"
        )
        event_type = label.get("event_type")
        if event_type != "START":
            excluded[f"EXCLUDED_{event_type or 'UNKNOWN'}"] += 1
            continue
        if (
            label.get("source_lane") != "FRIENDLY_PLAYER"
            or label.get("attribution_kind") != "DIRECT_FRIENDLY_PLAYER"
        ):
            excluded["EXCLUDED_NON_DIRECT_START"] += 1
            continue
        canonical = _canonical_start(label)
        if canonical is None:
            excluded["EXCLUDED_UNMAPPED_OR_NONCONTROLLABLE_START"] += 1
            continue
        action_key, action_ref, lane, evidence_status = canonical
        state = _mapping(transition.get("state_before"), "state_before")
        elapsed_ms = _nonnegative_int(
            state.get("wave_elapsed_ms"), "state_before.wave_elapsed_ms"
        )
        spell = _mapping(label.get("spell"), "current_event_label.spell")
        payload = label.get("action")
        item_id = (
            _optional_positive_int(payload.get("item_id"))
            if isinstance(payload, Mapping)
            else None
        )
        if item_id is None and action_ref.item_id > 0:
            item_id = action_ref.item_id
        target = label.get("target")
        target_guid = None
        if isinstance(target, Mapping) and target.get("voting_enemy_target") is True:
            raw_guid = target.get("guid")
            target_guid = raw_guid if isinstance(raw_guid, str) and raw_guid else None
        action = {
            "ordinal": len(actions),
            "at_ms": elapsed_ms,
            "action_key": action_key,
            "lane": lane,
            "spell_id": _optional_positive_int(spell.get("id")),
            "spell_name": (
                spell.get("name")
                if isinstance(spell.get("name"), str)
                else None
            ),
            "item_id": item_id,
            "voting_enemy_target_guid": target_guid,
            "source_trace_index": _nonnegative_int(
                transition.get("trace_index"), "transition.trace_index"
            ),
            "source_order_key": list(order),
            "evidence_status": evidence_status,
        }
        actions.append(action)
        resource_id = wave_policy_v1._FINITE_RESOURCE_BY_KEY.get(action_key)
        if item_id is not None and resource_id is None:
            resource_id = f"item.{item_id}"
        if resource_id is not None:
            candidates.append(
                {
                    "action_ordinal": action["ordinal"],
                    "at_ms": elapsed_ms,
                    "action_key": action_key,
                    "resource_id": resource_id,
                    "candidate_kind": (
                        "ITEM_USE" if item_id is not None else "FINITE_RESOURCE"
                    ),
                    "item_id": item_id,
                }
            )
    return actions, candidates, dict(sorted(excluded.items()))


def summarize_route_wave_record_v1(
    record: Mapping[str, Any], *, focal_player_guid: str
) -> JSONMap:
    """Summarize one v2 wave without turning retrospective data into state."""

    if record.get("schema") != team_model_v2.PARTITION_RECORD_SCHEMA:
        raise OfflineRouteWaveInventoryV1Error(
            f"unsupported wave schema {record.get('schema')!r}"
        )
    focal_guid = _text(focal_player_guid, "focal_player_guid")
    wave = _mapping(record.get("wave"), "wave")
    identity = {
        "instance_id": _text(wave.get("instance_id"), "wave.instance_id"),
        "encounter_id": _text(wave.get("encounter_id"), "wave.encounter_id"),
        "encounter_ordinal": _nonnegative_int(
            wave.get("encounter_ordinal"), "wave.encounter_ordinal"
        ),
        "wave_id": _text(wave.get("wave_id"), "wave.wave_id"),
        "wave_ordinal": _nonnegative_int(
            wave.get("wave_ordinal"), "wave.wave_ordinal"
        ),
    }
    transitions = _all_prefix_transitions(record)
    duration_ms, duration_source = _observed_duration(transitions)
    players = [
        _mapping(value, f"players[{index}]")
        for index, value in enumerate(_array(record.get("players"), "players"))
    ]
    focal_matches = [
        player
        for player in players
        if _mapping(player.get("player"), "player metadata").get("guid")
        == focal_guid
    ]
    if len(focal_matches) > 1:
        raise OfflineRouteWaveInventoryV1Error(
            "the exact focal GUID occurs more than once in one wave"
        )
    if not focal_matches:
        focal_summary: JSONMap = {
            "status": FOCAL_MISSING,
            "requested_guid": focal_guid,
            "player": None,
            "spec": None,
        }
        actions: list[JSONMap] = []
        candidates: list[JSONMap] = []
        excluded: dict[str, int] = {}
        wave_status = FOCAL_MISSING
    else:
        focal = focal_matches[0]
        metadata = _mapping(focal.get("player"), "focal player metadata")
        spec = _mapping(focal.get("warrior_spec_lane"), "focal spec lane")
        focal_summary = {
            "status": "EXACT_FOCAL_GUID_MATCH",
            "requested_guid": focal_guid,
            "player": {
                "guid": focal_guid,
                "name": metadata.get("name") or metadata.get("timeline_name"),
                "class": metadata.get("class"),
                "race": metadata.get("race"),
            },
            "spec": {
                "partition_key": spec.get("partition_key"),
                "observed_spec": spec.get("observed_spec"),
                "evidence_status": spec.get("evidence_status"),
            },
        }
        actions, candidates, excluded = _focal_actions(focal)
        wave_status = FOCAL_ACTIONS_OBSERVED if actions else FOCAL_NO_ACTIONS
    return {
        "schema": WAVE_SCHEMA,
        "status": wave_status,
        **identity,
        "source_observed_window": _source_observed_window(record),
        "observed_duration_ms": duration_ms,
        "observed_duration_source": duration_source,
        "focal": focal_summary,
        "focal_controllable_start_actions": actions,
        "distinct_voting_enemy_target_guids": _voting_enemy_target_guids(record),
        "long_cooldown_or_item_candidates": candidates,
        "excluded_focal_action_label_counts": excluded,
    }


def build_route_wave_inventory_v1(
    input_jsonl_gz: str | Path, *, focal_player_guid: str
) -> JSONMap:
    """Read one v2 JSONL.GZ partition and return sorted compact summaries."""

    source = Path(input_jsonl_gz).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    focal_guid = _text(focal_player_guid, "focal_player_guid")
    waves: list[JSONMap] = []
    with gzip.open(source, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise OfflineRouteWaveInventoryV1Error(
                    f"invalid JSON on line {line_number}: {exc.msg}"
                ) from exc
            waves.append(
                summarize_route_wave_record_v1(
                    _mapping(raw, f"line {line_number}"),
                    focal_player_guid=focal_guid,
                )
            )
    waves.sort(
        key=lambda row: (
            row["encounter_ordinal"],
            row["wave_ordinal"],
            row["instance_id"],
            row["encounter_id"],
            row["wave_id"],
        )
    )
    status_counts = Counter(row["status"] for row in waves)
    return {
        "schema": SCHEMA,
        "status": STATUS,
        "input": {
            "jsonl_gz": str(source),
            "record_schema": team_model_v2.PARTITION_RECORD_SCHEMA,
            "focal_player_guid": focal_guid,
        },
        "summary": {
            "wave_count": len(waves),
            "status_counts": dict(sorted(status_counts.items())),
            "focal_controllable_start_action_count": sum(
                len(row["focal_controllable_start_actions"]) for row in waves
            ),
            "long_cooldown_or_item_candidate_count": sum(
                len(row["long_cooldown_or_item_candidates"]) for row in waves
            ),
        },
        "waves": waves,
        "contracts": {
            "exact_full_focal_guid_only": True,
            "action_labels_are_direct_focal_start_only": True,
            "go_proc_and_outcome_rows_excluded": True,
            "action_time_uses_strict_prefix_state_before": True,
            "source_window_uses_observed_anchors_without_inference": True,
            "retrospective_inventory_not_policy_observation": True,
            "simulation_executable_authorized": False,
            "comparison_authorized": False,
        },
    }


__all__ = (
    "FOCAL_ACTIONS_OBSERVED",
    "FOCAL_MISSING",
    "FOCAL_NO_ACTIONS",
    "OfflineRouteWaveInventoryV1Error",
    "SCHEMA",
    "STATUS",
    "WAVE_SCHEMA",
    "build_route_wave_inventory_v1",
    "summarize_route_wave_record_v1",
)
