"""Drive one responsive two-wave route through one native dynamic-v6 load.

This is a development-only composition layer.  Native target death gates own
wave timing, while ``ResponsiveTeamBridgeAdapterV1`` owns causal teammate
emissions and the exact per-wave actor whitelist.  The wrapper services every
ready teammate wake before returning a state to the candidate policy and
never aliases the route load as dynamic-v4.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, is_dataclass, replace
import hashlib
import json
from typing import Any, Callable, Mapping, Sequence

from .causal_action_program_v1 import (
    ImportedReactiveProgramBindingV1,
)
from .offline_route_native_case_v1 import CompiledResponsiveRouteNativeCaseV1
from .offline_route_program_v1 import (
    build_responsive_route_program_runtime_v1,
)
from .responsive_action_program_replay_v1 import (
    NativeDynamicV4ResponsiveActionProgramReplayV1,
)
from .responsive_team_bridge_adapter_v1 import (
    CausalBranchBindingV1,
    LoadedResponsiveTeammateModelV1,
    ResponsiveTeamBridgeAdapterV1,
)
from .sim_bridge import ActionRef


JSONMap = dict[str, Any]
SCHEMA = "o2o_responsive_route_driven_bridge/v1"
RECEIPT_NAMESPACE = "DEVELOPMENT_RESPONSIVE_ROUTE_V6"


class ResponsiveRouteDrivenBridgeV1Error(RuntimeError):
    """The native route and responsive scheduler lost their shared binding."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ResponsiveRouteDrivenBridgeV1Error(f"{label} must be an object")
    return value


