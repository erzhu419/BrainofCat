"""Development-only contract for a responsive teammate model on the Go bridge.

The v14 bridge supplements dynamic-v3/v4's target-bound load-time schedule
with a responsive two-stage protocol.  It can therefore represent a teammate
choosing a different living target after a candidate kills the historical
target early:

1. arm a simulator-owned wake for the sampled next teammate event time; and
2. at that wake, sample the mark and target from the then-current causal prefix,
   then submit the event through the Go dynamic-target damage lifecycle.

The adapter retains one absolute next-event deadline per actor, arms only the
globally earliest event, and uses a cursor-bound Go receipt as the authority for
every candidate and teammate health transition.  The legacy probe remains only
to document why v12 cannot run this adapter; it is not the current capability
status.
"""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
import math
import random
import re
from typing import Any, Iterator, Mapping, Sequence

from .chronicle_external_teammate_response_model_v1 import (
    ABLATION_B,
    ABLATION_C,
    ABLATION_D,
    DynamicTeamRuntimeV1,
    teammate_physical_damage_response_v1,
)
from .sim_bridge import SimBridgeCommandError


JSONMap = dict[str, Any]

ADAPTER_SCHEMA = "o2o_responsive_team_bridge_adapter/v1"
WAKE_SCHEMA = "o2o_dynamic_team_wake/v1"
EVENT_SCHEMA = "o2o_dynamic_team_event/v2"
EVENT_RECEIPT_SCHEMA = "o2o_dynamic_team_response_receipt/v2"
EVENT_RECEIPTS_SCHEMA = "o2o_dynamic_team_response_receipts/v2"
GAP_PROOF_SCHEMA = "o2o_responsive_team_bridge_gap_proof/v1"

ARM_WAKE_COMMAND = "arm_dynamic_team_wake"
EMIT_EVENT_COMMAND = "emit_dynamic_team_event"
EVENT_RECEIPTS_COMMAND = "dynamic_team_response_receipts"
REQUIRED_COMMANDS = (
    ARM_WAKE_COMMAND,
    EMIT_EVENT_COMMAND,
    EVENT_RECEIPTS_COMMAND,
)
SAME_TIMESTAMP_ORDER = (
    "TARGET_SEMANTICS_BEFORE_FIXED_BACKGROUND_BEFORE_RESPONSIVE_TEAM_WAKE_"
    "BEFORE_ENVIRONMENT_WAKE_BEFORE_CANDIDATE"
)
_SHA256 = re.compile(r"[0-9a-f]{64}")
_EVENT_TYPES = frozenset({"START", "GO", "FAIL", "DMG", "HEAL"})
_EVENT_STATUSES = frozenset(
    {
        "APPLIED",
        "OBSERVED_NO_DAMAGE",
        "OBSERVED_NON_HOSTILE_DAMAGE",
        "CANCELED_TARGET_UNATTACKABLE",
    }
)


class ResponsiveTeamBridgeAdapterV1Error(RuntimeError):
    """The responsive-team bridge contract or causal ordering was violated."""


@dataclass
class HealthSyncAuditV1:
    checks: int = 0
    mismatches: int = 0


_HP_AUDIT: ContextVar[HealthSyncAuditV1 | None] = ContextVar("hp_audit", default=None)


@contextmanager
def capture_health_sync_v1() -> Iterator[HealthSyncAuditV1]:
    """Count comparisons at the adapter even if replay wraps a failed check."""
    audit = HealthSyncAuditV1()
    token = _HP_AUDIT.set(audit)
    try:
        yield audit
    finally:
        _HP_AUDIT.reset(token)


def _require_health_match(matches: bool, message: str) -> None:
    audit = _HP_AUDIT.get()
    if audit is not None:
        audit.checks += 1
        audit.mismatches += int(not matches)
    if not matches:
        raise ResponsiveTeamBridgeAdapterV1Error(message)


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise ResponsiveTeamBridgeAdapterV1Error(f"{label} must be nonempty text")
    return value


def _sha256(value: Any, label: str) -> str:
    text = _text(value, label)
    if _SHA256.fullmatch(text) is None:
        raise ResponsiveTeamBridgeAdapterV1Error(f"{label} must be lowercase SHA-256")
    return text


def _apply_unattributed_damage(
    runtime: DynamicTeamRuntimeV1,
    *,
    time_ms: int,
    target_guid: str,
    applied_damage: int | float,
    source_name: str,
) -> JSONMap:
    """Mirror an authoritative fixed-background receipt in adapter state."""

    now = _integer(time_ms, "runtime unattributed damage time_ms")
    if now < runtime.time_ms:
        raise ResponsiveTeamBridgeAdapterV1Error(
            "runtime unattributed damage time regressed"
        )
    target = _text(target_guid, "runtime unattributed damage target guid")
    if target not in runtime.health:
        raise ResponsiveTeamBridgeAdapterV1Error(
            "runtime unattributed damage target is unknown"
        )
    source = _text(source_name, "source_name")
    damage = float(applied_damage)
    _require_health_match(
        math.isfinite(damage) and 0 < damage <= runtime.health[target],
        "runtime unattributed applied damage differs from live health",
    )
    runtime.advance_to(now)
    if target not in runtime.alive_target_guids():
        raise ResponsiveTeamBridgeAdapterV1Error(
            "runtime unattributed damage target has not been introduced"
        )
    runtime.health[target] -= damage
    killed = runtime.health[target] <= 0
    runtime._replay.observe(
        {
            "trace_kind": "UNATTRIBUTED_EVENT",
            "anchor": {"offset_ms": now},
            "event": {
                "event_type": "DMG",
                "source": {"guid": None, "lane": "UNKNOWN"},
                "target": {
                    "guid": target,
                    "lane": "HOSTILE_CREATURE",
                    "voting_enemy_target": True,
                },
                "spell": {"id": None, "name": source},
                "attribution": {
                    "attribution_kind": "UNATTRIBUTED",
                    "player_guid": None,
                },
                "damage": {
                    "amount": int(round(damage)),
                    "amount_source": "AUTHORITATIVE_BACKGROUND_RECEIPT",
                },
            },
        }
    )
    retargets: list[JSONMap] = []
    if killed:
        runtime._replay._observe_target(
            target, "HOSTILE_CREATURE", now, dead=True
        )
        for actor_guid, actor in sorted(runtime.actors.items()):
            if actor.current_target_guid == target:
                actor.current_target_guid = None
                retargets.append(
                    {
                        "actor_guid": actor_guid,
                        "dead_target_guid": target,
                        "retargeted_to": None,
                    }
                )
        if not runtime.remaining_target_guids():
            runtime.kill_clock_ms = now
    return {
        "time_ms": now,
        "actor_guid": None,
        "actor_role": "FIXED_BACKGROUND_AUTHORITATIVE_PREFIX",
        "event_type": "DMG",
        "target_guid": target,
        "requested_damage": damage,
        "applied_damage": damage,
        "overkill_damage": 0.0,
        "killed": killed,
        "retargets": retargets,
        "all_targets_dead": runtime.kill_clock_ms is not None,
        "kill_clock_ms": runtime.kill_clock_ms,
    }


def _integer(value: Any, label: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ResponsiveTeamBridgeAdapterV1Error(
            f"{label} must be an integer >= {minimum}"
        )
    return value


def _number(value: Any, label: str, *, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ResponsiveTeamBridgeAdapterV1Error(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result < minimum:
        raise ResponsiveTeamBridgeAdapterV1Error(
            f"{label} must be finite and >= {minimum}"
        )
    return result


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ResponsiveTeamBridgeAdapterV1Error(f"{label} must be an object")
    return value


@dataclass(frozen=True)
class TeammateModelProvenanceV1:
    """Identity and scientific scope of the already-materialized model."""

    source_artifact_schema: str
    source_artifact_content_sha256: str
    model_content_sha256: str
    variant_id: str
    training_scope: str
    current_source_held_out: bool
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        _text(self.source_artifact_schema, "model source_artifact_schema")
        _sha256(
            self.source_artifact_content_sha256,
            "model source_artifact_content_sha256",
        )
        _sha256(self.model_content_sha256, "model_content_sha256")
        if self.variant_id not in {ABLATION_B, ABLATION_C, ABLATION_D}:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "responsive runtime requires a learned B/C/D teammate model"
            )
        _text(self.training_scope, "model training_scope")
        if not isinstance(self.current_source_held_out, bool):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "current_source_held_out must be boolean"
            )
        object.__setattr__(self, "content_sha256", _canonical_sha256(self.to_wire()))

    def to_wire(self) -> JSONMap:
        return {
            "source_artifact_schema": self.source_artifact_schema,
            "source_artifact_content_sha256": self.source_artifact_content_sha256,
            "model_content_sha256": self.model_content_sha256,
            "model_content_scope": "canonical selected serialized B/C/D runtime model",
            "variant_id": self.variant_id,
            "training_scope": self.training_scope,
            "current_source_held_out": self.current_source_held_out,
            "development_only": True,
            "comparison_eligible": False,
            "voting_eligible": False,
            "deployment_eligible": False,
        }


@dataclass(frozen=True)
class LoadedResponsiveTeammateModelV1:
    """One atomically validated model, artifact identity, and source claim."""

    model: Any
    provenance: TeammateModelProvenanceV1
    result_content_sha256: str
    current_source_evidence: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.provenance, TeammateModelProvenanceV1):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate model requires validated provenance"
            )
        result_sha = _sha256(
            self.result_content_sha256, "loaded teammate result_content_sha256"
        )
        if result_sha != self.provenance.source_artifact_content_sha256:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate result identity differs from provenance"
            )
        if not isinstance(self.current_source_evidence, Mapping):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate current_source_evidence must be an object"
            )
        if getattr(self.model, "variant_id", None) != self.provenance.variant_id:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate model variant differs from provenance"
            )
        if (
            getattr(self.model, "model_content_sha256", None)
            != self.provenance.model_content_sha256
        ):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate model content identity differs from provenance"
            )
        if not callable(getattr(self.model, "sample_delay", None)) or not callable(
            getattr(self.model, "sample_emission", None)
        ):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate model lacks the responsive sampling surface"
            )


