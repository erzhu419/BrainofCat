"""D15 start inputs and fieldwise observations, without historical defaults.

Typed v5/v6 checkpoints restore a supported pre-event subset. A successor
wave instead continues the same native route environment; its visible state
is evidence of that execution, not a serialized simulator snapshot.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping, Sequence

from . import brainofcat_shadow_checkpoint_v1 as shadow
from . import historical_fury_source_bound_prefix_checkpoint_v1 as historical
from .sim_bridge import AvailableAction
from .sim_bridge_dynamic_v5 import PlayerStateCheckpointV1
from .sim_bridge_dynamic_v6 import ROUTE_GATE_APPLIED


SCHEMA = "offline_route_d15_start_state/v1"


def _field(quality: str, value: Any, source: str, **details: Any) -> dict[str, Any]:
    return {"quality": quality, "value": deepcopy(value), "source": source, **details}


def d15_controlled_start_state_v1(checkpoint: PlayerStateCheckpointV1, *,
        profile_id: str, raid_buff_context: Mapping[str, Any]) -> dict[str, Any]:
    """Retain exactly the declared supported input; do not claim observation."""
    if not isinstance(checkpoint, PlayerStateCheckpointV1):
        raise TypeError("checkpoint must be PlayerStateCheckpointV1")
    wire = checkpoint.to_wire()
    names = {
        "player.rage_current": "rage_current", "player.stance": "stance",
        "timers.gcd_remaining_ms": "gcd_remaining_ms",
        "timers.cooldowns_remaining_ms": "cooldowns",
        "timers.main_hand_swing_remaining_ms": "mh_swing_remaining_ms",
        "timers.off_hand_swing_remaining_ms": "oh_swing_remaining_ms",
        "queue.next_swing": "queued_next_swing",
        "player.self_auras_and_procs": "self_auras_and_procs",
        "target.candidate_owned_existing_debuffs": "candidate_owned_debuffs",
    }
    fields = {name: _field("CONTROLLED_INPUT", wire[key], "PlayerStateCheckpointV1")
              for name, key in names.items()}
    # Empty restoration lists do not describe configured raid buffs, passive
    # auras or hidden native proc internals. Capture their actual live state.
    for name in ("player.self_auras_and_procs", "target.candidate_owned_existing_debuffs"):
        fields[name]["scope"] = "EXPLICIT_EMPTY_RESTORE_PAYLOAD"
    return {"schema": SCHEMA, "mode": "CONTROLLED_PRE_EVENT_INPUT", "profile_id": profile_id,
            "fields": fields, "player_state": wire,
            "raid_buff_context": _field("CONTROLLED_INPUT", dict(raid_buff_context), "RaidSimRequest.raid.buffs"),
            "load_path": "load_dynamic_v5_or_v6_player_state",
            "historical_state_observed": False, "canonical_snapshot_restore_supported": False}


def capture_d15_native_carried_start_state_v1(state: Mapping[str, Any],
        available_actions: Sequence[AvailableAction], *, wave_id: str,
        gate_index: int | None = None) -> dict[str, Any]:
    """Capture a native route boundary or later first observable successor state.