def _integer(value: Any, label: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ResponsiveRouteDrivenBridgeV1Error(
            f"{label} must be an integer >= {minimum}"
        )
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise ResponsiveRouteDrivenBridgeV1Error(f"{label} must be nonempty text")
    return value


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return _plain(asdict(value))
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if hasattr(value, "__dict__"):
        return {
            key: _plain(item)
            for key, item in vars(value).items()
            if not key.startswith("_")
        }
    return value


def route_successor_endpoint_v1(
    state: Mapping[str, Any],
) -> JSONMap | None:
    """Return an exact native relative-horizon endpoint, if it was reached."""

    route = state.get("route_death_gates")
    if not isinstance(route, Mapping):
        return None
    gates = route.get("gates")
    if not isinstance(gates, list) or not gates:
        return None
    final = gates[-1]
    if not isinstance(final, Mapping):
        return None
    reached = final.get("successor_horizon_reached_at_ms")
    if reached is None:
        return None
    reached_ms = _integer(reached, "successor horizon reached_at_ms")
    scheduled_ms = _integer(
        final.get("successor_horizon_at_ms"),
        "successor horizon at_ms",
    )
    if reached_ms != scheduled_ms or state.get("time_ms") != reached_ms:
        raise ResponsiveRouteDrivenBridgeV1Error(
            "native route endpoint state is not at its exact successor horizon"
        )
    return {
        "schema": f"{SCHEMA}/successor_endpoint",
        "gate_index": _integer(final.get("gate_index"), "endpoint gate_index"),
        "unlock_at_ms": _integer(final.get("unlock_at_ms"), "endpoint unlock_at_ms"),
        "successor_horizon_ms": _integer(
            final.get("successor_horizon_ms"), "endpoint successor_horizon_ms"
        ),
        "successor_horizon_at_ms": scheduled_ms,
        "successor_horizon_reached_at_ms": reached_ms,
        "exact_native_pause": True,
        "comparison_authorized": False,
    }


class ResponsiveRouteDrivenBridgeV1:
    """Route-aware proxy that returns only lifecycle-synchronized states."""

    def __init__(
        self,
        *,
        bridge: Any,
        compiled: CompiledResponsiveRouteNativeCaseV1,
        loaded_model: LoadedResponsiveTeammateModelV1,
        teammate_seed: int,
        max_responsive_events: int = 100_000,
        pair_id: str | None = None,
        branch_id: str | None = None,
        candidate_suffix_id: str | None = None,
    ) -> None:
        if not isinstance(compiled, CompiledResponsiveRouteNativeCaseV1):
            raise TypeError("compiled must be CompiledResponsiveRouteNativeCaseV1")
        if not compiled.native_execution_ready:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "compiled route is not native-execution ready"
            )
        if not isinstance(loaded_model, LoadedResponsiveTeammateModelV1):
            raise TypeError("loaded_model must be LoadedResponsiveTeammateModelV1")
        self._bridge = bridge
        self._compiled = compiled
        self._loaded_model = loaded_model
        self._teammate_seed = _integer(teammate_seed, "teammate_seed")
        self._max_responsive_events = _integer(
            max_responsive_events, "max_responsive_events", minimum=1
        )
        if pair_id is not None:
            self._pair_id: str | None = _text(pair_id, "pair_id")
        else:
            self._pair_id = None
        candidate_identity = compiled.route_program.route_program_id
        self._branch_id = _text(
            branch_id or candidate_identity, "branch_id"
        )
        self._candidate_suffix_id = _text(
            candidate_suffix_id or candidate_identity,
            "candidate_suffix_id",
        )
        self.runtime: Any | None = None
        self.adapter: ResponsiveTeamBridgeAdapterV1 | None = None
        self.branch: CausalBranchBindingV1 | None = None
        self.load_result: Any | None = None
        self.initial_wake: JSONMap | None = None
        self.responsive_event_count = 0
        self.responsive_applied_damage = 0.0
        self.status_counts: dict[str, int] = {}
        self.first_wire_receipt: JSONMap | None = None
        self.last_wire_receipt: JSONMap | None = None
        self._last_state: JSONMap | None = None
        self._lifecycle_sync_count = 0
        self._gap_state_count = 0
        self._gap_wake_violation_count = 0
        self._state_replacement_count = 0
        self._native_load_count = 0
        self._cached_route_state: JSONMap | None = None
        self._cached_route_receipts: JSONMap | None = None
        self._cached_fresh_pull_state: JSONMap | None = None
        self._cached_terminal_targets: tuple[JSONMap, ...] = ()
        self._cached_candidate_successor_damage: JSONMap | None = None
        self._cached_actor_lifecycle_audit: JSONMap | None = None
        self._cached_actor_lifecycle_transitions: tuple[JSONMap, ...] = ()
        self._cached_successor_endpoint: JSONMap | None = None
        self._cached_route_endpoint_diagnostic: JSONMap | None = None

    def __enter__(self) -> "ResponsiveRouteDrivenBridgeV1":
        enter = getattr(self._bridge, "__enter__", None)
        if callable(enter):
            entered = enter()
            if entered is not None and entered is not self._bridge:
                self._bridge = entered
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> Any:
        exit_method = getattr(self._bridge, "__exit__", None)
        if callable(exit_method):
            return exit_method(exc_type, exc, traceback)
        close = getattr(self._bridge, "close", None)
        if callable(close):
            close()
        return False

    def __getattr__(self, name: str) -> Any:
        return getattr(self._bridge, name)

    def load_dynamic_v4(self, *_args: Any, **_kwargs: Any) -> Any:
        raise ResponsiveRouteDrivenBridgeV1Error(
            "responsive routes require load_dynamic_v6; dynamic-v4 labeling is forbidden"
        )

    def _prefix_content_sha256(self) -> str:
        case = self._compiled.case
        route = self._compiled.route_program
        # Only the successor program varies between D6 lanes.  Its program ID,
        # behavior and enclosing route ID are candidate suffix data, not part
        # of the common causal prefix.  The predecessor program, both target
        # bindings, the route-owned cooldown schedule and the native
        # environment remain frozen and therefore belong in this digest.
        common_route = {
            "predecessor_cells": [
                cell.to_dict() for cell in route.cells[:-1]
            ],
            "successor_runtime_binding": (
                route.cells[-1].runtime_binding.to_dict()
            ),
            "route_owned_action_refs": [
                action.to_wire() for action in route.route_owned_action_refs
            ],
            "cooldown_resources": [
                resource.to_dict() for resource in route.cooldown_resources
            ],
        }
        return _canonical_sha256(
            {
                "schema": f"{SCHEMA}/causal_prefix",
                "request": case.request,
                "dynamic_config_sha256": case.dynamic_config.content_sha256,
                "route_gates": self._compiled.route_gates.to_wire(),
                "common_route": common_route,
                "candidate_actor_guid": case.candidate_player_guid,
                "target_guid_by_index": list(case.native_target_guids),
                "actor_lifecycle": self._compiled.actor_lifecycle.to_wire(),
                "runtime_time_ms": self.runtime.time_ms,
                "runtime_health": dict(sorted(self.runtime.health.items())),
            }
        )

    def load_dynamic_v6(
        self,
        request: Mapping[str, Any],
        seed: int,
        dynamic: Any,
        route_gates: Any,
        player_state: Any | None = None,
    ) -> Any:
        if self.adapter is not None or self._native_load_count:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "one route-driven bridge may load exactly one native environment"
            )
        simulator_seed = _integer(seed, "simulator seed")
        case = self._compiled.case
        if dict(request) != case.request:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route replay request differs from compiled native case"
            )
        if dynamic != case.dynamic_config:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route replay dynamic config differs from compiled native case"
            )
        if route_gates != self._compiled.route_gates:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route replay death gates differ from compiled native case"
            )

        self.runtime = deepcopy(case.runtime)
        result = self._bridge.load_dynamic_v6(
            request,
            simulator_seed,
            dynamic,
            route_gates,
            player_state,
        )
        generation = _integer(
            result.dynamic_receipt.environment_generation,
            "environment_generation",
            minimum=1,
        )
        prefix_content_sha256 = self._prefix_content_sha256()
        pair_id = self._pair_id or (
            f"route-pair::{prefix_content_sha256[:24]}::"
            f"{simulator_seed}::{self._teammate_seed}"
        )
        self.branch = CausalBranchBindingV1(
            pair_id=pair_id,
            branch_id=self._branch_id,
            candidate_suffix_id=self._candidate_suffix_id,
            prefix_content_sha256=prefix_content_sha256,
            simulator_seed=simulator_seed,
            teammate_seed=self._teammate_seed,
            environment_generation=generation,
            dynamic_config_sha256=case.dynamic_config.content_sha256,
            model_provenance_sha256=self._loaded_model.provenance.content_sha256,
        )
        self.adapter = ResponsiveTeamBridgeAdapterV1(
            bridge=self._bridge,
            runtime=self.runtime,
            loaded_model=self._loaded_model,
            candidate_actor_guid=case.candidate_player_guid,
            target_guid_by_index=case.native_target_guids,
            branch=self.branch,
            wake_horizon_exclusive_ms=dynamic.idle_advance_horizon_ms,
        )
        self._native_load_count = 1
        driven = self._service_state(_mapping(result.state, "route load state"))
        self.load_result = replace(result, state=dict(driven))
        return self.load_result

    def _record_emission(self, step: Mapping[str, Any]) -> None:
        emitted = _mapping(step.get("emitted"), "responsive emitted step")
        receipt = dict(_mapping(emitted.get("wire_receipt"), "wire receipt"))
        status = _text(receipt.get("status"), "wire receipt status")
        applied = receipt.get("applied_damage")
        if isinstance(applied, bool) or not isinstance(applied, (int, float)):
            raise ResponsiveRouteDrivenBridgeV1Error(
                "wire receipt applied_damage must be numeric"
            )
        self.responsive_event_count += 1
        self.responsive_applied_damage += float(applied)
        self.status_counts[status] = self.status_counts.get(status, 0) + 1
        if self.first_wire_receipt is None:
            self.first_wire_receipt = receipt
        self.last_wire_receipt = receipt

    @staticmethod
    def _pending_wake(state: Mapping[str, Any]) -> bool:
        response = state.get("dynamic_team_response")
        return isinstance(response, Mapping) and (
            response.get("pending_wake_id") is not None
            or response.get("pending_wake_time_ms") is not None
        )

    def _target_endpoint_rows(
        self, state: Mapping[str, Any]
    ) -> tuple[JSONMap, ...]:
        semantics = _mapping(
            state.get("dynamic_target_semantics"),
            "route dynamic_target_semantics",
        )
        rows = semantics.get("targets")
        if not isinstance(rows, list):
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route target semantics lacks its target registry"
            )
        expected = tuple(range(len(self._compiled.case.native_target_guids)))
        result: list[JSONMap] = []
        for position, raw in enumerate(rows):
            row = _mapping(raw, f"route target semantics row {position}")
            target_index = _integer(
                row.get("target_index"),
                f"route target semantics row {position} target_index",
            )
            maximum = row.get("maximum_health")
            current = row.get("current_health")
            if (
                isinstance(maximum, bool)
                or not isinstance(maximum, (int, float))
                or isinstance(current, bool)
                or not isinstance(current, (int, float))
            ):
                raise ResponsiveRouteDrivenBridgeV1Error(
                    "route target health must be numeric"
                )
            dead = row.get("dead")
            if not isinstance(dead, bool):
                raise ResponsiveRouteDrivenBridgeV1Error(
                    "route target dead state must be boolean"
                )
            death_time = row.get("death_time_ms")
            if death_time is not None:
                death_time = _integer(
                    death_time,
                    f"route target semantics row {position} death_time_ms",
                )
            result.append(
                {
                    "target_index": target_index,
                    "target_guid": self._compiled.case.native_target_guids[
                        target_index
                    ],
                    "current_health": float(current),
                    "maximum_health": float(maximum),
                    "dead": dead,
                    "death_time_ms": death_time,
                    "attackable": bool(row.get("attackable")),
                }
            )
        if tuple(row["target_index"] for row in result) != expected:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route target endpoint registry differs from compiled indexes"
            )
        return tuple(result)

    def _candidate_successor_damage_summary(
        self, route_state: Mapping[str, Any]
    ) -> JSONMap:
        gates = route_state.get("gates")
        if not isinstance(gates, list) or not gates:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route state lacks its final death gate"
            )
        final_gate = _mapping(gates[-1], "final route death gate")
        unlock_at_ms = _integer(
            final_gate.get("unlock_at_ms"), "final route unlock_at_ms"
        )
        successor_indexes = tuple(
            self._compiled.route_gates.gates[-1].unlock_target_indexes
        )
        reader = getattr(
            self._bridge, "dynamic_candidate_damage_receipts", None
        )
        if not callable(reader):
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route bridge lacks candidate damage receipts"
            )
        batch = _plain(reader(cursor=0))
        batch_map = _mapping(batch, "candidate damage receipt batch")
        raw_receipts = batch_map.get("receipts")
        if not isinstance(raw_receipts, list):
            raise ResponsiveRouteDrivenBridgeV1Error(
                "candidate damage receipt batch lacks receipts"
            )
        matching_count = 0
        applied_count = 0
        applied_damage = 0.0
        first_time_ms = None
        last_time_ms = None
        for position, raw in enumerate(raw_receipts):
            receipt = _mapping(raw, f"candidate damage receipt {position}")
            target_index = _integer(
                receipt.get("target_index"),
                f"candidate damage receipt {position} target_index",
            )
            time_ms = _integer(
                receipt.get("time_ms"),
                f"candidate damage receipt {position} time_ms",
            )
            if target_index not in successor_indexes or time_ms < unlock_at_ms:
                continue
            damage = receipt.get("applied_damage")
            if isinstance(damage, bool) or not isinstance(damage, (int, float)):
                raise ResponsiveRouteDrivenBridgeV1Error(
                    "candidate receipt applied_damage must be numeric"
                )
            matching_count += 1
            if float(damage) > 0:
                applied_count += 1
            applied_damage += float(damage)
            first_time_ms = time_ms if first_time_ms is None else min(
                first_time_ms, time_ms
            )
            last_time_ms = time_ms if last_time_ms is None else max(
                last_time_ms, time_ms
            )
        return {
            "successor_target_indexes": list(successor_indexes),
            "unlock_at_ms": unlock_at_ms,
            "filter": "target_index in successor indexes and time_ms >= unlock_at_ms",
            "matching_receipt_count": matching_count,
            "positive_applied_receipt_count": applied_count,
            "applied_damage": applied_damage,
            "first_matching_time_ms": first_time_ms,
            "last_matching_time_ms": last_time_ms,
            "candidate_receipt_stream_count": len(raw_receipts),
            "candidate_receipt_next_cursor": batch_map.get("next_cursor"),
        }

    def _cache_route_diagnostics(
        self,
        state: Mapping[str, Any],
        *,
        include_receipt_streams: bool,
        actor_audit: Mapping[str, Any] | None = None,
    ) -> None:
        """Snapshot diagnostics while the raw bridge is still alive."""

        route_reader = getattr(self._bridge, "route_death_gate_state", None)
        if not callable(route_reader):
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route bridge lacks typed route_death_gate_state"
            )
        route_state = _mapping(
            _plain(route_reader(state)), "typed route death-gate state"
        )
        fresh_reader = getattr(self._bridge, "fresh_pull_charge_state", None)
        fresh_pull = (
            _plain(fresh_reader(state))
            if callable(fresh_reader)
            else _plain(state.get("fresh_pull_charge"))
        )
        if fresh_pull is not None and not isinstance(fresh_pull, Mapping):
            raise ResponsiveRouteDrivenBridgeV1Error(
                "fresh-pull state must be an object"
            )
        endpoint = route_successor_endpoint_v1(state)
        audit = (
            dict(actor_audit)
            if actor_audit is not None
            else self.adapter.actor_lifecycle_audit_snapshot()
            if self.adapter is not None
            else None
        )
        transitions = (
            tuple(self.adapter.actor_lifecycle_transition_receipts())
            if self.adapter is not None
            else ()
        )
        self._cached_route_state = deepcopy(dict(route_state))
        self._cached_fresh_pull_state = (
            deepcopy(dict(fresh_pull))
            if isinstance(fresh_pull, Mapping)
            else None
        )
        self._cached_terminal_targets = self._target_endpoint_rows(state)
        self._cached_actor_lifecycle_audit = (
            deepcopy(audit) if audit is not None else None
        )
        self._cached_actor_lifecycle_transitions = tuple(
            deepcopy(dict(row)) for row in transitions
        )
        self._cached_successor_endpoint = (
            deepcopy(endpoint) if endpoint is not None else None
        )

        if include_receipt_streams:
            receipt_reader = getattr(
                self._bridge, "route_death_gate_receipts", None
            )
            if not callable(receipt_reader):
                raise ResponsiveRouteDrivenBridgeV1Error(
                    "route bridge lacks typed route death-gate receipts"
                )
            self._cached_route_receipts = _plain(receipt_reader(cursor=0))
            self._cached_candidate_successor_damage = (
                self._candidate_successor_damage_summary(route_state)
            )

        gates = route_state.get("gates")
        final_gate = (
            dict(_mapping(gates[-1], "cached final route gate"))
            if isinstance(gates, list) and gates
            else None
        )
        leak = (
            audit.get("union_roster_emission_leakage_detected")
            if isinstance(audit, Mapping)
            else None
        )
        self._cached_route_endpoint_diagnostic = {
            "schema": f"{SCHEMA}/endpoint_diagnostic",
            "state_time_ms": state.get("time_ms"),
            "endpoint_reached": endpoint is not None,
            "gate": final_gate,
            "successor_endpoint": deepcopy(endpoint),
            "targets": [deepcopy(row) for row in self._cached_terminal_targets],
            "candidate_successor_damage": deepcopy(
                self._cached_candidate_successor_damage
            ),
            "actor_lifecycle_leak_audit": {
                "union_roster_emission_leakage_detected": leak,
                "no_responsive_wakes_observed_in_gap": (
                    self._gap_wake_violation_count == 0
                ),
                "gap_wake_violation_count": self._gap_wake_violation_count,
                "audit": deepcopy(audit),
            },
            "fresh_pull_charge": deepcopy(self._cached_fresh_pull_state),
            "development_only": True,
            "comparison_authorized": False,
        }

    def _service_state(self, state: Mapping[str, Any]) -> JSONMap:
        if self.adapter is None:
            raise ResponsiveRouteDrivenBridgeV1Error(
                "route state servicing requires a loaded responsive adapter"
            )
        current = dict(state)
        iterations = 0
        while True:
            iterations += 1
            if iterations > self._max_responsive_events + 10_000:
                raise ResponsiveRouteDrivenBridgeV1Error(
                    "route responsive service loop exceeded its bound"
                )
            self.adapter.synchronize_route_actor_lifecycle(current)
            self._lifecycle_sync_count += 1
            audit = self.adapter.actor_lifecycle_audit_snapshot()
            runtime_audit = _mapping(audit.get("runtime"), "actor lifecycle runtime")
            phase_kind = runtime_audit.get("phase_kind")
            if phase_kind == "INTER_WAVE_GAP":
                self._gap_state_count += 1
                if current.get("wake_ready") is not None or self._pending_wake(current):
                    self._gap_wake_violation_count += 1
                    raise ResponsiveRouteDrivenBridgeV1Error(
                        "responsive wake survived into the inter-wave gap"
                    )
                self._cache_route_diagnostics(
                    current,
                    include_receipt_streams=False,
                    actor_audit=audit,
                )
                self._last_state = current
                return current

            if current.get("wake_ready") is not None:
                if self.responsive_event_count >= self._max_responsive_events:
                    raise ResponsiveRouteDrivenBridgeV1Error(
                        "responsive event limit exceeded before route completion"
                    )
                step = self.adapter.emit_global_ready_and_rearm()
                self._record_emission(_mapping(step, "responsive scheduled step"))
                current = dict(
                    _mapping(self._bridge.state(), "state after responsive event")
                )
                continue

            if bool(current.get("finished")) or route_successor_endpoint_v1(current):
                self._cache_route_diagnostics(
                    current,
                    include_receipt_streams=True,
                    actor_audit=audit,
                )
                self._last_state = current
                return current

            armed = audit.get("armed_actor_guids")
            active = audit.get("active_teammate_actor_guids")
            if not isinstance(armed, list) or not isinstance(active, list):
                raise ResponsiveRouteDrivenBridgeV1Error(
                    "actor lifecycle audit lacks scheduling registries"
                )
            if active and not armed:
                wake = self.adapter.arm_global_next()
                if wake is not None and self.initial_wake is None:
                    self.initial_wake = dict(wake)
                if wake is not None:
                    current = dict(
                        _mapping(self._bridge.state(), "state after wake arm")
                    )
                    continue
            self._cache_route_diagnostics(
                current,
                include_receipt_streams=False,
                actor_audit=audit,
            )
            self._last_state = current
            return current

    def _replace_state_result(self, result: Any) -> Any:
        if isinstance(result, Mapping):
            self._state_replacement_count += 1
            return self._service_state(result)
        state = getattr(result, "state", None)
        if not isinstance(state, Mapping) or not is_dataclass(result):
            raise ResponsiveRouteDrivenBridgeV1Error(
                "mutating bridge result lacks a replaceable state"
            )
        driven = self._service_state(state)
        changes: JSONMap = {"state": dict(driven)}
        if hasattr(result, "finished"):
            changes["finished"] = bool(driven.get("finished"))
        if hasattr(result, "needs_input"):
            changes["needs_input"] = bool(driven.get("needs_input"))
        self._state_replacement_count += 1
        return replace(result, **changes)

    def state(self) -> JSONMap:
        return dict(self._replace_state_result(self._bridge.state()))

    def advance(self) -> JSONMap:
        return dict(self._replace_state_result(self._bridge.advance()))

    def wait(self, wait_ms: int) -> JSONMap:
        return dict(self._replace_state_result(self._bridge.wait(wait_ms)))

    def act(self, action: Any, *, attempt_id: str | None = None) -> Any:
        return self._replace_state_result(
            self._bridge.act(action, attempt_id=attempt_id)
        )

    def act_post_gcd_queue(self, action: ActionRef) -> Any:
        return self._replace_state_result(
            self._bridge.act_post_gcd_queue(action)
        )

    def cancel_queue(self) -> Any:
        return self._replace_state_result(self._bridge.cancel_queue())

    def set_target(self, target_index: int) -> Any:
        return self._replace_state_result(self._bridge.set_target(target_index))

    def start_attack(self) -> Any:
        return self._replace_state_result(self._bridge.start_attack())

    def stop_cast(self) -> Any:
        return self._replace_state_result(self._bridge.stop_cast())

    def configure_press_clock(self, period_ms: int, phase_ms: int = 0) -> JSONMap:
        return dict(
            self._replace_state_result(
                self._bridge.configure_press_clock(period_ms, phase_ms)
            )
        )

    def finish_press(self) -> JSONMap:
        return dict(self._replace_state_result(self._bridge.finish_press()))

    def route_lifecycle_diagnostic(self) -> JSONMap:
        """Return the latest in-context snapshot without making a bridge RPC."""

        return {
            "schema": f"{SCHEMA}/diagnostic",
            "native_load_command": "load_dynamic_v6",
            "native_load_count": self._native_load_count,
            "one_native_environment_per_seed": self._native_load_count == 1,
            "dynamic_v4_mislabel_used": False,
            "branch_binding": self.branch.to_wire() if self.branch else None,
            "runtime_is_fresh_deepcopy": (
                self.runtime is not None
                and self.runtime is not self._compiled.case.runtime
            ),
            "route_state": deepcopy(self._cached_route_state),
            "route_receipts": deepcopy(self._cached_route_receipts),
            "successor_endpoint": deepcopy(self._cached_successor_endpoint),
            "route_endpoint_diagnostic": deepcopy(
                self._cached_route_endpoint_diagnostic
            ),
            "actor_lifecycle_audit": deepcopy(
                self._cached_actor_lifecycle_audit
            ),
            "actor_lifecycle_transition_receipts": [
                deepcopy(row)
                for row in self._cached_actor_lifecycle_transitions
            ],
            "lifecycle_sync_count": self._lifecycle_sync_count,
            "gap_state_count": self._gap_state_count,
            "gap_wake_violation_count": self._gap_wake_violation_count,
            "no_responsive_wakes_observed_in_gap": (
                self._gap_wake_violation_count == 0
            ),
            "state_replacement_count": self._state_replacement_count,
            "responsive_event_count": self.responsive_event_count,
            "responsive_applied_damage": self.responsive_applied_damage,
            "responsive_status_counts": dict(sorted(self.status_counts.items())),
            "initial_wake": self.initial_wake,
            "first_wire_receipt": self.first_wire_receipt,
            "last_wire_receipt": self.last_wire_receipt,
            "development_only": True,
            "comparison_authorized": False,
            "training_authorized": False,
            "deployment_authorized": False,
        }

    def route_endpoint_diagnostic(self) -> JSONMap:
        """Return the cached route endpoint; safe after context shutdown."""

        if self._cached_route_endpoint_diagnostic is None:
            return {
                "schema": f"{SCHEMA}/endpoint_diagnostic",
                "endpoint_reached": False,
                "state_time_ms": None,
                "development_only": True,
                "comparison_authorized": False,
            }
        return deepcopy(self._cached_route_endpoint_diagnostic)