@dataclass(frozen=True)
class CausalBranchBindingV1:
    """Common-prefix identity plus the branch-specific candidate suffix."""

    pair_id: str
    branch_id: str
    candidate_suffix_id: str
    prefix_content_sha256: str
    simulator_seed: int
    teammate_seed: int
    environment_generation: int
    dynamic_config_sha256: str
    model_provenance_sha256: str
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        for value, label in (
            (self.pair_id, "pair_id"),
            (self.branch_id, "branch_id"),
            (self.candidate_suffix_id, "candidate_suffix_id"),
        ):
            _text(value, label)
        _sha256(self.prefix_content_sha256, "prefix_content_sha256")
        _sha256(self.dynamic_config_sha256, "dynamic_config_sha256")
        _sha256(self.model_provenance_sha256, "model_provenance_sha256")
        _integer(self.simulator_seed, "simulator_seed")
        _integer(self.teammate_seed, "teammate_seed")
        _integer(self.environment_generation, "environment_generation", minimum=1)
        object.__setattr__(self, "content_sha256", _canonical_sha256(self.to_wire()))

    def to_wire(self) -> JSONMap:
        return {
            "pair_id": self.pair_id,
            "branch_id": self.branch_id,
            "candidate_suffix_id": self.candidate_suffix_id,
            "prefix_content_sha256": self.prefix_content_sha256,
            "simulator_seed": self.simulator_seed,
            "teammate_seed": self.teammate_seed,
            "environment_generation": self.environment_generation,
            "dynamic_config_sha256": self.dynamic_config_sha256,
            "model_provenance_sha256": self.model_provenance_sha256,
        }


def validate_matched_causal_pair_v1(
    left: CausalBranchBindingV1, right: CausalBranchBindingV1
) -> JSONMap:
    """Require one observed prefix and distinct candidate-controlled suffixes."""

    common_fields = (
        "pair_id",
        "prefix_content_sha256",
        "simulator_seed",
        "teammate_seed",
        "dynamic_config_sha256",
        "model_provenance_sha256",
    )
    differing = [
        field for field in common_fields if getattr(left, field) != getattr(right, field)
    ]
    if differing:
        raise ResponsiveTeamBridgeAdapterV1Error(
            "causal pair common-prefix binding differs: " + ", ".join(differing)
        )
    if left.branch_id == right.branch_id:
        raise ResponsiveTeamBridgeAdapterV1Error("causal pair branch_id must differ")
    if left.candidate_suffix_id == right.candidate_suffix_id:
        raise ResponsiveTeamBridgeAdapterV1Error(
            "causal pair candidate_suffix_id must differ"
        )
    return {
        "schema": f"{ADAPTER_SCHEMA}/matched_causal_pair",
        "status": "MATCHED_PREFIX_DISTINCT_CANDIDATE_SUFFIX",
        "pair_id": left.pair_id,
        "prefix_content_sha256": left.prefix_content_sha256,
        "simulator_seed": left.simulator_seed,
        "teammate_seed": left.teammate_seed,
        "branch_ids": [left.branch_id, right.branch_id],
        "candidate_suffix_ids": [
            left.candidate_suffix_id,
            right.candidate_suffix_id,
        ],
        "future_candidate_suffix_visible_to_teammate_model": False,
        "realized_candidate_prefix_effects_visible_to_teammate_model": True,
        "comparison_eligible": False,
        "deployment_eligible": False,
    }


def required_go_protocol_contract_v1() -> JSONMap:
    """Machine-readable contract needed before a real bridge run can exist."""

    return {
        "schema": ADAPTER_SCHEMA + "/required_go_protocol",
        "required_commands": list(REQUIRED_COMMANDS),
        "same_timestamp_order": SAME_TIMESTAMP_ORDER,
        "wake_contract": {
            "simulator_owns_deadline": True,
            "pause_at_exact_deadline_before_candidate": True,
            "state_exposes_bound_wake_id": True,
            "allows_rearm_while_policy_input_is_suspended": True,
        },
        "emit_contract": {
            "requires_current_simulator_time": True,
            "python_selects_from_live_alive_and_attackable_registry_while_simulator_paused": True,
            "go_receipt_reports_dead_or_unattackable_cancellation": True,
            "go_applies_damage_through_dynamic_target_lifecycle": True,
            "wire_separates_observed_damage_from_hostile_requested_damage": True,
            "positive_non_hostile_damage_preserved_without_hostile_hp_change": True,
            "diagnostic_target_modes_never_resolve_to_live_targets": True,
            "targeted_zero_damage_dmg_mark_preserved_with_positive_damage_ordinal": True,
            "untargeted_zero_damage_dmg_mark_preserved_with_zero_damage_ordinal": True,
            "untargeted_zero_damage_dmg_mark_enters_causal_prefix": True,
            "receipt_includes_damage_ordinal_health_and_death": True,
        },
        "scientific_boundary": {
            "model_receives_live_prefix_only": True,
            "candidate_policy_identity_visible_to_model": False,
            "fixed_future_target_schedule": False,
            "development_only": True,
            "comparison_eligible": False,
            "voting_eligible": False,
            "deployment_eligible": False,
        },
    }


def probe_responsive_team_protocol_gap_v1(bridge: Any) -> JSONMap:
    """Probe an old JSONL surface without loading or mutating an environment."""

    try:
        bridge._request(
            ARM_WAKE_COMMAND,
            responsive={
                "schema": WAKE_SCHEMA,
                "model_content_sha256": "0" * 64,
                "wake_id": "protocol-probe",
                "time_ms": 1,
            },
        )
    except SimBridgeCommandError as error:
        message = str(error)
        absent = f'unknown command "{ARM_WAKE_COMMAND}"'
        if absent in message:
            return {
                "schema": GAP_PROOF_SCHEMA,
                "status": "BLOCKED_GO_RESPONSIVE_TEAM_COMMANDS_ABSENT",
                "probe_command": ARM_WAKE_COMMAND,
                "bridge_rejection": absent,
                "required_commands": list(REQUIRED_COMMANDS),
                "dynamic_team_events_entered_go_lifecycle": False,
                "comparison_eligible": False,
                "voting_eligible": False,
                "deployment_eligible": False,
            }
        # A recognized command is expected to reject the probe because no
        # environment has been loaded.  Any other rejection is still direct
        # evidence that the command reached a handler rather than default.
        return {
            "schema": GAP_PROOF_SCHEMA,
            "status": "GO_RESPONSIVE_TEAM_ARM_COMMAND_RECOGNIZED",
            "probe_command": ARM_WAKE_COMMAND,
            "bridge_rejection": message,
            "required_commands": list(REQUIRED_COMMANDS),
            "dynamic_team_events_entered_go_lifecycle": False,
            "comparison_eligible": False,
            "voting_eligible": False,
            "deployment_eligible": False,
        }
    return {
        "schema": GAP_PROOF_SCHEMA,
        "status": "INVALID_PROTOCOL_PROBE_ACCEPTED_WITHOUT_ENVIRONMENT",
        "probe_command": ARM_WAKE_COMMAND,
        "required_commands": list(REQUIRED_COMMANDS),
        "dynamic_team_events_entered_go_lifecycle": False,
        "comparison_eligible": False,
        "voting_eligible": False,
        "deployment_eligible": False,
    }


def _substream_seed(seed: int, actor_guid: str, sequence: int, phase: str) -> int:
    # Per-event substreams keep a retarget draw in one candidate branch from
    # shifting the next teammate mark/delay draw in its matched branch.
    payload = f"{seed}\0{actor_guid}\0{sequence}\0{phase}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def _model_actor_identity(runtime: DynamicTeamRuntimeV1, actor_guid: str) -> JSONMap:
    """Expose only the three actor fields used by the learned model."""

    metadata = runtime.actors[actor_guid].metadata
    return {
        "player_guid": _text(metadata.get("player_guid"), "actor player_guid"),
        "class": _text(metadata.get("class"), "actor class"),
        "spec_key": _text(metadata.get("spec_key"), "actor spec_key"),
    }


def _resolve_eligible_target(
    runtime: DynamicTeamRuntimeV1,
    *,
    actor_guid: str,
    target_mode: str,
    eligible_target_guids: Sequence[str],
    rng: random.Random,
) -> str | None:
    eligible = sorted(set(eligible_target_guids))
    if not eligible or target_mode in {"NO_TARGET", "NON_HOSTILE_OR_UNKNOWN"}:
        return None
    current = runtime.actors[actor_guid].current_target_guid
    if target_mode == "STAY_ALIVE" and current in eligible:
        return current
    alternatives = [guid for guid in eligible if guid != current]
    if target_mode == "SWITCH_ALIVE" and alternatives:
        return alternatives[rng.randrange(len(alternatives))]
    if current in eligible:
        return current
    return eligible[rng.randrange(len(eligible))]