The actual observation timestamp stays distinct from the gate's unlock time.
No state is synthesized, reset, or converted to a restorable v1 checkpoint.
"""
    time_ms = state["time_ms"]
    route = state.get("route_death_gates", {})
    boundary: dict[str, Any] = {"gate_index": gate_index, "observed_at_ms": time_ms}
    if gate_index is not None:
        gate = next((row for row in route.get("gates", []) if row["gate_index"] == gate_index), None)
        if gate is None or gate.get("status") != ROUTE_GATE_APPLIED:
            raise ValueError("native successor capture requires its applied route gate")
        unlock_at_ms = gate["unlock_at_ms"]
        if unlock_at_ms is None or time_ms < unlock_at_ms:
            raise ValueError("native successor observation precedes its unlock")
        boundary.update(unlock_at_ms=unlock_at_ms,
                        observation_delay_ms=time_ms - unlock_at_ms,
                        at_exact_native_unlock=time_ms == unlock_at_ms,
                        native_target_indexes=list(gate["unlock_target_indexes"]))

    def observed(key: str) -> dict[str, Any]:
        return (_field("NATIVE_OBSERVATION", state[key], f"native.state.{key}")
                if key in state else _field("MISSING", None, f"native.state.{key}"))

    fields = {name: observed(key) for name, key in {
        "player.stance": "stance", "timers.gcd_remaining_ms": "gcd_remaining_ms",
        "timers.main_hand_swing_remaining_ms": "mh_swing_remaining_ms",
        "timers.off_hand_swing_remaining_ms": "oh_swing_remaining_ms",
        "queue.next_swing": "swing_queue", "player.current_cast": "current_cast",
        "player.autoattack_active": "autoattack_active",
    }.items()}
    power = state.get("power", {})
    fields["player.rage_current"] = (_field("NATIVE_OBSERVATION", power["current"], "native.state.power.current")
        if power.get("type") == "rage" and "current" in power else _field("MISSING", None, "native.state.power"))
    fields["timers.cooldowns_remaining_ms"] = _field(
        "NATIVE_EFFECTIVE_ACTION_CD_OBSERVATION",
        [{"action": row.action.to_wire(), "remaining_ms": row.ready_in_ms,
          "cooldown_duration_ms": row.cooldown_duration_ms,
          "legal": row.legal, "triggers_gcd": row.triggers_gcd} for row in available_actions],
        "native.actions", scope="APL_ACTION_SURFACE_MAX_OWN_AND_SHARED_CD",
        own_and_shared_timers_separately_observed=False)
    fields["player.self_auras_and_procs"] = observed("auras")
    fields["player.self_auras_and_procs"]["scope"] = "VISIBLE_ACTIVE_AURA_IDENTITIES_STACKS_AND_REMAINING"
    fields["player.self_auras_and_procs"]["complete_proc_internal_state_observed"] = False
    fields["target.candidate_owned_existing_debuffs"] = _field(
        "PARTIAL" if "target_auras" in state else "MISSING", state.get("target_auras"),
        "native.state.target_auras", caster_ownership_observed=False,
        selected_native_target_index=state.get("target_index"))
    for name, key in (("target.max_health", "target_health_max"), ("target.current_health", "target_health")):
        fields[name] = (observed(key) if state.get("target_health_known") is True
                        else _field("MISSING", None, f"native.state.{key}"))
        fields[name]["selected_native_target_index"] = state.get("target_index")
    return {"schema": SCHEMA, "mode": "NATIVE_CARRIED_WITHIN_ROUTE", "wave_id": wave_id,
            "boundary": boundary, "environment_generation": route.get("environment_generation"),
            "fields": fields, "player_state": None,
            "execution_path": "CONTINUE_SAME_NATIVE_ENVIRONMENT_WITHOUT_RELOAD",
            "historical_state_observed": False, "canonical_snapshot_restore_supported": False}


def d15_historical_start_state_evidence_v1(row: Mapping[str, Any]) -> dict[str, Any]:
    """Keep strict-prefix or client field quality exactly as its importer found it."""
    if row.get("schema") == historical.ROW_SCHEMA:
        checked = historical.validate_checkpoint_row(row)
        mode, blockers = "HISTORICAL_STRICT_PREFIX_EVIDENCE", checked["blocking_fields"]
        binding = {"source_identity": checked["source_identity"], "window_start": checked["window_start"]}
    elif row.get("schema") == shadow.SCHEMA:
        checked = shadow.validate_record(row)
        if checked["kind"] != "checkpoint":
            raise ValueError("D15 historical start evidence requires a checkpoint row")
        mode, blockers = "SHADOW_CLIENT_OBSERVATION", checked["exactCheckpointBlockers"]
        binding = {key: checked.get(key) for key in ("sessionId", "pullId", "playerGuid", "targetGuid", "at")}
    else:
        raise ValueError("unsupported D15 historical start evidence schema")
    return {"schema": SCHEMA, "mode": mode, "source_schema": checked["schema"],
            "source_binding": deepcopy(binding), "fields": deepcopy(checked["fields"]),
            "blocking_fields": list(blockers), "player_state": None,
            "historical_state_observed": True, "canonical_snapshot_restore_supported": False}