class NativeDynamicV6ResponsiveRouteActionProgramReplayV1(
    NativeDynamicV4ResponsiveActionProgramReplayV1
):
    """Route-specific action-program replay with honest v6 receipt identity."""

    def __init__(
        self,
        *,
        bridge_factory: Callable[[], ResponsiveRouteDrivenBridgeV1],
        compiled: CompiledResponsiveRouteNativeCaseV1,
        imported_bindings: Sequence[ImportedReactiveProgramBindingV1] = (),
    ) -> None:
        if not isinstance(compiled, CompiledResponsiveRouteNativeCaseV1):
            raise TypeError("compiled must be CompiledResponsiveRouteNativeCaseV1")

        def load_route(
            bridge: ResponsiveRouteDrivenBridgeV1,
            _case: Any,
            seed: int,
        ) -> Any:
            return bridge.load_dynamic_v6(
                compiled.case.request,
                seed,
                compiled.case.dynamic_config,
                compiled.route_gates,
            )

        super().__init__(
            bridge_factory=bridge_factory,
            case_factory=lambda _seed: compiled.case,
            observation_projector_factory=(
                lambda _case: compiled.build_prefix_projector()
            ),
            imported_bindings=imported_bindings,
            environment_loader=load_route,
            receipt_namespace=RECEIPT_NAMESPACE,
            frontier_detector=route_successor_endpoint_v1,
        )
        self.compiled = compiled