class ResponsiveTeamBridgeAdapterV1:
    """Drive a learned teammate model against the implemented two-stage wire API."""

    def __init__(
        self,
        *,
        bridge: Any,
        runtime: DynamicTeamRuntimeV1,
        loaded_model: LoadedResponsiveTeammateModelV1,
        candidate_actor_guid: str,
        target_guid_by_index: Sequence[str],
        branch: CausalBranchBindingV1,
        wake_horizon_exclusive_ms: int | None = None,
        reference_armor_by_target_guid: Mapping[str, int | float] | None = None,
    ) -> None:
        if not isinstance(loaded_model, LoadedResponsiveTeammateModelV1):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "adapter requires one LoadedResponsiveTeammateModelV1 binding"
            )
        model = loaded_model.model
        model_provenance = loaded_model.provenance
        if getattr(model, "variant_id", None) != model_provenance.variant_id:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate model variant changed after validation"
            )
        if (
            getattr(model, "model_content_sha256", None)
            != model_provenance.model_content_sha256
        ):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "loaded teammate model content identity changed after validation"
            )
        if branch.model_provenance_sha256 != model_provenance.content_sha256:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "branch is not bound to the supplied teammate model provenance"
            )
        candidate = _text(candidate_actor_guid, "candidate_actor_guid")
        if candidate not in runtime.actors:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "candidate actor is absent from DynamicTeamRuntimeV1"
            )
        targets = tuple(_text(value, "target guid") for value in target_guid_by_index)
        if len(set(targets)) != len(targets) or set(targets) != set(runtime.health):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "target index registry differs from DynamicTeamRuntimeV1"
            )
        self.bridge = bridge
        self.runtime = runtime
        self.loaded_model = loaded_model
        self.model = model
        self.candidate_actor_guid = candidate
        self.target_guid_by_index = targets
        self.target_index_by_guid = {
            guid: index for index, guid in enumerate(self.target_guid_by_index)
        }
        self.model_provenance = model_provenance
        self.branch = branch
        self.wake_horizon_exclusive_ms = (
            _integer(
                wake_horizon_exclusive_ms,
                "wake_horizon_exclusive_ms",
                minimum=1,
            )
            if wake_horizon_exclusive_ms is not None
            else None
        )
        self._route_successor_horizon_exclusive_ms: int | None = None
        self.background_cursor = 0
        self.candidate_cursor = 0
        self.team_response_cursor = 0
        self._sequence_by_actor = {guid: 0 for guid in runtime.actors if guid != candidate}
        self._deadline_by_actor: dict[str, JSONMap] = {}
        self._horizon_discard_by_actor: dict[str, JSONMap] = {}
        self._armed_by_actor: dict[str, JSONMap] = {}
        self._active_actor: str | None = None
        self._actor_lifecycle_transition_receipts: list[JSONMap] = []
        # Freeze the declared native baseline, not the first wake's armor,
        # which the candidate may already have changed before it emits.
        self._damage_reference_armor_by_guid: dict[str, float] = {}
        self._damage_reference_source = "CONTROLLED_NATIVE_TIME_ZERO_ARMOR"
        if reference_armor_by_target_guid is not None:
            self._damage_reference_source = "EXPLICIT_CONTROLLED_REFERENCE_ARMOR"
            for guid, armor in reference_armor_by_target_guid.items():
                if guid not in self.target_index_by_guid:
                    raise ResponsiveTeamBridgeAdapterV1Error("reference armor target is outside registry")
                self._damage_reference_armor_by_guid[guid] = _number(armor, "reference armor")
        else:
            binding = getattr(bridge, "_dynamic_binding", None)
            if binding is not None:
                for event in binding[2].effective_armor_events:
                    if event.time_ms == 0:
                        guid = self.target_guid_by_index[event.target_index]
                        self._damage_reference_armor_by_guid[guid] = float(event.effective_armor)
        self._damage_response_counts: Counter[str] = Counter()
        self._damage_response_examples: list[JSONMap] = []
        self._nonunit_native_damage_count = 0
        self._zero_damage_candidate_go_count = 0
        lifecycle = self.runtime.actor_lifecycle
        if lifecycle is not None and any(
            candidate not in phase.actor_guids for phase in lifecycle.wave_phases
        ):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "candidate actor must be active in every route actor phase"
            )

    def damage_response_diagnostic_v1(self) -> JSONMap:
        """Compact accepted-event evidence; no future donor event or HP input."""
        return {
            "status_counts": dict(self._damage_response_counts),
            "reference_source": self._damage_reference_source,
            "reference_armor_by_target_guid": dict(self._damage_reference_armor_by_guid),
            "nonunit_scale_examples": deepcopy(self._damage_response_examples),
            "nonunit_scale_native_damage_count": self._nonunit_native_damage_count,
            "zero_damage_candidate_go_count": self._zero_damage_candidate_go_count,
            "observed_fit_armor_claimed": False,
        }

    def _active_teammate_actor_guids(self) -> tuple[str, ...]:
        return tuple(
            guid
            for guid in self.runtime.active_actor_guids()
            if guid != self.candidate_actor_guid
        )

    def actor_lifecycle_audit_snapshot(self) -> JSONMap:
        """Expose phase-local scheduling and detect union-roster leakage."""

        runtime = self.runtime.actor_lifecycle_snapshot()
        active_teammates = self._active_teammate_actor_guids()
        scheduled = tuple(sorted(self._deadline_by_actor))
        discarded_at_horizon = tuple(sorted(self._horizon_discard_by_actor))
        inactive_scheduled = tuple(
            sorted(set(scheduled) - set(active_teammates))
        )
        inactive_horizon_discard = tuple(
            sorted(set(discarded_at_horizon) - set(active_teammates))
        )
        armed = tuple(sorted(self._armed_by_actor))
        inactive_armed = tuple(sorted(set(armed) - set(active_teammates)))
        return {
            "schema": f"{ADAPTER_SCHEMA}/actor_lifecycle_audit",
            "runtime": runtime,
            "candidate_actor_guid": self.candidate_actor_guid,
            "active_teammate_actor_count": len(active_teammates),
            "active_teammate_actor_guids": list(active_teammates),
            "planned_deadline_actor_count": len(scheduled),
            "planned_deadline_actor_guids": list(scheduled),
            "horizon_discard_actor_guids": list(discarded_at_horizon),
            "armed_actor_guids": list(armed),
            "inactive_scheduled_actor_guids": list(inactive_scheduled),
            "inactive_horizon_discard_actor_guids": list(
                inactive_horizon_discard
            ),
            "inactive_armed_actor_guids": list(inactive_armed),
            "union_roster_emission_leakage_detected": bool(
                inactive_scheduled
                or inactive_horizon_discard
                or inactive_armed
            ),
            "transition_receipt_count": len(
                self._actor_lifecycle_transition_receipts
            ),
            "wake_horizon_exclusive_ms": self.wake_horizon_exclusive_ms,
            "route_successor_horizon_exclusive_ms": (
                self._route_successor_horizon_exclusive_ms
            ),
        }

    def _assert_no_union_roster_emission_leakage(self) -> None:
        audit = self.actor_lifecycle_audit_snapshot()
        if audit["union_roster_emission_leakage_detected"]:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "inactive union-roster actor retained an emission deadline"
            )

    def actor_lifecycle_transition_receipts(self) -> tuple[JSONMap, ...]:
        return tuple(deepcopy(self._actor_lifecycle_transition_receipts))

    @staticmethod
    def _route_gate_cancellation(gate: Any) -> tuple[str | None, int | None]:
        wake_id = getattr(gate, "canceled_responsive_wake_id", None)
        wake_time = getattr(gate, "canceled_responsive_wake_time_ms", None)
        if (wake_id is None) != (wake_time is None):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "route gate responsive wake cancellation identity is partial"
            )
        if wake_id is not None:
            wake_id = _text(wake_id, "canceled responsive wake_id")
            wake_time = _integer(
                wake_time, "canceled responsive wake time_ms"
            )
        return wake_id, wake_time

    def synchronize_route_actor_lifecycle(
        self, state: Mapping[str, Any]
    ) -> JSONMap:
        """Bind actor emissions to the live typed route death-gate phase.

        The caller must invoke this on every native route state returned by a
        load, advance, or candidate action before scheduling another teammate
        wake.  ``SCHEDULED`` is an empty-roster gap; only ``WAITING`` or an
        applied predecessor gate activates a wave roster.
        """

        if self.runtime.actor_lifecycle is None:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "runtime has no explicit route actor lifecycle"
            )
        if not isinstance(state, Mapping):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "route lifecycle state must be an object"
            )
        route_state_reader = getattr(
            self.bridge, "route_death_gate_state", None
        )
        if not callable(route_state_reader):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "route actor lifecycle requires typed route_death_gate_state"
            )

        # Candidate receipts that caused the predecessor death still belong to
        # the outgoing wave and must enter the causal prefix before its roster
        # is deactivated.
        synchronized_damage = self.sync_authoritative_damage_prefix()
        route_state = route_state_reader(state)
        gates = tuple(getattr(route_state, "gates", ()))
        phases = self.runtime.actor_lifecycle.wave_phases
        if len(gates) != len(phases) - 1:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "route gate count must be exactly actor phase count minus one"
            )
        next_gate_index = _integer(
            getattr(route_state, "next_gate_index", None),
            "route next_gate_index",
        )
        if next_gate_index > len(gates):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "route next_gate_index is outside actor lifecycle"
            )
        now = _integer(state.get("time_ms"), "route state time_ms")
        transition_gate = None
        if next_gate_index == len(gates):
            desired_kind = "WAVE"
            desired_index = len(phases) - 1
            if desired_index > 0:
                transition_gate = gates[desired_index - 1]
        else:
            current_gate = gates[next_gate_index]
            status = _text(getattr(current_gate, "status", None), "route gate status")
            if status == "WAITING_FOR_PREDECESSORS":
                desired_kind = "WAVE"
                desired_index = next_gate_index
            elif status == "SCHEDULED_AFTER_PREDECESSOR_DEATHS":
                desired_kind = "INTER_WAVE_GAP"
                desired_index = next_gate_index
                transition_gate = current_gate
            elif status == "UNLOCK_APPLIED":
                # A typed v6 state normally advances next_gate_index at this
                # point.  Accepting the equivalent row keeps the interface
                # explicit while still requiring the next configured phase.
                desired_kind = "WAVE"
                desired_index = next_gate_index + 1
                transition_gate = current_gate
            else:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "unsupported route death-gate status"
                )
        if desired_index >= len(phases):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "route gate state selects an unknown actor phase"
            )

        before = self.runtime.actor_lifecycle_snapshot()
        changed = (
            before["phase_kind"] != desired_kind
            or before["phase_index"] != desired_index
        )
        canceled_wake_id = None
        canceled_wake_time_ms = None
        prior_wake_horizon_exclusive_ms = self.wake_horizon_exclusive_ms
        successor_horizon_exclusive_ms = None
        if transition_gate is not None:
            raw_successor_horizon = getattr(
                transition_gate, "successor_horizon_at_ms", None
            )
            if raw_successor_horizon is not None:
                successor_horizon_exclusive_ms = _integer(
                    raw_successor_horizon,
                    "route successor_horizon_at_ms",
                    minimum=1,
                )
                if successor_horizon_exclusive_ms < now:
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        "route successor horizon cannot precede the current boundary"
                    )
                if (
                    self._route_successor_horizon_exclusive_ms is not None
                    and self._route_successor_horizon_exclusive_ms
                    != successor_horizon_exclusive_ms
                ):
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        "route successor horizon changed after gate scheduling"
                    )
        discarded_deadlines: list[JSONMap] = []
        discarded_horizon: list[JSONMap] = []
        if changed:
            if transition_gate is not None:
                canceled_wake_id, canceled_wake_time_ms = (
                    self._route_gate_cancellation(transition_gate)
                )
            active = self._active_actor
            leaving_wave = before["phase_kind"] == "WAVE"
            if active is not None and leaving_wave:
                armed = self._armed_by_actor.get(active)
                if armed is None:
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        "adapter active actor lacks an armed wake"
                    )
                if (
                    canceled_wake_id != armed["wake_id"]
                    or canceled_wake_time_ms != armed["time_ms"]
                ):
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        "route gate did not prove cancellation of the armed old-phase wake"
                    )
                response_state = state.get("dynamic_team_response")
                if isinstance(response_state, Mapping) and (
                    response_state.get("pending_wake_id") is not None
                    or response_state.get("pending_wake_time_ms") is not None
                ):
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        "canceled old-phase wake remains pending in native state"
                    )
                if state.get("wake_ready") is not None:
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        "canceled old-phase wake remains ready in native state"
                    )
            elif canceled_wake_id is not None and leaving_wave:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "native route canceled a wake absent from adapter state"
                )
            for actor, row in sorted(self._deadline_by_actor.items()):
                discarded_deadlines.append(
                    {
                        **dict(row),
                        "was_armed": actor == active,
                        "status": "DISCARDED_AT_ROUTE_ACTOR_PHASE_TRANSITION",
                    }
                )
            discarded_horizon = [
                {
                    **dict(row),
                    "status": "DISCARDED_AT_ROUTE_ACTOR_PHASE_TRANSITION",
                }
                for row in sorted(
                    self._horizon_discard_by_actor.values(),
                    key=self._deadline_order_key,
                )
            ]
            self._deadline_by_actor.clear()
            self._horizon_discard_by_actor.clear()
            self._armed_by_actor.clear()
            self._active_actor = None
            if desired_kind == "INTER_WAVE_GAP":
                runtime_transition = self.runtime.enter_actor_gap_after_phase(
                    phase_index=desired_index, time_ms=now
                )
            else:
                runtime_transition = self.runtime.activate_actor_wave_phase(
                    phase_index=desired_index, time_ms=now
                )
        else:
            self.runtime.advance_to(now)
            runtime_transition = {
                "changed": False,
                "before": before,
                "after": self.runtime.actor_lifecycle_snapshot(),
            }
        if successor_horizon_exclusive_ms is not None:
            self._route_successor_horizon_exclusive_ms = (
                successor_horizon_exclusive_ms
            )
            self.wake_horizon_exclusive_ms = successor_horizon_exclusive_ms
        introduced_target_guids: tuple[str, ...] = ()
        if self.runtime.authoritative_target_introduction:
            bridge_registry = self._validate_bridge_target_registry(state)
            introduced_target_guids = self.runtime.synchronize_attackable_targets(
                time_ms=now,
                attackable_target_guids=tuple(
                    self.target_guid_by_index[index]
                    for index in bridge_registry[
                        "attackable_alive_target_indices"
                    ]
                ),
            )
        receipt = {
            "schema": f"{ADAPTER_SCHEMA}/actor_lifecycle_transition",
            "status": (
                "ROUTE_ACTOR_PHASE_TRANSITION_APPLIED"
                if changed
                else "ROUTE_ACTOR_PHASE_UNCHANGED"
            ),
            "native_time_ms": now,
            "route_next_gate_index": next_gate_index,
            "route_gate_status": (
                getattr(transition_gate, "status", None)
                if transition_gate is not None
                else None
            ),
            "canceled_responsive_wake_id": canceled_wake_id,
            "canceled_responsive_wake_time_ms": canceled_wake_time_ms,
            "prior_wake_horizon_exclusive_ms": (
                prior_wake_horizon_exclusive_ms
            ),
            "successor_wake_horizon_exclusive_ms": (
                self._route_successor_horizon_exclusive_ms
            ),
            "discarded_deadlines": discarded_deadlines,
            "discarded_horizon_deadlines": discarded_horizon,
            "authoritative_prefix_damage_receipts": list(synchronized_damage),
            "authoritatively_introduced_target_guids": list(
                introduced_target_guids
            ),
            "runtime_transition": runtime_transition,
            "audit": self.actor_lifecycle_audit_snapshot(),
        }
        self._assert_no_union_roster_emission_leakage()
        if changed:
            self._actor_lifecycle_transition_receipts.append(deepcopy(receipt))
        return receipt

    def _validate_damage_batch(
        self, batch: Any, *, cursor: int, label: str
    ) -> None:
        if batch.environment_generation != self.branch.environment_generation:
            raise ResponsiveTeamBridgeAdapterV1Error(
                f"{label} receipt generation differs from branch"
            )
        if batch.config_digest != self.branch.dynamic_config_sha256:
            raise ResponsiveTeamBridgeAdapterV1Error(
                f"{label} receipt config differs from branch"
            )
        if batch.cursor != cursor or batch.next_cursor != cursor + len(batch.receipts):
            raise ResponsiveTeamBridgeAdapterV1Error(
                f"{label} receipt cursor differs from request"
            )

    def sync_authoritative_damage_prefix(self) -> tuple[JSONMap, ...]:
        """Merge fixed-background and candidate HP receipts in ledger order."""

        background_batch = self.bridge.dynamic_damage_receipts(
            cursor=self.background_cursor
        )
        candidate_batch = self.bridge.dynamic_candidate_damage_receipts(
            cursor=self.candidate_cursor
        )
        self._validate_damage_batch(
            background_batch, cursor=self.background_cursor, label="fixed background"
        )
        self._validate_damage_batch(
            candidate_batch, cursor=self.candidate_cursor, label="candidate"
        )

        rows: list[JSONMap] = []
        for source_rank, (source_kind, receipts) in enumerate(
            (
                ("FIXED_BACKGROUND", background_batch.receipts),
                ("CANDIDATE", candidate_batch.receipts),
            )
        ):
            for source_sequence, receipt in enumerate(receipts):
                target_index = _integer(
                    receipt.target_index, f"{source_kind} target_index"
                )
                if target_index >= len(self.target_guid_by_index):
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        f"{source_kind} receipt target is outside registry"
                    )
                applied = _number(
                    receipt.applied_damage, f"{source_kind} applied_damage"
                )
                status = getattr(receipt, "status", None)
                raw_ordinal = receipt.damage_ordinal
                if raw_ordinal is None:
                    if not (
                        source_kind == "FIXED_BACKGROUND"
                        and applied == 0
                        and status == "CANCELED_TARGET_DEAD"
                    ):
                        raise ResponsiveTeamBridgeAdapterV1Error(
                            f"{source_kind} receipt lacks a damage ledger ordinal"
                        )
                    ordinal = None
                else:
                    ordinal = _integer(
                        raw_ordinal, f"{source_kind} damage_ordinal"
                    )
                if applied > 0 and (ordinal is None or ordinal <= 0):
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        f"{source_kind} applied damage lacks a ledger ordinal"
                    )
                rows.append(
                    {
                        "source_kind": source_kind,
                        "source_rank": source_rank,
                        "source_sequence": source_sequence,
                        "damage_ordinal": ordinal,
                        "status": status,
                        "time_ms": _integer(
                            receipt.time_ms, f"{source_kind} time_ms"
                        ),
                        "target_index": target_index,
                        "applied_damage": applied,
                        "event_id": getattr(receipt, "event_id", None),
                        "spell_id": getattr(
                            getattr(receipt, "action", None), "spell_id", None
                        ),
                        "confirmed_zero_damage_sunder_go": (
                            source_kind == "CANDIDATE" and applied == 0
                            and getattr(getattr(receipt, "action", None), "spell_id", None)
                                in {7386, 7405, 8380, 11596, 11597}
                            and status == "NO_DAMAGE"
                            and getattr(receipt, "outcome", None) == "HIT"
                            and getattr(receipt, "outcome_computed", False) is True
                        ),
                        "mirrored_into_model_prefix": applied > 0,
                    }
                )
        positive_ordinals = [
            row["damage_ordinal"] for row in rows if row["applied_damage"] > 0
        ]
        if len(positive_ordinals) != len(set(positive_ordinals)):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "authoritative damage streams repeat a positive ledger ordinal"
            )
        rows.sort(
            key=lambda row: (
                row["time_ms"],
                row["damage_ordinal"]
                if row["damage_ordinal"] is not None
                and row["damage_ordinal"] > 0
                else 1 << 63,
                row["source_rank"],
                row["source_sequence"],
            )
        )
        tentative = deepcopy(self.runtime)
        for row in rows:
            if row["applied_damage"] <= 0 and not row["confirmed_zero_damage_sunder_go"]:
                continue
            row["mirrored_into_model_prefix"] = True
            target_guid = self.target_guid_by_index[row["target_index"]]
            # A realized native hit is evidence that this exact target already
            # exists. Historical first-activity timestamps cannot redirect its
            # collateral AoE damage onto the actor's current target.
            tentative.advance_to(row["time_ms"])
            introduced = target_guid not in tentative._introduced_target_guids
            if introduced:
                if row["confirmed_zero_damage_sunder_go"]:
                    native_target = next(target for target in
                        self.bridge.state()["dynamic_target_semantics"]["targets"]
                        if target["target_index"] == row["target_index"])
                    if native_target["current_health"] <= 0 or not native_target["attackable"]:
                        raise ResponsiveTeamBridgeAdapterV1Error(
                            "confirmed zero-damage GO cannot introduce a non-live native target")
                tentative._replay._observe_target(target_guid, "HOSTILE_CREATURE", row["time_ms"])
                tentative._introduced_target_guids.add(target_guid)
            row["target_introduced_from_authoritative_receipt"] = introduced
            if row["source_kind"] == "FIXED_BACKGROUND":
                transition = _apply_unattributed_damage(
                    tentative,
                    time_ms=row["time_ms"],
                    target_guid=target_guid,
                    applied_damage=row["applied_damage"],
                    source_name=row["event_id"] or "fixed-background-damage",
                )
            else:
                transition = tentative.apply_event(
                    time_ms=row["time_ms"],
                    actor_guid=self.candidate_actor_guid,
                    event_type="GO" if row["confirmed_zero_damage_sunder_go"] else "DMG",
                    spell_id=row["spell_id"],
                    spell_name="candidate-confirmed-sunder" if row["confirmed_zero_damage_sunder_go"] else "candidate-bridge-damage",
                    attribution_kind="DIRECT_FRIENDLY_PLAYER",
                    exact_source_guid=self.candidate_actor_guid,
                    target_mode="STAY_ALIVE",
                    observed_damage=row["applied_damage"],
                    requested_damage=row["applied_damage"],
                    rng=random.Random(0),
                    actor_role="CANDIDATE_REALIZED_PREFIX",
                    explicit_target_guid=target_guid,
                )
                if transition["target_guid"] != target_guid:
                    raise ResponsiveTeamBridgeAdapterV1Error(
                        "authoritative candidate receipt target differs from runtime mirror")
            _require_health_match(
                transition["applied_damage"] == row["applied_damage"],
                "authoritative damage health transition differs from runtime mirror",
            )
            row["runtime_transition"] = transition
        self.runtime = tentative
        self._zero_damage_candidate_go_count += sum(
            row["confirmed_zero_damage_sunder_go"] and row["mirrored_into_model_prefix"]
            for row in rows)
        self.background_cursor = background_batch.next_cursor
        self.candidate_cursor = candidate_batch.next_cursor
        for row in rows:
            row.pop("source_rank", None)
            row.pop("source_sequence", None)
        return tuple(rows)

    def _sample_actor_deadline(self, actor_guid: str) -> JSONMap | None:
        actor = _text(actor_guid, "teammate actor_guid")
        if actor not in self._sequence_by_actor:
            raise ResponsiveTeamBridgeAdapterV1Error("unknown teammate actor")
        if actor not in self._active_teammate_actor_guids():
            raise ResponsiveTeamBridgeAdapterV1Error(
                "inactive route teammate cannot receive an emission deadline"
            )
        if actor in self._horizon_discard_by_actor:
            return None
        if actor in self._deadline_by_actor:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "teammate actor already has a planned deadline"
            )
        if not self.runtime.remaining_target_guids():
            raise ResponsiveTeamBridgeAdapterV1Error(
                "cannot plan a teammate event after the team kill clock"
            )
        sequence = self._sequence_by_actor[actor]
        actor_identity = _model_actor_identity(self.runtime, actor)
        sampled = self.model.sample_delay(
            actor=actor_identity,
            timing_state=self.runtime.snapshot_for_actor(actor),
            rng=random.Random(
                _substream_seed(self.branch.teammate_seed, actor, sequence, "delay")
            ),
        )
        delay_ms = _integer(sampled.get("delay_ms"), "sampled delay")
        lifecycle = self.runtime.actor_lifecycle_snapshot()
        phase_suffix = (
            f"-p{lifecycle['transition_count']}"
            if lifecycle["explicit_route_lifecycle"]
            else ""
        )
        wake_id = (
            f"wake-{self.branch.content_sha256}-{actor}-{sequence}{phase_suffix}"
        )
        wake = {
            "schema": WAKE_SCHEMA,
            "model_content_sha256": self.model_provenance.model_content_sha256,
            "wake_id": wake_id,
            "time_ms": self.runtime.time_ms + delay_ms,
        }
        delay_sample = {
            "delay_ms": delay_ms,
            "delay_bucket": _integer(
                sampled.get("delay_bucket"), "sampled delay bucket"
            ),
            "context_level": _text(
                sampled.get("context_level"), "delay context level"
            ),
            "support": _integer(sampled.get("support"), "delay support", minimum=1),
        }
        deadline = {
            "actor_guid": actor,
            "event_sequence": sequence,
            "time_ms": wake["time_ms"],
            "wake_id": wake_id,
            "delay_sample": delay_sample,
            "actor_phase_kind": lifecycle["phase_kind"],
            "actor_phase_index": lifecycle["phase_index"],
            "actor_wave_id": lifecycle["wave_id"],
            "actor_phase_transition_count": lifecycle["transition_count"],
        }
        horizon = self.wake_horizon_exclusive_ms
        if horizon is not None and wake["time_ms"] >= horizon:
            discarded = {
                **deadline,
                "status": "DISCARDED_AT_OR_AFTER_EXCLUSIVE_WAKE_HORIZON",
                "wake_horizon_exclusive_ms": horizon,
                "boundary_semantics": "wake_time_ms < wake_horizon_exclusive_ms",
                "go_arm_dynamic_team_wake_called": False,
            }
            self._horizon_discard_by_actor[actor] = discarded
            return None
        self._deadline_by_actor[actor] = deadline
        return dict(deadline)

    def horizon_discard_evidence(self) -> tuple[JSONMap, ...]:
        """Return sampled absolute deadlines forbidden by Go's ``[now,horizon)`` bound."""

        return tuple(
            dict(row)
            for row in sorted(
                self._horizon_discard_by_actor.values(),
                key=self._deadline_order_key,
            )
        )

    def plan_all_actor_deadlines(self) -> tuple[JSONMap, ...]:
        """Fill missing per-actor clocks without resampling retained deadlines."""

        if self._active_actor is not None:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "cannot initialize actor deadlines while a wake is active"
            )
        self.sync_authoritative_damage_prefix()
        if not self.runtime.remaining_target_guids():
            return ()
        for actor in self._active_teammate_actor_guids():
            if (
                actor not in self._deadline_by_actor
                and actor not in self._horizon_discard_by_actor
            ):
                self._sample_actor_deadline(actor)
        self._assert_no_union_roster_emission_leakage()
        return tuple(
            dict(row)
            for row in sorted(
                self._deadline_by_actor.values(),
                key=self._deadline_order_key,
            )
        )

    @staticmethod
    def _deadline_order_key(row: Mapping[str, Any]) -> tuple[int, str, int]:
        return (
            int(row["time_ms"]),
            str(row["actor_guid"]),
            int(row["event_sequence"]),
        )

    def _arm_planned_actor(self, actor: str) -> JSONMap:
        if self._active_actor is not None:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "the bridge already has an active responsive wake"
            )
        deadline = self._deadline_by_actor.get(actor)
        if deadline is None:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "teammate actor has no planned deadline"
            )
        wake = {
            "schema": WAKE_SCHEMA,
            "model_content_sha256": self.model_provenance.model_content_sha256,
            "wake_id": deadline["wake_id"],
            "time_ms": deadline["time_ms"],
        }
        response = self.bridge._request(ARM_WAKE_COMMAND, responsive=wake)
        receipt = _mapping(response.get("responsive_team_wake"), "wake receipt")
        expected = {
            "schema": WAKE_SCHEMA,
            "model_content_sha256": self.model_provenance.model_content_sha256,
            "wake_id": wake["wake_id"],
            "time_ms": wake["time_ms"],
            "status": "ARMED",
        }
        if dict(receipt) != expected:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "responsive teammate wake receipt differs from request binding"
            )
        self._armed_by_actor[actor] = {
            **expected,
            "actor_guid": actor,
            "event_sequence": deadline["event_sequence"],
            "delay_sample": deadline["delay_sample"],
            "actor_phase_kind": deadline["actor_phase_kind"],
            "actor_phase_index": deadline["actor_phase_index"],
            "actor_wave_id": deadline["actor_wave_id"],
            "actor_phase_transition_count": deadline[
                "actor_phase_transition_count"
            ],
        }
        self._active_actor = actor
        self._assert_no_union_roster_emission_leakage()
        return dict(self._armed_by_actor[actor])

    def arm_next(self, actor_guid: str) -> JSONMap | None:
        """Compatibility entry point for a single explicitly selected actor."""

        if self._deadline_by_actor:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "explicit actor arming cannot bypass existing global deadlines"
            )
        self.sync_authoritative_damage_prefix()
        deadline = self._sample_actor_deadline(actor_guid)
        if deadline is None:
            return None
        return self._arm_planned_actor(str(deadline["actor_guid"]))

    def arm_global_next(self) -> JSONMap | None:
        """Arm the earliest retained absolute deadline across all actors."""

        if self._active_actor is not None:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "the bridge already has an active responsive wake"
            )
        if not self._deadline_by_actor:
            self.plan_all_actor_deadlines()
        if not self._deadline_by_actor:
            return None
        selected = min(
            self._deadline_by_actor.values(), key=self._deadline_order_key
        )
        return self._arm_planned_actor(str(selected["actor_guid"]))

    def emit_ready(self, actor_guid: str) -> JSONMap:
        """Sample at the due wake and apply the event through the Go lifecycle."""

        actor = _text(actor_guid, "teammate actor_guid")
        if actor != self._active_actor:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "requested actor is not the globally armed teammate"
            )
        armed = self._armed_by_actor.get(actor)
        if armed is None:
            raise ResponsiveTeamBridgeAdapterV1Error("teammate actor has no armed wake")
        synchronized_damage = self.sync_authoritative_damage_prefix()
        state = self.bridge.state()
        lifecycle_sync = None
        if self.runtime.actor_lifecycle is not None:
            lifecycle_sync = self.synchronize_route_actor_lifecycle(state)
            if actor != self._active_actor:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "ready actor wake was discarded by a route phase transition"
                )
        wake_state = _mapping(state.get("wake_ready"), "live wake state")
        expected_wake = {
            "schema": WAKE_SCHEMA,
            "model_content_sha256": self.model_provenance.model_content_sha256,
            "wake_id": armed["wake_id"],
            "time_ms": armed["time_ms"],
        }
        if dict(wake_state) != expected_wake or state.get("time_ms") != armed["time_ms"]:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "simulator did not pause at the bound responsive teammate wake"
            )
        bridge_registry = self._validate_bridge_target_registry(state)

        sequence = armed["event_sequence"]
        tentative = deepcopy(self.runtime)
        if tentative.authoritative_target_introduction:
            tentative.synchronize_attackable_targets(
                time_ms=armed["time_ms"],
                attackable_target_guids=tuple(
                    self.target_guid_by_index[index]
                    for index in bridge_registry[
                        "attackable_alive_target_indices"
                    ]
                ),
            )
        else:
            tentative.advance_to(armed["time_ms"])
        model_input = tentative.snapshot_for_actor(actor)
        model_actor_identity = _model_actor_identity(tentative, actor)
        sample_emission = getattr(
            self.model, "sample_actionable_emission", self.model.sample_emission
        )
        sampled = sample_emission(
            actor=model_actor_identity,
            emission_state=model_input,
            rng=random.Random(
                _substream_seed(self.branch.teammate_seed, actor, sequence, "emission")
            ),
        )
        event_type = _text(sampled.get("event_type"), "sampled event_type")
        if event_type not in _EVENT_TYPES:
            raise ResponsiveTeamBridgeAdapterV1Error("sampled event_type is unsupported")
        observed_damage = _number(sampled.get("sampled_damage"), "sampled damage")
        if event_type != "DMG" and observed_damage != 0:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "sampled non-DMG event requires zero damage"
            )
        target_mode = _text(sampled.get("target_mode"), "sampled target_mode")
        non_hostile_observation = target_mode in {
            "NO_TARGET",
            "NON_HOSTILE_OR_UNKNOWN",
        }
        if target_mode in {
            "DEAD_TARGET_OBSERVED_DIAGNOSTIC",
            "UNSEEN_HOSTILE_CURRENT_LABEL",
        }:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "diagnostic sampled target mode is not actionable and cannot be "
                "mapped to a live target: "
                f"actor={actor}, time_ms={armed['time_ms']}, "
                f"event_sequence={sequence}, target_mode={target_mode}"
            )
        if target_mode not in {
            "NO_TARGET",
            "NON_HOSTILE_OR_UNKNOWN",
            "STAY_ALIVE",
            "SWITCH_ALIVE",
        }:
            raise ResponsiveTeamBridgeAdapterV1Error(
                f"sampled target_mode is unsupported: {target_mode}"
            )
        requested_damage = 0.0 if non_hostile_observation else observed_damage
        eligible_target_guids = [
            self.target_guid_by_index[index]
            for index in bridge_registry["attackable_alive_target_indices"]
        ]
        target_rng = random.Random(
            _substream_seed(self.branch.teammate_seed, actor, sequence, "target")
        )
        target_choice = None
        current_target = tentative.actors[actor].current_target_guid
        # A direct 6603 white swing also reveals/sets focus when no directed
        # START exists. Other damage (including AoE secondary hits) never
        # enters the intent head or changes the player's focus.
        attribution_kind = sampled.get("attribution_kind")
        intent_kind = (
            "START"
            if event_type == "START"
            and attribution_kind == "DIRECT_FRIENDLY_PLAYER"
            else "WHITE6603"
            if event_type == "DMG"
            and sampled.get("spell_id") == 6603
            and attribution_kind == "DIRECT_FRIENDLY_PLAYER"
            else None
        )
        if intent_kind is not None and not (
            target_mode == "STAY_ALIVE" and current_target in eligible_target_guids
        ):
            sample_target = getattr(self.model, "sample_target_choice", None)
            if callable(sample_target):
                target_choice = sample_target(
                    actor=model_actor_identity,
                    emission_state=model_input,
                    target_mode=target_mode,
                    intent_kind=intent_kind,
                    eligible_target_guids=eligible_target_guids,
                    current_target_guid=current_target,
                    rng=target_rng,
                )
        selected_target_guid = (
            target_choice.get("target_guid")
            if isinstance(target_choice, Mapping)
            else None
        )
        if selected_target_guid is not None and selected_target_guid not in eligible_target_guids:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "learned target choice is outside the attackable live registry"
            )
        if selected_target_guid is None:
            selected_target_guid = _resolve_eligible_target(
                tentative,
                actor_guid=actor,
                target_mode=target_mode,
                eligible_target_guids=eligible_target_guids,
                rng=target_rng,
            )
        if event_type == "DMG" and non_hostile_observation and observed_damage > 0:
            expected_status = "OBSERVED_NON_HOSTILE_DAMAGE"
        elif event_type == "DMG" and requested_damage > 0:
            expected_status = "APPLIED"
        else:
            expected_status = "OBSERVED_NO_DAMAGE"
        target_selection_basis = (
            f"LEARNED_DIRECT_{intent_kind}_PREFIX_TARGET_CHOICE"
            if isinstance(target_choice, Mapping)
            and target_choice.get("target_guid") is not None
            else "CURRENT_FOCUS_DIRECT_WHITE6603"
            if intent_kind == "WHITE6603"
            and target_mode == "STAY_ALIVE"
            and current_target in eligible_target_guids
            else "ATTACKABLE_ALIVE_REGISTRY_WHITE6603_NO_CHOICE_SUPPORT"
            if intent_kind == "WHITE6603"
            else "ATTACKABLE_ALIVE_REGISTRY_UNCALIBRATED_DAMAGE_TARGET"
            if event_type in {"DMG", "GO", "FAIL", "HEAL"}
            else "ATTACKABLE_ALIVE_REGISTRY_NO_CHOICE_SUPPORT"
        )
        if (
            event_type == "DMG"
            and requested_damage > 0
            and selected_target_guid is None
            and not bridge_registry["attackable_alive_target_indices"]
            and bridge_registry["alive_target_indices"]
            and target_mode not in {"NO_TARGET", "NON_HOSTILE_OR_UNKNOWN"}
        ):
            # The proposal is due while every living target is temporarily
            # unattackable.  This target mode still carries hostile-target
            # intent, so choose a stable living witness and let the
            # authoritative lifecycle cancel it.
            # This proposal is not inserted into the learned event prefix.
            selected_target_guid = _resolve_eligible_target(
                tentative,
                actor_guid=actor,
                target_mode=target_mode,
                eligible_target_guids=[
                    self.target_guid_by_index[index]
                    for index in bridge_registry["alive_target_indices"]
                ],
                rng=random.Random(
                    _substream_seed(
                        self.branch.teammate_seed, actor, sequence, "target"
                    )
                ),
            )
            expected_status = "CANCELED_TARGET_UNATTACKABLE"
            target_selection_basis = "UNATTACKABLE_ALIVE_CANCEL_WITNESS"
        if event_type == "DMG" and selected_target_guid is None:
            if requested_damage > 0:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "positive sampled teammate damage requires a target: "
                    f"actor={actor}, time_ms={armed['time_ms']}, "
                    f"event_sequence={sequence}, target_mode={target_mode}, "
                    f"spell_id={sampled.get('spell_id')}, "
                    f"spell_name={sampled.get('spell_name')!r}, "
                    f"sampled_damage={observed_damage}, "
                    f"damage_bucket={sampled.get('damage_bucket')}, "
                    f"context_level={sampled.get('context_level')}, "
                    f"context={sampled.get('context')!r}"
                )
            if non_hostile_observation and observed_damage > 0:
                target_selection_basis = "MODEL_EXPLICIT_OBSERVED_NON_HOSTILE_DAMAGE"
            elif non_hostile_observation:
                target_selection_basis = "MODEL_EXPLICIT_UNTARGETED_ZERO_DAMAGE"
            else:
                target_selection_basis = "NO_ATTACKABLE_TARGET_UNTARGETED_ZERO_DAMAGE"
        actor_level = tentative.actors[actor].metadata.get("level")
        actor_level_source = "CURRENT_ACTOR_METADATA"
        if actor_level is None:
            actor_level, actor_level_source = 60, "DEVELOPMENT_LEVEL_60_ASSUMPTION"
        damage_response = teammate_physical_damage_response_v1(
            sampled,
            current_armor=bridge_registry["effective_armor_by_guid"].get(selected_target_guid),
            reference_armor=self._damage_reference_armor_by_guid.get(selected_target_guid),
            reference_source=self._damage_reference_source,
            attacker_level=actor_level, attacker_level_source=actor_level_source,
        )
        if event_type == "DMG" and selected_target_guid is not None and not non_hostile_observation:
            # The v2 transport's observed_damage is the branch emission, not
            # an immutable historical label. Retain the untouched empirical
            # sample in sampled_emission and damage_response below.
            observed_damage = damage_response["branch_scaled_damage"]
            requested_damage = observed_damage
        if expected_status == "CANCELED_TARGET_UNATTACKABLE":
            transition = {
                "time_ms": armed["time_ms"],
                "actor_guid": actor,
                "actor_role": "TEAMMATE_RESPONSE_MODEL_CANCELED_PROPOSAL",
                "event_type": event_type,
                "target_guid": selected_target_guid,
                "observed_damage": observed_damage,
                "requested_damage": requested_damage,
                "applied_damage": 0.0,
                "overkill_damage": requested_damage,
                "killed": False,
                "retargets": [],
                "all_targets_dead": tentative.kill_clock_ms is not None,
                "kill_clock_ms": tentative.kill_clock_ms,
                "observed_in_model_prefix": False,
                "cancellation_status": expected_status,
            }
        else:
            transition = tentative.apply_event(
                time_ms=armed["time_ms"],
                actor_guid=actor,
                event_type=event_type,
                spell_id=sampled.get("spell_id"),
                spell_name=sampled.get("spell_name"),
                attribution_kind=_text(
                    sampled.get("attribution_kind"), "sampled attribution_kind"
                ),
                exact_source_guid=sampled.get("exact_source_guid"),
                target_mode=(
                    target_mode if selected_target_guid is not None else "NO_TARGET"
                ),
                observed_damage=observed_damage,
                requested_damage=requested_damage,
                rng=random.Random(0),
                actor_role="TEAMMATE_RESPONSE_MODEL",
                explicit_target_guid=selected_target_guid,
            )
            transition["observed_in_model_prefix"] = True
        target_guid = transition["target_guid"]
        if target_guid != selected_target_guid:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "runtime target differs from authoritative eligible selection"
            )
        target_index = (
            self.target_index_by_guid[target_guid] if target_guid is not None else None
        )
        event_id = f"event-{self.branch.content_sha256}-{actor}-{sequence}"
        event = {
            "schema": EVENT_SCHEMA,
            "model_content_sha256": self.model_provenance.model_content_sha256,
            "wake_id": armed["wake_id"],
            "event_id": event_id,
            "actor_guid": actor,
            "event_type": event_type,
            "target_index": target_index,
            "observed_damage": observed_damage,
            "requested_damage": requested_damage,
        }
        response = self.bridge._request(EMIT_EVENT_COMMAND, responsive=event)
        receipt = _mapping(response.get("responsive_team_event"), "team event receipt")
        self._validate_event_receipt(
            receipt, event, transition, expected_status=expected_status
        )
        stream_receipt = self._read_just_emitted_receipt()
        if dict(stream_receipt) != dict(receipt):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "immediate and cursor-stream teammate receipts differ"
            )
        self.runtime = tentative
        damage_response.update(native_status=receipt["status"],
                               native_applied_damage=receipt["applied_damage"])
        self._damage_response_counts[damage_response["status"]] += 1
        if damage_response["scale"] != 1.0 and receipt["applied_damage"] > 0:
            self._nonunit_native_damage_count += 1
        if damage_response["scale"] != 1.0 and len(self._damage_response_examples) < 8:
            self._damage_response_examples.append({"time_ms": armed["time_ms"],
                "actor_guid": actor, "target_guid": selected_target_guid, **damage_response})
        self._sequence_by_actor[actor] += 1
        del self._armed_by_actor[actor]
        del self._deadline_by_actor[actor]
        self._active_actor = None
        return {
            "schema": ADAPTER_SCHEMA,
            "status": "RESPONSIVE_TEAM_EVENT_ACCEPTED_BY_BRIDGE_CONTRACT",
            "branch_binding": self.branch.to_wire(),
            "branch_binding_sha256": self.branch.content_sha256,
            "model_provenance": self.model_provenance.to_wire(),
            "model_provenance_sha256": self.model_provenance.content_sha256,
            "model_input_live_prefix": model_input,
            "model_actor_identity": model_actor_identity,
            "actor_lifecycle_sync": lifecycle_sync,
            "actor_lifecycle_audit": self.actor_lifecycle_audit_snapshot(),
            "authoritative_prefix_damage_receipts": list(synchronized_damage),
            "sampled_emission": dict(sampled),
            "damage_response": damage_response,
            "wire_event": event,
            "wire_receipt": dict(receipt),
            "cursor_stream_receipt": dict(stream_receipt),
            "local_runtime_transition": transition,
            "target_selection_basis": target_selection_basis,
            "target_choice_head": dict(target_choice) if target_choice else None,
            "bridge_alive_target_indices_before_emission": list(
                bridge_registry["alive_target_indices"]
            ),
            "bridge_attackable_alive_target_indices_before_emission": list(
                bridge_registry["attackable_alive_target_indices"]
            ),
            "scheduler_order_key": [
                transition["time_ms"],
                actor,
                sequence,
            ],
            "candidate_policy_identity_visible_to_model": False,
            "future_candidate_suffix_visible_to_model": False,
            "realized_candidate_prefix_effects_visible_to_model": True,
            "development_only": True,
            "comparison_eligible": False,
            "voting_eligible": False,
            "deployment_eligible": False,
        }

    def emit_global_ready_and_rearm(self) -> JSONMap:
        """Emit the globally due event, retain other clocks, then arm the next."""

        actor = self._active_actor
        if actor is None:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "no global responsive wake is active"
            )
        emitted = self.emit_ready(actor)
        lifecycle_sync = None
        if self.runtime.actor_lifecycle is not None:
            lifecycle_sync = self.synchronize_route_actor_lifecycle(
                self.bridge.state()
            )
        next_wake = None
        discarded_after_kill_clock: list[JSONMap] = []
        status = "EMITTED_TEAM_KILL_CLOCK_COMPLETE"
        if self.runtime.remaining_target_guids():
            if actor in self._active_teammate_actor_guids():
                self._sample_actor_deadline(actor)
            next_wake = self.arm_global_next()
            status = (
                "EMITTED_AND_NEXT_GLOBAL_WAKE_ARMED"
                if next_wake is not None
                else "EMITTED_ROUTE_INTER_WAVE_GAP"
                if self.runtime.actor_lifecycle is not None
                and not self._active_teammate_actor_guids()
                else "EMITTED_NO_NEXT_WAKE_BEFORE_EXCLUSIVE_HORIZON"
            )
        else:
            discarded_after_kill_clock = [
                dict(row)
                for row in sorted(
                    self._deadline_by_actor.values(),
                    key=self._deadline_order_key,
                )
            ]
            self._deadline_by_actor.clear()
        return {
            "schema": f"{ADAPTER_SCHEMA}/scheduled_step",
            "status": status,
            "emitted": emitted,
            "next_wake": next_wake,
            "retained_actor_deadline_count": len(self._deadline_by_actor),
            "discarded_deadlines_after_team_kill_clock": discarded_after_kill_clock,
            "discarded_deadlines_at_or_after_horizon": list(
                self.horizon_discard_evidence()
            ),
            "actor_lifecycle_sync": lifecycle_sync,
            "actor_lifecycle_audit": self.actor_lifecycle_audit_snapshot(),
        }

    def _validate_bridge_target_registry(self, state: Mapping[str, Any]) -> JSONMap:
        """Bind target sampling to authoritative HP and attackability state."""

        background = _mapping(
            state.get("dynamic_team_background"),
            "live dynamic team background state",
        )
        rows = background.get("targets")
        if not isinstance(rows, list) or len(rows) != len(self.target_guid_by_index):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "bridge live target registry differs from adapter registry"
            )
        alive: list[int] = []
        health_by_index: dict[int, float] = {}
        seen: set[int] = set()
        for position, value in enumerate(rows):
            row = _mapping(value, f"bridge target registry row {position}")
            target_index = _integer(
                row.get("target_index"),
                f"bridge target registry row {position} target_index",
            )
            if target_index >= len(self.target_guid_by_index) or target_index in seen:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "bridge live target registry has duplicate or out-of-range index"
                )
            seen.add(target_index)
            current_health = _number(
                row.get("current_health"),
                f"bridge target registry row {position} current_health",
            )
            dead = row.get("dead")
            _require_health_match(
                dead is (current_health <= 0),
                "bridge target dead flag differs from current health",
            )
            target_guid = self.target_guid_by_index[target_index]
            _require_health_match(
                current_health == float(self.runtime.health[target_guid]),
                "bridge authoritative health differs from synchronized model prefix",
            )
            if not dead:
                alive.append(target_index)
            health_by_index[target_index] = current_health
        if seen != set(range(len(self.target_guid_by_index))):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "bridge live target registry is incomplete"
            )
        semantics = _mapping(
            state.get("dynamic_target_semantics"),
            "live dynamic target semantics state",
        )
        semantic_rows = semantics.get("targets")
        if not isinstance(semantic_rows, list) or len(semantic_rows) != len(
            self.target_guid_by_index
        ):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "bridge attackability registry differs from adapter registry"
            )
        attackable_alive: list[int] = []
        effective_armor_by_guid: dict[str, float] = {}
        semantic_seen: set[int] = set()
        for position, value in enumerate(semantic_rows):
            row = _mapping(value, f"bridge target semantics row {position}")
            target_index = _integer(
                row.get("target_index"),
                f"bridge target semantics row {position} target_index",
            )
            if (
                target_index >= len(self.target_guid_by_index)
                or target_index in semantic_seen
            ):
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "bridge attackability registry has duplicate or out-of-range index"
                )
            semantic_seen.add(target_index)
            current_health = _number(
                row.get("current_health"),
                f"bridge target semantics row {position} current_health",
            )
            dead = row.get("dead")
            attackable = row.get("attackable")
            _require_health_match(
                current_health == health_by_index.get(target_index) and dead is (current_health <= 0),
                "bridge HP and attackability registries disagree",
            )
            if not isinstance(attackable, bool):
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "bridge HP and attackability registries disagree"
                )
            if attackable and not dead:
                attackable_alive.append(target_index)
            if "effective_armor" in row:
                effective_armor_by_guid[self.target_guid_by_index[target_index]] = _number(
                    row["effective_armor"], "current native effective armor")
        if semantic_seen != set(range(len(self.target_guid_by_index))):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "bridge attackability registry is incomplete"
            )
        return {
            "alive_target_indices": tuple(sorted(alive)),
            "attackable_alive_target_indices": tuple(sorted(attackable_alive)),
            "effective_armor_by_guid": effective_armor_by_guid,
        }

    def _read_just_emitted_receipt(self) -> Mapping[str, Any]:
        response = self.bridge._request(
            EVENT_RECEIPTS_COMMAND, cursor=self.team_response_cursor
        )
        batch = _mapping(
            response.get("dynamic_team_response_receipts"),
            "dynamic team response receipt batch",
        )
        required = {
            "schema",
            "model_content_sha256",
            "environment_generation",
            "cursor",
            "next_cursor",
            "receipts",
        }
        if set(batch) != required:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "dynamic team response receipt batch field set differs"
            )
        receipts = batch.get("receipts")
        if not isinstance(receipts, list) or len(receipts) != 1:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "one newly emitted teammate event must yield one stream receipt"
            )
        if (
            batch.get("schema") != EVENT_RECEIPTS_SCHEMA
            or batch.get("model_content_sha256")
            != self.model_provenance.model_content_sha256
            or batch.get("environment_generation")
            != self.branch.environment_generation
            or batch.get("cursor") != self.team_response_cursor
            or batch.get("next_cursor") != self.team_response_cursor + 1
        ):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "dynamic team response receipt batch binding differs"
            )
        self.team_response_cursor += 1
        return _mapping(receipts[0], "dynamic team response stream receipt")

    def _validate_event_receipt(
        self,
        receipt: Mapping[str, Any],
        event: Mapping[str, Any],
        transition: Mapping[str, Any],
        *,
        expected_status: str,
    ) -> None:
        required = {
            "schema",
            "model_content_sha256",
            "wake_id",
            "event_id",
            "time_ms",
            "actor_guid",
            "event_type",
            "target_index",
            "observed_damage",
            "requested_damage",
            "applied_damage",
            "overkill_damage",
            "killed",
            "status",
            "damage_ordinal",
            "current_health",
            "all_targets_dead",
        }
        optional = {"retargeted_to"}
        if set(receipt) - optional != required or not set(receipt).issubset(
            required | optional
        ):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "responsive team receipt field set differs"
            )
        status = _text(receipt.get("status"), "team event receipt status")
        scalar_expected = {
            "schema": EVENT_RECEIPT_SCHEMA,
            "model_content_sha256": self.model_provenance.model_content_sha256,
            "wake_id": event["wake_id"],
            "event_id": event["event_id"],
            "time_ms": transition["time_ms"],
            "actor_guid": event["actor_guid"],
            "event_type": event["event_type"],
            "target_index": event["target_index"],
        }
        if any(receipt.get(key) != value for key, value in scalar_expected.items()):
            raise ResponsiveTeamBridgeAdapterV1Error(
                "responsive team receipt identity differs from emitted event"
            )
        if status not in _EVENT_STATUSES or status != expected_status:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "responsive team receipt status differs from the live target resolution"
            )
        for key, expected in (
            ("observed_damage", event["observed_damage"]),
            ("requested_damage", event["requested_damage"]),
            ("applied_damage", transition["applied_damage"]),
            ("overkill_damage", transition["overkill_damage"]),
        ):
            _require_health_match(
                _number(receipt.get(key), f"receipt {key}") == float(expected),
                f"responsive team receipt {key} differs from runtime mirror",
            )
        _require_health_match(
            receipt.get("killed") is transition["killed"],
            "responsive team receipt killed flag differs from runtime mirror",
        )
        _require_health_match(
            receipt.get("all_targets_dead") is transition["all_targets_dead"],
            "responsive team receipt kill clock differs from runtime mirror",
        )
        target_guid = transition["target_guid"]
        expected_health = self.runtime.health.get(target_guid) if target_guid else None
        if target_guid is not None:
            expected_health = expected_health - transition["applied_damage"]
        _require_health_match(
            receipt.get("current_health") == expected_health,
            "responsive team receipt current health differs from runtime mirror",
        )
        ordinal = receipt.get("damage_ordinal")
        if event["event_type"] == "DMG" and event["target_index"] is not None:
            if event["observed_damage"] != event["requested_damage"]:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "targeted team damage must request its full observed damage"
                )
            _integer(ordinal, "targeted team damage event damage_ordinal", minimum=1)
        elif event["event_type"] == "DMG":
            if event["requested_damage"] != 0:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "untargeted team damage event cannot request hostile damage"
                )
            if ordinal != 0:
                raise ResponsiveTeamBridgeAdapterV1Error(
                    "untargeted team damage event must receive the zero damage ordinal"
                )
        elif ordinal != 0:
            raise ResponsiveTeamBridgeAdapterV1Error(
                "non-damage team event must receive the zero damage ordinal"
            )
        if "retargeted_to" in receipt:
            _integer(receipt["retargeted_to"], "team event retargeted_to")


__all__ = [
    "ADAPTER_SCHEMA",
    "ARM_WAKE_COMMAND",
    "CausalBranchBindingV1",
    "EMIT_EVENT_COMMAND",
    "EVENT_RECEIPT_SCHEMA",
    "EVENT_RECEIPTS_COMMAND",
    "EVENT_RECEIPTS_SCHEMA",
    "EVENT_SCHEMA",
    "GAP_PROOF_SCHEMA",
    "HealthSyncAuditV1",
    "capture_health_sync_v1",
    "LoadedResponsiveTeammateModelV1",
    "REQUIRED_COMMANDS",
    "ResponsiveTeamBridgeAdapterV1",
    "ResponsiveTeamBridgeAdapterV1Error",
    "SAME_TIMESTAMP_ORDER",
    "TeammateModelProvenanceV1",
    "WAKE_SCHEMA",
    "probe_responsive_team_protocol_gap_v1",
    "required_go_protocol_contract_v1",
    "validate_matched_causal_pair_v1",
]
