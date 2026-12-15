"""Build four small D15 development scenarios beside the Stage-5 partition.

Only compiled requests, exact target registries and compact receipts are
written.  Standalone waves use a controlled native reset, not reconstructed
raid state.  The separately restored 69 -> 70 route retains its existing
predecessor program, death gate and route-owned cooldown schedule.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass, replace
import gzip
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps import chronicle_external_compact_target_reducer_v1 as reducer
from o2o_dps.chronicle_external_teammate_response_model_v1 import DynamicTeamRuntimeV1
from o2o_dps.offline_route_authority_runtime_v1 import restore_native_route_case_authority_v1
from o2o_dps.offline_route_native_case_v1 import CompiledResponsiveRouteNativeCaseV1
from o2o_dps.offline_route_d15_start_state_v1 import d15_controlled_start_state_v1
from o2o_dps.sim_bridge_dynamic_v5 import PlayerStateCheckpointV1
from o2o_dps.upper_kara_compact_encounter_model_v1 import build_compact_encounter_development_model_v1
from o2o_dps.upper_kara_responsive_incantagos_case_v1 import (
    CompiledResponsiveIncantagosCaseV1, compile_responsive_trash_case_v1,
)
from o2o_dps.upper_kara_route_wave_registry_v1 import build_route_wave_registry_v1
from o2o_dps.upper_kara_target_universe_audit_v1 import audit_upper_kara_target_universe_v1
from o2o_dps.upper_kara_trash_dynamic_v4_adapter_v1 import (
    CompiledResolvedTrashDynamicV4CaseV1, OBSERVED_ONSET_UNTIL_SIM_DEATH,
    compile_resolved_nonboss_trash_dynamic_v4_case_v1,
)
from o2o_dps.upper_kara_trash_target_contract_v1 import (
    build_upper_kara_nonboss_trash_actionability_contract_v1,
    resolve_upper_kara_nonboss_trash_target_universe_v1,
)
from scripts import development_d900_route_d6_authority_v1 as d6


SCHEMA = "development_offline_route_d15_scenarios/v1"
NO_SHOUT = "NO_SHOUT_CONFIGURED"
NORMAL_SHOUT = "NORMAL_SHOUT_PERSISTENT_HYPOTHESIS"
BUFF_HYPOTHESES = (NO_SHOUT, NORMAL_SHOUT)
WAVE_SPECS = (
    ("wave70-single-short", d6.SUCCESSOR_ENCOUNTER_ID),
    ("wave69-three-medium", d6.PREDECESSOR_ENCOUNTER_ID),
    ("short-multiple", "f23c1c0b-4c3a-4430-9c1f-f15db90935e4"),
    ("long-multiple", "873514b5-4bdc-45ba-91ab-4777698616e8"),
)


def request_with_buff_hypothesis_v1(
    request: Mapping[str, Any], buff_hypothesis: str,
) -> dict[str, Any]:
    """Change only the declared raid Battle Shout setting, never source data."""
    if buff_hypothesis not in BUFF_HYPOTHESES:
        raise ValueError(f"unsupported D15 buff hypothesis: {buff_hypothesis}")
    result = deepcopy(dict(request))
    buffs = result["raid"].setdefault("buffs", {})
    buffs.pop("battleShout", None)
    if buff_hypothesis == NORMAL_SHOUT:
        buffs["battleShout"] = "TristateEffectRegular"
    return result


def _selected_records_v1(stage5_path: Path) -> dict[str, tuple[int, Mapping[str, Any]]]:
    """One bounded server-side scan supplies all four selected records."""
    wanted = {f"{encounter}:external-v2-wave:1" for _, encounter in WAVE_SPECS}
    selected: dict[str, tuple[int, Mapping[str, Any]]] = {}
    with gzip.open(stage5_path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            identity = record.get("wave", {})
            wave_id = identity.get("wave_id")
            if identity.get("instance_id") == d6.INSTANCE_ID and wave_id in wanted:
                selected[wave_id] = (line_number, record)
                if set(selected) == wanted:
                    break
    missing = wanted - set(selected)
    if missing:
        raise ValueError(f"D15 selected waves missing from Stage-5: {sorted(missing)}")
    return selected


@dataclass(frozen=True)
class D15WaveScenarioV1:
    scenario_id: str
    wave_id: str
    buff_hypothesis: str
    case: CompiledResponsiveIncantagosCaseV1
    fixed_case: CompiledResolvedTrashDynamicV4CaseV1
    actionability_contract: Mapping[str, Any]
    source_build_identity: Mapping[str, Any]
    player_checkpoint: PlayerStateCheckpointV1 | None = None
    start_profile_id: str | None = None

    @property
    def occurrence_index_registry(self) -> tuple[Any, ...]:
        return self.fixed_case.occurrence_index_registry

    def summary_v1(self) -> dict[str, Any]:
        player = self.case.request["raid"]["parties"][0]["players"][0]
        summary = {
            "scenario_id": self.scenario_id,
            "wave_id": self.wave_id,
            "buff_hypothesis": self.buff_hypothesis,
            "buff_provenance": "EXPLICIT_DEVELOPMENT_RAID_CONTEXT_NOT_OBSERVED",
            "target_count": len(self.occurrence_index_registry),
            "target_guids": list(self.case.native_target_guids),
            "horizon_ms": self.case.dynamic_config.idle_advance_horizon_ms,
            "responsive_teammate_count": len(self.case.teammate_player_guids),
            "fixed_background_event_count": len(self.case.dynamic_config.background_damage_events),
            "source_build_identity": deepcopy(dict(self.source_build_identity)),
            "source_build_applied_to_other_waves": "CONTROLLED_COUNTERFACTUAL_NOT_HISTORICAL_BUILD_MATCH",
            "controlled_player_reset": {
                "starting_rage": player["warrior"]["options"].get("startingRage", 0),
                "stance": player["warrior"]["options"].get("stance"),
                "gcd_queue_and_swing_state": "NATIVE_INITIAL_RESET_NOT_OBSERVED_CHECKPOINT",
                "cooldowns": "NATIVE_INITIAL_RESET_NOT_OBSERVED_RAID_CARRY",
                "historical_raid_carry_claimed": False,
            },
            "actionability": {
                "exact_nonboss_registry_hostiles": self.actionability_contract["gate"]["exact_nonboss_registry_hostiles"],
                "primary_permission": "DEVELOPMENT_ALL_ENGAGED_TARGETS_HYPOTHESIS",
                "raid_leader_priority": "UNRESOLVED",
                "target_search_authorized": False,
            },
            "development_only": True,
            "performance_comparison_authorized": False,
            "promotion_authorized": False,
        }
        if self.player_checkpoint is not None:
            summary["player_start_state"] = d15_controlled_start_state_v1(
                self.player_checkpoint, profile_id=self.start_profile_id,
                raid_buff_context=self.case.request["raid"].get("buffs", {}))
            summary["controlled_player_reset"].update(
                starting_rage=self.player_checkpoint.rage_current,
                stance=self.player_checkpoint.stance,
                gcd_queue_and_swing_state="EXPLICIT_PRE_EVENT_V5_CHECKPOINT",
                cooldowns="EXPLICIT_PRE_EVENT_V5_CHECKPOINT")
        return summary

    def frozen_case_v1(self) -> dict[str, Any]:
        """Small node artifact; it contains no exact trace or offline suffix."""
        return {
            "schema": f"{SCHEMA}/standalone_case",
            "summary": self.summary_v1(),
            "request": deepcopy(self.case.request),
            "dynamic_config": self.case.dynamic_config.to_wire(),
            "actors": deepcopy(list(self.case.actors)),
            "candidate_player_guid": self.case.candidate_player_guid,
            "teammate_player_guids": list(self.case.teammate_player_guids),
            "native_target_guids": list(self.case.native_target_guids),
            "target_introduced_at_ms_by_guid": dict(self.case.target_introduced_at_ms_by_guid),
            "occurrence_index_registry": [row.to_dict() for row in self.occurrence_index_registry],
            "actionability_contract": deepcopy(dict(self.actionability_contract)),
            "responsive_case_receipt": deepcopy(self.case.receipt),
            "fixed_case_receipt": deepcopy(self.fixed_case.receipt),
        }


def _compile_wave_v1(*, stage5_path: Path, line_number: int,
                     record: Mapping[str, Any], metadata: Mapping[str, Any],
                     encounter: Mapping[str, Any], exact_build: Mapping[str, Any],
                     membership: Mapping[str, Any]) -> tuple[Any, Any, Mapping[str, Any]]:
    reduced = reducer._reduce_record(record, line_number=line_number,
                                     source=stage5_path, bin_width_ms=1_000)
    audited = audit_upper_kara_target_universe_v1(encounter, reduced,
        metadata_units=metadata["units"], metadata_players=metadata["players"])
    resolved = resolve_upper_kara_nonboss_trash_target_universe_v1(encounter, audited)
    actionability = build_upper_kara_nonboss_trash_actionability_contract_v1(resolved)
    compact = build_compact_encounter_development_model_v1(encounter, reduced, resolved,
        model_id=f"d15-smoke::{record['wave']['wave_id']}",
        focal_player_guid=d6.FOCAL_GUID, armor_hypotheses=d6.ARMOR_HYPOTHESES)
    fixed = compile_resolved_nonboss_trash_dynamic_v4_case_v1(compact, actionability,
        exact_build["request"], selected_armor_by_occurrence_id={
            occurrence: d6.SELECTED_ARMOR
            for occurrence in actionability["full_environment_occurrence_ids"]},
        horizon_ms=encounter["duration_ms"], target_level=d6.TARGET_LEVEL,
        attackability_mode=OBSERVED_ONSET_UNTIL_SIM_DEATH)
    case = compile_responsive_trash_case_v1(fixed, record,
                                          source_membership_evidence=membership)
    # Like the route compiler, bind introductions to the actual native registry.
    runtime = DynamicTeamRuntimeV1(actors=case.actors,
        target_health_by_guid={guid: case.dynamic_config.target_health[index].current_health
                               for index, guid in enumerate(case.native_target_guids)},
        target_introduced_at_ms_by_guid=case.target_introduced_at_ms_by_guid,
        authoritative_target_introduction=True)
    case = replace(case, runtime=runtime, receipt={**case.receipt,
        "target_introduction_source": "LIVE_NATIVE_ATTACKABILITY",
        "d15_standalone_state_source": "EXPLICIT_CONTROLLED_NATIVE_RESET"})
    return fixed, case, actionability


def build_d15_wave_scenarios_v1(*, stage5_path: str | Path,
        metadata: Mapping[str, Any], exact_build: Mapping[str, Any],
        buff_hypotheses: Sequence[str] = BUFF_HYPOTHESES,
        component_id: str = d6.COMPONENT,
        stage5_content_sha256: str = d6.STAGE5_SHA) -> tuple[D15WaveScenarioV1, ...]:
    """Return four exact-registry cases per explicitly requested buff context."""
    d6._exact_build_segment_ref_v1(exact_build)
    stage5 = Path(stage5_path)
    records = _selected_records_v1(stage5)
    registry = build_route_wave_registry_v1([metadata])
    membership = d6._source_membership_v1(component_id=component_id,
                                        stage5_content_sha256=stage5_content_sha256)
    result = []
    for scenario_name, encounter_id in WAVE_SPECS:
        wave_id = f"{encounter_id}:external-v2-wave:1"
        line_number, record = records[wave_id]
        encounter = d6._find_encounter_v1(registry, encounter_id)
        fixed, case, actionability = _compile_wave_v1(stage5_path=stage5,
            line_number=line_number, record=record, metadata=metadata,
            encounter=encounter, exact_build=exact_build, membership=membership)
        for hypothesis in buff_hypotheses:
            request = request_with_buff_hypothesis_v1(case.request, hypothesis)
            result.append(D15WaveScenarioV1(
                scenario_id=f"d15-{scenario_name}::{hypothesis}", wave_id=wave_id,
                buff_hypothesis=hypothesis, case=replace(case, request=request,
                                                       runtime=deepcopy(case.runtime)),
                fixed_case=replace(fixed, request=deepcopy(request)),
                actionability_contract=deepcopy(actionability),
                source_build_identity=deepcopy(exact_build["source_identity"])))
    return tuple(result)


def build_d15_adjacent_route_scenarios_v1(
        frozen_route_authority: Mapping[str, Any],
        *, buff_hypotheses: Sequence[str] = BUFF_HYPOTHESES,
) -> dict[str, CompiledResponsiveRouteNativeCaseV1]:
    """Retain the frozen 69 -> 70 native route and alter only raid buff context."""
    base = restore_native_route_case_authority_v1(frozen_route_authority["native_route_case"])
    if tuple(cell.wave_id for cell in base.route_program.cells) != (
            d6.PREDECESSOR_WAVE_ID, d6.SUCCESSOR_WAVE_ID):
        raise ValueError("D15 adjacent smoke requires the frozen wave69 -> wave70 route")
    return {hypothesis: replace(base, case=replace(base.case,
        request=request_with_buff_hypothesis_v1(base.case.request, hypothesis),
        runtime=deepcopy(base.case.runtime)))
        for hypothesis in buff_hypotheses}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage5", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--exact-build", type=Path, required=True)
    parser.add_argument("--frozen-route-authority", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    def read(path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))
    scenarios = build_d15_wave_scenarios_v1(stage5_path=args.stage5,
        metadata=read(args.metadata), exact_build=read(args.exact_build))
    routes = build_d15_adjacent_route_scenarios_v1(read(args.frozen_route_authority))
    bundle = {"schema": SCHEMA, "status": "D15_DEVELOPMENT_CASES_BUILT_NO_EXPERIMENT_EXECUTED",
        "standalone_cases": [scenario.frozen_case_v1() for scenario in scenarios],
        "adjacent_route_cases": {hypothesis: d6.serialize_native_route_case_v1(case,
            route_cooldown_schedule_id=d6.KOTS_SCHEDULE_ID) for hypothesis, case in routes.items()},
        "performance_comparison_authorized": False, "promotion_authorized": False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(bundle, ensure_ascii=False, allow_nan=False,
        sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({"schema": SCHEMA, "status": bundle["status"],
        "output": str(args.output), "standalone_cases": [row.summary_v1() for row in scenarios],
        "adjacent_route_buff_hypotheses": list(routes)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