def build_responsive_route_action_program_replay_v1(
    compiled: CompiledResponsiveRouteNativeCaseV1,
    *,
    raw_bridge_factory: Callable[[], Any],
    loaded_model: LoadedResponsiveTeammateModelV1,
    teammate_seed: int,
    max_responsive_events: int = 100_000,
) -> NativeDynamicV6ResponsiveRouteActionProgramReplayV1:
    """Bind a fresh route-aware bridge factory to an action-program replay."""

    if not callable(raw_bridge_factory):
        raise TypeError("raw_bridge_factory must be callable")
    if not isinstance(loaded_model, LoadedResponsiveTeammateModelV1):
        raise TypeError("loaded_model must be LoadedResponsiveTeammateModelV1")

    _program, route_binding = build_responsive_route_program_runtime_v1(
        compiled.route_program
    )

    def bridge_factory() -> ResponsiveRouteDrivenBridgeV1:
        return ResponsiveRouteDrivenBridgeV1(
            bridge=raw_bridge_factory(),
            compiled=compiled,
            loaded_model=loaded_model,
            teammate_seed=teammate_seed,
            max_responsive_events=max_responsive_events,
        )

    return NativeDynamicV6ResponsiveRouteActionProgramReplayV1(
        bridge_factory=bridge_factory,
        compiled=compiled,
        imported_bindings=(route_binding,),
    )


__all__ = (
    "NativeDynamicV6ResponsiveRouteActionProgramReplayV1",
    "RECEIPT_NAMESPACE",
    "ResponsiveRouteDrivenBridgeV1",
    "ResponsiveRouteDrivenBridgeV1Error",
    "SCHEMA",
    "build_responsive_route_action_program_replay_v1",
    "route_successor_endpoint_v1",
)
