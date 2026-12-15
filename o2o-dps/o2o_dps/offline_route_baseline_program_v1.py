"""Frozen full-source Cat/Contra children for a continuous native route.

Authority construction verifies the existing source adapter once. Replay opens
the original source sessions from that frozen configuration, without loading
Chronicle partitions or rediscovering the Contra source package per seed.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from enum import Enum
import json
from pathlib import Path
from types import FunctionType, MethodType, SimpleNamespace
from typing import Any, Mapping, Sequence

from . import cat_fury_full_policy_rollout_v5 as _cat_rollout
from . import cat_fury_ordered_sink_executor_v5 as _cat_sinks
from . import contra260817_fury_full_policy_rollout_v4 as _contra_rollout
from . import contra260817_fury_ordered_sink_executor_v4 as _contra_sinks
from . import upper_kara_imported_incumbent_program_v1 as _incumbent
from .causal_action_program_v1 import ProgramDecisionV1, ProgramPrefixOperationKindV1
from .contra260817_fury_full_policy_v3 import (
    SOURCE_DEFAULT_PROFILE_V3, BurstStageV3, Contra260817FuryFullPolicyAdapterV3,
    Contra260817FuryProfileV3, ProfileOriginV3, SurvivalProfileV3,
)
from .contra260817_incantagos_v4_reactive_session_v1 import (
    Contra260817IncantagosV4ReactiveSessionV1,
)
from .contra_incantagos_v4_policy_binding_v1 import ContraIncantagosV4PolicyBindingV1
from .deployed_contra_incantagos_v4_session_v1 import DeployedContraIncantagosV4SessionV1
from .deployed_contra_runtime_binding_v1 import (
    load_deployed_contra_runtime_binding_v1, validate_deployed_contra_runtime_binding_v1,
)
from .expert_proposals import ACTION_KEY_TO_REF, QUEUE_REFS
from .fury_contra_adapter_v2 import (
    ContraEvidenceKindV2, ContraFieldEvidenceV2, ContraTargetClassificationV2,
)
from .fury_full_policy_rollout_v2 import HealthPercentPointV2
from .fury_full_policy_rollout_v3 import TargetSemanticsContextV3, TargetSemanticsModeV3
from .offline_wave_d2_panel_v1 import CAT, CONTRA_DEPLOYED, CONTRA_NEW
from .offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from .policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from .sim_bridge import ActionRef, AvailableAction
from .track_a_native_capabilities_v1 import TRINKET_ACTIVATION_MAP, canonical_cast_name
from .upper_kara_incantagos_v4_cat_binding_v1 import (
    IncantagosV4CatBindingV1, IncantagosV4CatSessionV1, _evidence, _hypothesis,
)


IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1 = "offline_route_imported_baseline_wave_program/v1"
_BASELINES = (CAT, CONTRA_NEW, CONTRA_DEPLOYED)


def _json_default(value: object) -> object:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f"unsupported frozen source value {type(value).__name__}")


def _canonical(value: object) -> str:
    return json.dumps(value, default=_json_default, ensure_ascii=False,
                      sort_keys=True, separators=(",", ":"), allow_nan=False)


def _context_from_dict(raw: Mapping[str, Any]) -> TargetSemanticsContextV3:
    fields = deepcopy(dict(raw))
    fields["mode"] = TargetSemanticsModeV3(fields["mode"])
    fields["target_classification"] = ContraTargetClassificationV2(fields["target_classification"])
    fields["equipped_item_names"] = tuple(fields["equipped_item_names"])
    fields["health_pct_schedule"] = tuple(HealthPercentPointV2(**row)
                                          for row in fields["health_pct_schedule"])
    for key, value in tuple(fields.items()):
        if key.endswith("_evidence"):
            value["kind"] = ContraEvidenceKindV2(value["kind"])
            fields[key] = ContraFieldEvidenceV2(**value)
    return TargetSemanticsContextV3(**fields)


def _inputs_from_dict(baseline_id: str, raw: Mapping[str, Any]) -> Any:
    fields = deepcopy(dict(raw))
    fields["target_banished_indices"] = tuple(fields["target_banished_indices"])
    if baseline_id == CAT:
        fields["inventory_items"] = tuple(_cat_rollout.CatInventoryItemV4(**row)
                                          for row in fields["inventory_items"])
        item_type = _cat_sinks.CatSimulatorItemActionBindingV5
        input_type = _cat_rollout.CatFurySimulatorInputsV5
    else:
        for key in ("player_buffs", "target_debuffs"):
            fields[key] = frozenset(fields[key])
        for key in ("cooldowns_s", "spell_rage_costs"):
            fields[key] = tuple(tuple(row) for row in fields[key])
        fields["target_bindings"] = tuple(_contra_sinks.Contra260817TargetBindingV4(**row)
                                          for row in fields["target_bindings"])
        item_type = _contra_sinks.Contra260817ItemActionBindingV4
        input_type = _contra_rollout.Contra260817SimulatorInputsV4
    fields["item_action_bindings"] = tuple(
        item_type(locator=row["locator"], action=ActionRef.from_wire(row["action"]))
        for row in fields["item_action_bindings"])
    return input_type(**fields)


def _frozen_contra_profile(authority: Mapping[str, Any]) -> Contra260817FuryProfileV3:
    if authority.get("allow_custom_profile") is not True:
        if authority["profile_id"] != SOURCE_DEFAULT_PROFILE_V3.profile_id:
            raise ValueError("frozen Contra_new profile differs")
        if _canonical(authority["profile"]) != _canonical(asdict(SOURCE_DEFAULT_PROFILE_V3)):
            raise ValueError("frozen Contra_new profile fields differ")
        return SOURCE_DEFAULT_PROFILE_V3
    fields = dict(authority["profile"])
    fields["origin"] = ProfileOriginV3(fields["origin"])
    fields["burst_stages"] = tuple(BurstStageV3(**row) for row in fields["burst_stages"])
    fields["survival"] = SurvivalProfileV3(**fields["survival"])
    fields["evidence_sha256"] = tuple(fields["evidence_sha256"])
    profile = Contra260817FuryProfileV3(**fields)
    if (authority["profile_id"] != profile.profile_id
            or authority["profile_sha256"] != profile.semantic_sha256):
        raise ValueError("frozen custom Contra_new profile differs")
    return profile


@dataclass(frozen=True)
class ImportedBaselineWaveProgramV1:
    """Immutable descriptor, including source reads and verified adapter authority."""

    program_id: str
    baseline_id: str
    adapter_authority_json: str
    route_owned_action_refs: tuple[ActionRef, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.program_id, str) or not self.program_id.strip():
            raise ValueError("baseline program_id must be nonempty")
        if self.baseline_id not in _BASELINES:
            raise ValueError("unsupported imported baseline")
        authority = json.loads(self.adapter_authority_json)
        if authority.get("baseline_id") != self.baseline_id:
            raise ValueError("source authority identifies a different baseline")
        if not authority.get("native_target_guids"):
            raise ValueError("source authority needs the named target registry")
        contexts = authority["target_contexts"]
        count = len(authority["native_target_guids"])
        if len(authority["request"]["encounter"]["targets"]) != count or set(contexts) != {
                str(index) for index in range(count)}:
            raise ValueError("source request/context target registry differs")
        for index in range(count):
            context = _context_from_dict(contexts[str(index)])
            if context.target_index != index or authority["request"]["encounter"]["targets"][index]["name"] != context.target_name:
                raise ValueError("source target names and contexts differ")
        if self.baseline_id == CONTRA_NEW and authority["adapter"]["source_identity_verified"] is not True:
            raise ValueError("Contra_new authority has not verified its source")
        if any(not isinstance(row, ActionRef) for row in self.route_owned_action_refs):
            raise TypeError("route-owned references must be ActionRef values")
        object.__setattr__(self, "adapter_authority_json", _canonical(authority))

    def action_refs(self) -> tuple[ActionRef, ...]:
        catalog = (_cat_sinks._ACTION_REFS if self.baseline_id == CAT else
                   _contra_sinks._ACTION_REFS if self.baseline_id == CONTRA_NEW else ACTION_KEY_TO_REF)
        refs = set(catalog.values()) | set(QUEUE_REFS.values())
        config = json.loads(self.adapter_authority_json)
        refs.update(ActionRef.from_wire(row["action"])
                    for row in config.get("inputs", {}).get("item_action_bindings", ()))
        return tuple(sorted(refs - set(self.route_owned_action_refs),
                            key=lambda row: (row.spell_id, row.item_id, row.other_id, row.tag)))

    def behavior_key(self) -> str:
        value = self.to_dict()
        value.pop("program_id")
        return _canonical(value)

    def to_dict(self) -> dict[str, Any]:
        return {"schema": IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1,
                "program_id": self.program_id, "baseline_id": self.baseline_id,
                "adapter_authority": json.loads(self.adapter_authority_json),
                "route_owned_action_refs": [row.to_wire() for row in self.route_owned_action_refs]}


def imported_baseline_wave_program_from_dict_v1(value: object) -> ImportedBaselineWaveProgramV1:
    if not isinstance(value, Mapping) or value.get("schema") != IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1:
        raise ValueError("unsupported imported baseline wave program")
    return ImportedBaselineWaveProgramV1(value["program_id"], value["baseline_id"],
        _canonical(value["adapter_authority"]),
        tuple(ActionRef.from_wire(row) for row in value["route_owned_action_refs"]))


def freeze_imported_baseline_wave_program_v1(*, program_id: str, baseline_id: str,
        policy_binding: IncantagosV4CatBindingV1 | ContraIncantagosV4PolicyBindingV1,
        native_target_guids: Sequence[str] | None = None, inputs: Any = None,
        deployed_runtime_binding: Mapping[str, Any] | None = None,
        contra_profile: Contra260817FuryProfileV3 = SOURCE_DEFAULT_PROFILE_V3,
        allow_custom_profile: bool = False,
        route_owned_action_refs: Sequence[ActionRef] = ()) -> ImportedBaselineWaveProgramV1:
    """Freeze existing D2/D5 inputs; Contra_new source verification happens here only."""
    guids = tuple(native_target_guids or getattr(policy_binding, "native_target_guids", ()))
    config = {"baseline_id": baseline_id, "request": deepcopy(policy_binding.request),
              "native_target_guids": list(guids),
              "target_contexts": {str(index): asdict(context)
                                  for index, context in policy_binding.target_contexts.items()},
              "receipt": deepcopy(policy_binding.receipt)}
    if baseline_id == CAT:
        if not isinstance(policy_binding, IncantagosV4CatBindingV1):
            raise TypeError("Cat requires its existing Cat source binding")
        inputs = inputs or _cat_rollout.CatFurySimulatorInputsV5()
        config["inputs"] = asdict(inputs)
    else:
        if not isinstance(policy_binding, ContraIncantagosV4PolicyBindingV1):
            raise TypeError("Contra requires its existing Contra source binding")
        config["dynamic_config_digest"] = policy_binding.dynamic_config_digest
        config["equipped_item_names"] = list(policy_binding.equipped_item_names)
        if baseline_id == CONTRA_NEW:
            if not isinstance(inputs, _contra_rollout.Contra260817SimulatorInputsV4):
                raise TypeError("Contra_new requires frozen simulator inputs")
            session = Contra260817IncantagosV4ReactiveSessionV1(
                policy_binding, inputs, profile=contra_profile, allow_custom_profile=allow_custom_profile)
            config["inputs"] = asdict(session.inputs)
            config["adapter"] = {"profile_id": contra_profile.profile_id,
                "profile": asdict(contra_profile),
                "adapter_file_sha256": session._adapter.adapter_file_sha256,
                "source_identity_verified": session._adapter.source_identity_verified,
                "source_verification": deepcopy(session._adapter.source_verification)}
            if contra_profile != SOURCE_DEFAULT_PROFILE_V3:
                config["adapter"].update(allow_custom_profile=True,
                                         profile_sha256=contra_profile.semantic_sha256)
        elif baseline_id == CONTRA_DEPLOYED:
            config["deployed_runtime_binding"] = validate_deployed_contra_runtime_binding_v1(deployed_runtime_binding)
        else:
            raise ValueError("unsupported imported baseline")
    return ImportedBaselineWaveProgramV1(program_id, baseline_id, _canonical(config),
                                         tuple(route_owned_action_refs))


class ImportedBaselineWaveProgramSessionV1:
    """Original continuous controller with wave-local targets and accepted feedback."""

    def __init__(self, program: ImportedBaselineWaveProgramV1, *,
                 runtime_binding: OfflineWaveRuntimeBindingV1) -> None:
        self.program, self.runtime_binding = program, runtime_binding
        config = json.loads(program.adapter_authority_json)
        self._source_guid_indexes = {guid.casefold(): index
                                    for index, guid in enumerate(config["native_target_guids"])}
        if any(guid.casefold() not in self._source_guid_indexes
               for guid in runtime_binding.source_target_guids):
            raise ValueError("runtime wave GUID is absent from frozen source registry")
        self._runtime_to_source = {native: self._source_guid_indexes[guid.casefold()]
            for native, guid in zip(runtime_binding.target_indexes,
                                    runtime_binding.source_target_guids, strict=True)}
        contexts = {int(index): _context_from_dict(row)
                    for index, row in config["target_contexts"].items()}
        if program.baseline_id == CAT:
            binding = IncantagosV4CatBindingV1(config["request"], contexts,
                len(config["native_target_guids"]), config["receipt"])
            self._source = IncantagosV4CatSessionV1(binding, _inputs_from_dict(CAT, config["inputs"]))
        else:
            binding = ContraIncantagosV4PolicyBindingV1(config["request"], contexts,
                config["dynamic_config_digest"], tuple(config["native_target_guids"]),
                tuple(config["equipped_item_names"]), config["receipt"])
            if program.baseline_id == CONTRA_DEPLOYED:
                self._source = DeployedContraIncantagosV4SessionV1(binding, config["deployed_runtime_binding"])
            else:
                # The original constructor discovers and verifies files. Its
                # four adapter attributes were already frozen by that exact
                # constructor; restore them and use the original methods.
                authority = config["adapter"]
                adapter = object.__new__(Contra260817FuryFullPolicyAdapterV3)
                adapter.profile = _frozen_contra_profile(authority)
                adapter.adapter_file_sha256 = authority["adapter_file_sha256"]
                adapter.source_identity_verified = authority["source_identity_verified"]
                adapter.source_verification = deepcopy(authority["source_verification"])
                self._source = object.__new__(Contra260817IncantagosV4ReactiveSessionV1)
                self._source.binding = binding
                self._source.inputs = binding.bind_weapon_inputs(_inputs_from_dict(CONTRA_NEW, config["inputs"]))
                inputs = self._source.inputs
                self._source.last_gcd_action = ""
                self._source.cast_history = _contra_sinks.ContraCastHistoryV4()
                self._source._receipt_driven = True
                self._source._controls = _incumbent._ContraControlsV1(
                    autoattack_active=inputs.initial_autoattack_active,
                    mainhand_name=inputs.equipped_mainhand_name,
                    offhand_name=inputs.equipped_offhand_name)
                self._source._adapter = adapter
                self._source._mapper = _contra_rollout._contra_state_mapper(
                    self._source._controls, inputs, binding.dynamic_config_digest,
                    cast_history=self._source.cast_history)
                # Keep the original lane/order validator, substituting only
                # its already-verified static file identity. Source packages
                # and translated adapter files are not reopened per action.
                validator = _contra_rollout.validate_source_decision_v3
                validator_globals = dict(validator.__globals__)
                validator_globals["_stable_file_sha256"] = lambda _path: adapter.adapter_file_sha256
                frozen_validator = FunctionType(validator.__code__, validator_globals,
                                                validator.__name__)
                proposal = _contra_rollout._proposal_v4
                proposal_globals = dict(proposal.__globals__)
                proposal_globals["validate_source_decision_v3"] = frozen_validator
                frozen_proposal = FunctionType(proposal.__code__, proposal_globals, proposal.__name__)
                source_call = Contra260817IncantagosV4ReactiveSessionV1.__call__
                source_globals = dict(source_call.__globals__)
                source_globals["_rollout"] = SimpleNamespace(_proposal_v4=frozen_proposal)
                preflight = _contra_sinks._preflight
                preflight_globals = dict(preflight.__globals__)
                preflight_globals["validate_source_decision_v3"] = frozen_validator
                source_globals["_sinks"] = SimpleNamespace(_preflight=FunctionType(
                    preflight.__code__, preflight_globals, preflight.__name__))
                self._source_call = MethodType(FunctionType(source_call.__code__, source_globals,
                                                           source_call.__name__), self._source)
        if program.baseline_id != CONTRA_NEW:
            self._source_call = self._source.__call__
        self._proposal_count = 0
        self._pending: tuple[ProgramDecisionV1, str, int, int] | None = None
        self._audit: list[dict[str, Any]] = []

    @property
    def audit_events(self) -> tuple[dict[str, Any], ...]:
        return tuple(deepcopy(self._audit))

    @property
    def domain_fallback_calls(self) -> int:
        return 0

    def _local_observation(self, observation: CausalLiveStateProjectionV1,
                           indexes: Sequence[int]) -> CausalLiveStateProjectionV1:
        state = deepcopy(observation.state)
        old_to_local = {old: local for local, old in enumerate(indexes)}
        state["target_index"] = old_to_local[state["target_index"]]
        for name in ("dynamic_target_semantics", "dynamic_team_background"):
            block = state.get(name)
            if isinstance(block, dict) and isinstance(block.get("targets"), list):
                block["targets"] = [deepcopy(block["targets"][old]) for old in indexes]
                for local, row in enumerate(block["targets"]):
                    row["target_index"] = local
        rows = state["dynamic_target_semantics"]["targets"]
        state["num_targets"] = sum(row["attackable"] is True and row["dead"] is False for row in rows)
        state["total_target_count"] = len(rows)
        return CausalLiveStateProjectionV1(state,
            tuple(self._runtime_to_source[observation.policy_to_simulator_target_index[old]]
                  for old in indexes), observation.visibility_cutoff_ms)

    def __call__(self, observation: CausalLiveStateProjectionV1,
                 available_actions: tuple[AvailableAction, ...]) -> ProgramDecisionV1:
        if not isinstance(observation, CausalLiveStateProjectionV1):
            raise TypeError("imported baseline requires a causal live projection")
        if self._pending is not None:
            raise RuntimeError("baseline proposal needs execution feedback before reentry")
        indexes = [index for index, native in enumerate(observation.policy_to_simulator_target_index)
                   if native in self._runtime_to_source]
        rows = observation.state["dynamic_target_semantics"]["targets"]
        attackable = [index for index in indexes if rows[index]["attackable"] and not rows[index]["dead"]]
        chosen_key = ""
        if not attackable:
            decision = ProgramDecisionV1(wait_ms=100)
        elif observation.state["target_index"] not in attackable:
            decision = ProgramDecisionV1(target_index=attackable[0], start_attack=True, wait_ms=1)
        else:
            local = self._local_observation(observation, indexes)
            old_key = self._source.last_gcd_action
            controls = getattr(self._source, "_controls", None)
            old_attack = controls.autoattack_active if controls is not None else None
            try:
                decision = self._source_call(local, available_actions)
                chosen_key = self._source.last_gcd_action if decision.gcd_action is not None else ""
            finally:
                self._source.last_gcd_action = old_key
                if controls is not None:
                    controls.autoattack_active = old_attack
            if decision.target_index is not None:
                decision = replace(decision, target_index=indexes[decision.target_index])
            decision = replace(decision, optional_off_gcd_prefixes=tuple(
                replace(prefix, guard=replace(prefix.guard,
                    target_index=indexes[prefix.guard.target_index]))
                if prefix.guard.target_index is not None else prefix
                for prefix in decision.optional_off_gcd_prefixes))
            owned = set(self.program.route_owned_action_refs)
            prefixes = tuple(row for row in decision.optional_off_gcd_prefixes if row.action not in owned)
            if prefixes != decision.optional_off_gcd_prefixes:
                iterator = iter(decision.optional_off_gcd_prefixes)
                order = tuple(kind for kind in decision.prefix_order
                              if kind is not ProgramPrefixOperationKindV1.OPTIONAL_OFF_GCD
                              or next(iterator).action not in owned)
                decision = replace(decision, optional_off_gcd_prefixes=prefixes, prefix_order=order)
            if decision.gcd_action in owned or decision.queue_action in owned:
                raise RuntimeError("source baseline reached a route-owned terminal/queue action")
            if decision.target_index is None and (
                    decision.gcd_action is not None or decision.queue_action is not None
                    or decision.optional_off_gcd_prefixes):
                # Source KEEP targets the already-selected enemy. Make that
                # same selection explicit so native accepted-action receipts
                # can join this wave's current target without inference.
                decision = replace(decision, target_index=observation.state["target_index"],
                    prefix_order=(ProgramPrefixOperationKindV1.SET_TARGET, *decision.prefix_order))
        ordinal = self._proposal_count
        self._proposal_count += 1
        selected = decision.target_index if decision.target_index is not None else observation.state["target_index"]
        self._pending = (decision, chosen_key, ordinal, selected)
        self._audit.append({"kind": "IMPORTED_BASELINE_PROPOSED", "proposal_index": ordinal,
                            "baseline_id": self.program.baseline_id,
                            "state_time_ms": observation.visibility_cutoff_ms})
        return decision

    def record_last_execution_receipt_v1(self, actual_decision: ProgramDecisionV1,
                                        execution_receipts: Sequence[Mapping[str, Any]]) -> None:
        if self._pending is None:
            raise RuntimeError("execution feedback has no pending imported baseline proposal")
        decision, chosen_key, ordinal, target = self._pending
        self._pending = None
        indexes = {row["decision_index"] for row in execution_receipts if "decision_index" in row}
        if len(indexes) > 1 or indexes and next(iter(indexes)) != ordinal:
            raise ValueError("baseline receipt decision ordinal differs")
        audit = {"proposal_index": ordinal, "execution_decision_index": next(iter(indexes)) if indexes else None,
                 "proposal_kind": "IMPORTED_BASELINE", "baseline_id": self.program.baseline_id}
        if actual_decision != decision:
            self._audit.append({"kind": "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION", **audit})
            return
        accepted, terminal = [], False
        for row in execution_receipts:
            kind = row.get("kind")
            if kind in {"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"}:
                action = ActionRef.from_wire(row["action"])
                expected = decision.gcd_action if kind == "TERMINAL_GCD" else decision.queue_action if kind == "QUEUE_SET" else None
                if kind != "OPTIONAL_OFF_GCD_EXECUTED" and action != expected or kind == "OPTIONAL_OFF_GCD_EXECUTED" and action not in {prefix.action for prefix in decision.optional_off_gcd_prefixes}:
                    raise ValueError("accepted baseline receipt differs from proposed action")
                accepted.append({"kind": kind, "action": action.to_wire(),
                                 "state_time_ms": row.get("state_time_ms"), "target_index": target})
                if kind == "TERMINAL_GCD":
                    terminal = True
                    self._source.last_gcd_action = canonical_cast_name(chosen_key) or ""
            elif kind in {"TERMINAL_WAIT", "TERMINAL_WAIT_EXTERNAL_PRESS_ABSTAIN"}:
                terminal = decision.wait_ms is not None
            if kind in {"START_ATTACK", "START_ATTACK_ALREADY_ACTIVE"}:
                controls = getattr(self._source, "_controls", None)
                if controls is not None and decision.start_attack:
                    controls.autoattack_active = True
            if (kind == "STOP_CAST" and decision.stop_cast and row.get("accepted") is True
                    and self.program.baseline_id == CONTRA_NEW):
                self._source.cast_history.cancel_slam()
        self._audit.append({"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED" if terminal
                           else "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED", **audit,
                           "accepted_actions": accepted})

    def reject_last_execution_v1(self, reason: str) -> None:
        if self._pending is None:
            return
        _, _, ordinal, _ = self._pending
        self._pending = None
        self._audit.append({"kind": "SEARCHED_PROPOSAL_EXECUTION_REJECTED", "proposal_index": ordinal,
                           "proposal_kind": "IMPORTED_BASELINE", "reason": reason})

    def record_last_replaced_execution_receipt_v1(
            self, actual_decision: ProgramDecisionV1,
            execution_receipts: Sequence[Mapping[str, Any]]) -> None:
        """Commit native feedback after replacing only source GCD/queue lanes.

        A source suggestion can be replaced by a finite searched block. It
        must still consume its pending proposal, and its action history must
        reflect the accepted replacement, never its unexecuted suggestion.
        The original receipt method and frozen source behavior stay unchanged.
        """
        if self._pending is None:
            raise RuntimeError("replacement feedback has no pending imported baseline proposal")
        proposed, chosen_key, ordinal, selected_target = self._pending
        queue_kinds = {ProgramPrefixOperationKindV1.QUEUE_KEEP,
                       ProgramPrefixOperationKindV1.QUEUE_SET,
                       ProgramPrefixOperationKindV1.QUEUE_CANCEL}
        expected_target = proposed.target_index
        expected_control_order = tuple(kind for kind in proposed.prefix_order if kind not in queue_kinds)
        if proposed.target_index is None and actual_decision.target_index == selected_target:
            # A block can turn source KEEP/WAIT into an accepted skill or
            # queue. Naming that same target adds provenance, not a retarget.
            expected_target = selected_target
            expected_control_order = (ProgramPrefixOperationKindV1.SET_TARGET, *expected_control_order)
        if (actual_decision.target_index != expected_target
                or actual_decision.start_attack != proposed.start_attack
                or actual_decision.stop_cast != proposed.stop_cast
                or actual_decision.optional_off_gcd_prefixes != proposed.optional_off_gcd_prefixes
                or tuple(kind for kind in actual_decision.prefix_order if kind not in queue_kinds)
                   != expected_control_order):
            raise ValueError("replacement changed a source target, control or item prefix")
        indexes = {row["decision_index"] for row in execution_receipts if "decision_index" in row}
        if len(indexes) > 1 or indexes and next(iter(indexes)) != ordinal:
            raise ValueError("baseline replacement receipt decision ordinal differs")
        keys = {action: key for key, action in {
            **ACTION_KEY_TO_REF, **_cat_sinks._ACTION_REFS, **_contra_sinks._ACTION_REFS,
        }.items()}
        accepted, terminal = [], False
        last_gcd_key = None
        started = False
        for row in execution_receipts:
            kind = row.get("kind")
            if kind in {"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"}:
                action = ActionRef.from_wire(row["action"])
                expected = (actual_decision.gcd_action if kind == "TERMINAL_GCD"
                            else actual_decision.queue_action if kind == "QUEUE_SET" else None)
                if (kind != "OPTIONAL_OFF_GCD_EXECUTED" and action != expected
                        or kind == "OPTIONAL_OFF_GCD_EXECUTED" and action not in {
                            prefix.action for prefix in actual_decision.optional_off_gcd_prefixes}):
                    raise ValueError("accepted replacement receipt differs from the merged action")
                accepted.append({"kind": kind, "action": action.to_wire(),
                                 "state_time_ms": row.get("state_time_ms"),
                                 "target_index": actual_decision.target_index})
                if kind == "TERMINAL_GCD":
                    last_gcd_key = (chosen_key if action == proposed.gcd_action and chosen_key
                                    else keys.get(action))
                    if last_gcd_key is None:
                        raise ValueError("accepted replacement GCD lacks a canonical warrior key")
                    terminal = True
            elif kind in {"TERMINAL_WAIT", "TERMINAL_WAIT_EXTERNAL_PRESS_ABSTAIN"}:
                terminal = actual_decision.wait_ms is not None
            if kind in {"START_ATTACK", "START_ATTACK_ALREADY_ACTIVE"} and actual_decision.start_attack:
                started = True
        self._pending = None
        if last_gcd_key is not None:
            self._source.last_gcd_action = canonical_cast_name(last_gcd_key) or ""
        if actual_decision.stop_cast and self.program.baseline_id == CONTRA_NEW and any(
                row.get("kind") == "STOP_CAST" and row.get("accepted") is True for row in execution_receipts):
            self._source.cast_history.cancel_slam()
        controls = getattr(self._source, "_controls", None)
        if started and controls is not None:
            controls.autoattack_active = True
        self._audit.append({"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED" if terminal
                           else "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED",
                           "proposal_index": ordinal,
                           "execution_decision_index": next(iter(indexes)) if indexes else None,
                           "proposal_kind": "IMPORTED_BASELINE",
                           "baseline_id": self.program.baseline_id,
                           "lanes_replaced": True, "accepted_actions": accepted})


def _equipment_slot_names(items: Sequence[Mapping[str, Any]],
                          names: Sequence[str | None]) -> tuple[str | None, ...]:
    """Expand old occupied-only catalogs before looking up either weapon."""
    if len(items) != 17:
        raise ValueError("expected 17 Wowsims equipment slots")
    occupied = [bool(item.get("id")) for item in items]
    if len(names) == sum(occupied):
        iterator = iter(names)
        names = tuple(next(iterator) if present else None for present in occupied)
    if len(names) != 17 or any(
            (not isinstance(name, str) or not name.strip()) if present else name is not None
            for name, present in zip(names, occupied)):
        raise ValueError("exact item names do not cover occupied equipment slots")
    return tuple(names)


def freeze_baseline_programs_from_named_route_v1(native_route_case: Mapping[str, Any], *,
        metadata: Mapping[str, Any], exact_build: Mapping[str, Any],
        source_metadata_artifact_sha256: str, deployed_runtime_binding: Mapping[str, Any],
        target_classifications_by_guid: Mapping[str, str] | None = None,
        contra_profile: Contra260817FuryProfileV3 = SOURCE_DEFAULT_PROFILE_V3,
        allow_custom_profile: bool = False,
        route_owned_action_refs: Sequence[ActionRef] = ()) -> dict[str, ImportedBaselineWaveProgramV1]:
    """Reuse the native case, source NPC names, and original D2 input templates."""
    request = deepcopy(native_route_case["request"])
    focal = request["raid"]["parties"][0]["players"][0]
    historical = exact_build["request"]["raid"]["parties"][0]["players"][0]
    if any(focal.get(key) != historical.get(key) for key in ("equipment", "talentsString")):
        raise ValueError("exact historical equipment/talents differ from native route")
    source = native_route_case["responsive_case_receipt"]["source"]
    if metadata["id"] != source["instance_id"] or exact_build["source_identity"]["player_guid"] != source["focal_player_guid"]:
        raise ValueError("metadata/exact build identify a different native route")
    items = focal["equipment"]["items"]
    slots = _equipment_slot_names(items, exact_build["equipped_item_names"])
    # The frozen v3 target context only accepts nonempty strings for set
    # counting. Preserve the complete slot vector separately for gear reads.
    names = tuple(name for name in slots if name is not None)
    registry = native_route_case["occurrence_index_registry"]
    digest = native_route_case["dynamic_config"]["content_sha256"]
    health = {row["target_index"]: row for row in native_route_case["dynamic_config"]["target_health"]}
    guids = tuple(row["target_guid"] for row in registry)
    if tuple(row["target_index"] for row in registry) != tuple(range(len(guids))):
        raise ValueError("native target registry is not contiguous")
    if target_classifications_by_guid is None:
        target_classifications_by_guid = native_route_case.get("target_classifications_by_guid")
    if target_classifications_by_guid is not None and set(target_classifications_by_guid) != set(guids):
        raise ValueError("target classifications must cover the named target GUID registry")
    contexts = {}
    classification_sources = {}
    for index, guid in enumerate(guids):
        target = request["encounter"]["targets"][index]
        if target["name"] != guid:
            raise ValueError("native target GUID differs from request")
        maximum, current = health[index]["maximum_health"], health[index]["current_health"]
        if maximum <= 0 or not float(maximum).is_integer() or not 0 <= current <= maximum:
            raise ValueError("native max/current target health is invalid")
        unit = metadata["units"][guid]
        target["name"] = unit["name"]
        if target_classifications_by_guid is not None:
            raw_class, origin = target_classifications_by_guid[guid], "EXPLICIT_GUID_HYPOTHESIS"
        elif "target_classification" in registry[index]:
            raw_class, origin = registry[index]["target_classification"], "ROUTE_REGISTRY"
        elif "classification" in unit or "target_classification" in unit:
            raw_class, origin = unit.get("classification", unit.get("target_classification")), "UNIT_METADATA"
        else:
            raw_class, origin = "elite", "LEGACY_ELITE_HYPOTHESIS"
        if not isinstance(raw_class, str):
            raise ValueError(f"invalid target classification for {guid}")
        classification = ContraTargetClassificationV2(raw_class.casefold())
        classification_sources[guid] = origin
        contexts[index] = TargetSemanticsContextV3(
            context_id=f"native-route-source-{index}", mode=TargetSemanticsModeV3.SIMULATOR_HYPOTHESIS,
            target_index=index, target_classification=classification,
            target_name=target["name"], equipped_item_names=names,
            target_classification_evidence=(
                _evidence(ContraEvidenceKindV2.OBSERVED_SOURCE, source_metadata_artifact_sha256)
                if origin == "UNIT_METADATA" else _hypothesis(f"v4-classification-{index}", digest)),
            target_name_evidence=_evidence(ContraEvidenceKindV2.OBSERVED_SOURCE, source_metadata_artifact_sha256),
            equipment_evidence=_hypothesis("v4-controlled-loadout", digest),
            target_position_evidence=_hypothesis("v4-request-position", digest),
            target_health_pct_evidence=_hypothesis(f"v4-current-health-{index}", digest),
            target_max_health_evidence=_hypothesis(f"v4-max-health-{index}", digest),
            target_max_health=int(maximum))
    receipt = {"schema": "named_native_route_source_binding/v1",
               "source": deepcopy(source), "exact_build_source_identity": deepcopy(exact_build["source_identity"]),
               "name_binding": "CHRONICLE_INSTANCE_METADATA_UNIT_NAME",
               "classification_binding": classification_sources,
               "target_classifications_by_guid": {guid: contexts[i].target_classification.value
                                                   for i, guid in enumerate(guids)},
               "equipped_slot_names": list(slots),
               "weapon_mode": exact_build.get("weapon_mode"),
               "offhand_status": exact_build.get("offhand_status"),
               "observed_equipment_id_match": True, "observed_talents_string_match": True,
               "comparison_authorized": False}
    cat = IncantagosV4CatBindingV1(request, contexts, len(guids), receipt)
    contra = ContraIncantagosV4PolicyBindingV1(request, contexts, digest, guids, slots, receipt)
    contra_inputs = replace(_contra_rollout.Contra260817SimulatorInputsV4(),
        equipped_mainhand_name=slots[14], equipped_offhand_name=slots[15],
        target_bindings=contra.exact_guid_target_bindings())
    return {baseline: freeze_imported_baseline_wave_program_v1(
                program_id=f"d12-full-source::{baseline}", baseline_id=baseline,
                policy_binding=cat if baseline == CAT else contra,
                native_target_guids=guids, inputs=contra_inputs if baseline == CONTRA_NEW else None,
                deployed_runtime_binding=deployed_runtime_binding,
                contra_profile=contra_profile, allow_custom_profile=allow_custom_profile,
                route_owned_action_refs=route_owned_action_refs)
            for baseline in _BASELINES}


def freeze_d12_baseline_panel_on_node_v1(base_authority: Mapping[str, Any], d2_args: Any) -> dict[str, Any]:
    """Read only the small metadata/build/runtime artifacts; never reopen Stage-5."""
    native = base_authority["native_route_case"]
    metadata_path = Path(d2_args.metadata)
    programs = freeze_baseline_programs_from_named_route_v1(native,
        metadata=json.loads(metadata_path.read_text(encoding="utf-8")),
        exact_build=json.loads(Path(d2_args.exact_build).read_text(encoding="utf-8")),
        source_metadata_artifact_sha256=metadata_path.stem,
        deployed_runtime_binding=load_deployed_contra_runtime_binding_v1(Path(d2_args.deployed_runtime_binding)),
        route_owned_action_refs=tuple(ActionRef.from_wire(row)
            for row in native["route_template"].get("route_owned_action_refs", ())))
    manifests = [{"candidate_id": program.program_id, "role": "SEARCHED",
                  "behavior_key": program.behavior_key(), "program": program.to_dict()}
                 for baseline, program in programs.items()]
    return {"manifests": manifests, "coverage": {"baseline_ids": list(programs),
        "full_continuous_source_controllers": True, "partial_tail_used": False,
        "native_state_reset_at_successor": False, "stage5_reopened": False,
        "source_package_verified_once_at_authority_freeze": True,
        "same_native_request_equipment_talents": True,
        "native_max_current_health_used_without_conflation": True,
        "nomination_authorized": False, "deployment_authorized": False}}


def freeze_native_inventory_baseline_programs_from_named_route_v1(
        native_route_case: Mapping[str, Any], *, metadata: Mapping[str, Any],
        exact_build: Mapping[str, Any], source_metadata_artifact_sha256: str,
        deployed_runtime_binding: Mapping[str, Any],
        target_classifications_by_guid: Mapping[str, str] | None = None,
        contra_profile: Contra260817FuryProfileV3 = SOURCE_DEFAULT_PROFILE_V3,
        allow_custom_profile: bool = False,
        route_owned_action_refs: Sequence[ActionRef] = (),
        ) -> dict[str, ImportedBaselineWaveProgramV1]:
    """Bind supported equipped on-use items without rewriting old descriptors.

    Cat retains its source's automatic inventory-slot rules. Contra_new
    preserves its frozen gates unless explicitly given a custom profile.
    The route owner, not a child controller, owns any excluded shared cooldown.
    """
    programs = freeze_baseline_programs_from_named_route_v1(
        native_route_case, metadata=metadata, exact_build=exact_build,
        source_metadata_artifact_sha256=source_metadata_artifact_sha256,
        deployed_runtime_binding=deployed_runtime_binding,
        target_classifications_by_guid=target_classifications_by_guid,
        contra_profile=contra_profile, allow_custom_profile=allow_custom_profile,
        route_owned_action_refs=route_owned_action_refs)
    equipment = native_route_case["request"]["raid"]["parties"][0]["players"][0]["equipment"]["items"]
    owned = set(route_owned_action_refs)
    bindings = {f"inventory:{slot}": action for slot in (13, 14)
                if (action := TRINKET_ACTIVATION_MAP.get(equipment[slot - 1].get("id"))) is not None
                and action not in owned}
    corrected = {}
    for baseline, program in programs.items():
        config = json.loads(program.adapter_authority_json)
        if baseline in {CAT, CONTRA_NEW}:
            inputs = _inputs_from_dict(baseline, config["inputs"])
            binding_type = (_cat_sinks.CatSimulatorItemActionBindingV5 if baseline == CAT
                            else _contra_sinks.Contra260817ItemActionBindingV4)
            changes = {"item_action_bindings": tuple(binding_type(locator=locator, action=action)
                                                    for locator, action in bindings.items())}
            if baseline == CAT:
                changes.update(combat_elapsed_offset_s=0.0,
                               upper_trinket_supported="inventory:13" in bindings,
                               lower_trinket_supported="inventory:14" in bindings)
            config["inputs"] = asdict(replace(inputs, **changes))
        config["receipt"]["native_inventory_binding"] = {
            "equipped_slot_actions": {locator: action.to_wire() for locator, action in bindings.items()},
            "cat_cooldown_source": "CURRENT_NATIVE_AVAILABLE_ACTIONS",
            "contra_manual_burst_gates_unchanged": contra_profile == SOURCE_DEFAULT_PROFILE_V3,
        }
        corrected[baseline] = replace(program,
            program_id=f"d12-native-inventory-full-source::{baseline}",
            adapter_authority_json=_canonical(config))
    return corrected


def freeze_d12_native_inventory_baseline_panel_on_node_v1(
        base_authority: Mapping[str, Any], d2_args: Any) -> dict[str, Any]:
    """Freeze an independent corrected panel from only the small source files."""
    native = base_authority["native_route_case"]
    metadata_path = Path(d2_args.metadata)
    programs = freeze_native_inventory_baseline_programs_from_named_route_v1(native,
        metadata=json.loads(metadata_path.read_text(encoding="utf-8")),
        exact_build=json.loads(Path(d2_args.exact_build).read_text(encoding="utf-8")),
        source_metadata_artifact_sha256=metadata_path.stem,
        deployed_runtime_binding=load_deployed_contra_runtime_binding_v1(Path(d2_args.deployed_runtime_binding)),
        route_owned_action_refs=tuple(ActionRef.from_wire(row)
            for row in native["route_template"].get("route_owned_action_refs", ())))
    manifests = [{"candidate_id": program.program_id, "role": "SEARCHED",
                  "behavior_key": program.behavior_key(), "program": program.to_dict()}
                 for program in programs.values()]
    return {"manifests": manifests, "coverage": {
        "baseline_ids": list(programs), "full_continuous_source_controllers": True,
        "same_native_request_equipment_talents": True,
        "cat_inventory_readiness_source": "CURRENT_NATIVE_AVAILABLE_ACTIONS",
        "contra_manual_burst_gates_unchanged": True, "old_d12_freezer_unchanged": True,
        "route_owned_inventory_actions_excluded": [row.to_wire() for row in
            programs[CAT].route_owned_action_refs if row.item_id or row in TRINKET_ACTIVATION_MAP.values()],
        "nomination_authorized": False, "deployment_authorized": False}}
