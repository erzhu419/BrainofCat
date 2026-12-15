from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.upper_kara_compact_encounter_model_v1 import (
    SCHEMA as COMPACT_SCHEMA,
    STATUS as COMPACT_STATUS,
)
from o2o_dps.upper_kara_target_universe_audit_v1 import (
    REGISTRY_DECLARED,
    SCHEMA as AUDIT_SCHEMA,
    STATUS as AUDIT_STATUS,
    UNRESOLVED_EXTRA_DAMAGED_HOSTILE,
)
from o2o_dps.upper_kara_trash_dynamic_v4_adapter_v1 import (
    GENERIC_SCHEMA as GENERIC_DYNAMIC_SCHEMA,
    OBSERVED_ONSET_UNTIL_SIM_DEATH,
    compile_resolved_nonboss_trash_dynamic_v4_case_v1,
)
from o2o_dps.upper_kara_trash_target_contract_v1 import (
    UpperKaraTrashTargetContractV1Error,
    build_upper_kara_nonboss_trash_actionability_contract_v1,
    resolve_upper_kara_nonboss_trash_target_universe_v1,
)


SOURCE = {
    "instance_id": "raid-1",
    "encounter_id": "single-trash-wave",
    "pull_ref": "raid-1:single-trash-wave",
}
GUID = "0xF13000F241276CB5"
ENTRY = 62017
OCCURRENCE = f"{SOURCE['pull_ref']}:{GUID}"


def _registry_and_audit() -> tuple[dict, dict]:
    encounter = {
        **SOURCE,
        "targets": [
            {
                "target_guid": GUID,
                "creature_entry_id": ENTRY,
                "occurrence_id": OCCURRENCE,
                "metadata_boss_flag": False,
            }
        ],
    }
    audit = {
        "schema": AUDIT_SCHEMA,
        "status": AUDIT_STATUS,
        "source": dict(SOURCE),
        "targets": [
            {
                "target_guid": GUID,
                "classification": REGISTRY_DECLARED,
                "display_name": "descriptive-only",
                "identity_evidence": {
                    "registry_creature_entry_id": ENTRY,
                    "metadata_creature_entry_id": ENTRY,
                },
                "owner_evidence": {
                    "metadata_owner_guid": None,
                    "owner_exactly_matches_metadata_player_guid": False,
                    "exclusion_basis": None,
                },
                "evidence": {
                    "present_in_external_reduction": True,
                    "activity": {"first_relevant_offset_ms": 25},
                    "death": {"offset_ms": 100},
                },
            }
        ],
        "summary": {"reduction_hostile_target_count": 1},
    }
    return encounter, audit


def _compact() -> dict:
    return {
        "schema": COMPACT_SCHEMA,
        "status": COMPACT_STATUS,
        "source": dict(SOURCE),
        "focal_player_guid": "player-fury",
        "targets": [
            {
                "occurrence_id": OCCURRENCE,
                "target_guid": GUID,
                "identity_kind": "REGISTRY_CREATURE_OCCURRENCE",
                "creature_entry_id": ENTRY,
                "hp_model": {
                    "kind": "OBSERVED_KILL_DAMAGE_BALANCE_POINT_HYPOTHESIS",
                    "point_health": 98630,
                    "positive_healing_received": 0,
                    "observed_max_health": None,
                },
                "armor_model": {
                    "kind": "EXPLICIT_SENSITIVITY_GRID",
                    "base_armor_hypotheses": [0, 1721],
                    "chronicle_observed_armor": None,
                },
                "attackability_model": {
                    "activity_windows": [
                        {"start_offset_ms": 25, "end_offset_ms": 100}
                    ],
                    "descriptive_outcome_proxy": True,
                },
                "team_kill_clock_model": {
                    "kind": "EXACT_ATTEMPT_BINNED_FOCAL_LEAVE_ONE_OUT",
                    "focal_player_guid": "player-fury",
                    "focal_positive_damage_removed": 100,
                    "leave_one_out_positive_damage": 98530,
                    "damage_bins": [
                        {
                            "start_offset_ms": 25,
                            "end_offset_ms_exclusive": 101,
                            "leave_one_out_positive_damage": 98530,
                        }
                    ],
                },
            }
        ],
        "scientific_boundaries": {"comparison_authorized": False},
    }


def _request() -> dict:
    return {
        "raid": {},
        "encounter": {
            "duration": 1,
            "targets": [
                {"id": 999, "name": "template", "level": 60, "stats": [0] * 35}
            ],
        },
        "simOptions": {"iterations": 1},
    }


def test_single_nonboss_registry_target_resolves_without_boss_framing() -> None:
    encounter, audit = _registry_and_audit()
    resolution = resolve_upper_kara_nonboss_trash_target_universe_v1(encounter, audit)
    contract = build_upper_kara_nonboss_trash_actionability_contract_v1(resolution)

    assert resolution["exact_registry_boss_guid"] is None
    assert resolution["gate"]["development_case_assembly_authorized"] is True
    assert resolution["gate"]["all_eligible_hostiles_are_exact_registry_creatures"] is True
    assert contract["full_environment_occurrence_ids"] == [OCCURRENCE]
    assert contract["direct_candidate_occurrence_ids"] == [OCCURRENCE]
    assert contract["collateral_candidate_occurrence_ids"] == [OCCURRENCE]
    assert contract["targets"][0]["policy_semantics"][
        "future_activity_or_death_used_for_target_permission"
    ] is False


def test_single_target_compiles_observed_onset_until_simulated_death() -> None:
    encounter, audit = _registry_and_audit()
    contract = build_upper_kara_nonboss_trash_actionability_contract_v1(
        resolve_upper_kara_nonboss_trash_target_universe_v1(encounter, audit)
    )
    case = compile_resolved_nonboss_trash_dynamic_v4_case_v1(
        _compact(),
        contract,
        _request(),
        selected_armor_by_occurrence_id={OCCURRENCE: 1721},
        horizon_ms=250,
        target_level=63,
        attackability_mode=OBSERVED_ONSET_UNTIL_SIM_DEATH,
    )

    assert case.receipt["schema"] == GENERIC_DYNAMIC_SCHEMA
    assert case.receipt["native_target_count"] == 1
    assert case.receipt["direct_target_indexes"] == [0]
    assert case.receipt["collateral_target_indexes"] == [0]
    assert case.dynamic_config.target_health[0].maximum_health == 98630
    assert case.dynamic_config.target_health[0].current_health == 98630
    assert case.dynamic_config.effective_armor_events[0].effective_armor == 1721
    assert [
        (row.time_ms, row.target_index, row.attackable)
        for row in case.dynamic_config.attackability_events
    ] == [(0, 0, False), (25, 0, True)]
    assert case.receipt["scientific_boundaries"][
        "observed_activity_end_closes_simulator_attackability"
    ] is False
    assert case.receipt["scientific_boundaries"]["comparison_authorized"] is False


def test_future_descriptive_timing_does_not_change_generic_target_permission() -> None:
    encounter, audit = _registry_and_audit()
    first = build_upper_kara_nonboss_trash_actionability_contract_v1(
        resolve_upper_kara_nonboss_trash_target_universe_v1(encounter, audit)
    )
    audit["targets"][0]["evidence"]["activity"]["first_relevant_offset_ms"] = 999999
    audit["targets"][0]["evidence"]["death"]["offset_ms"] = 1
    second = build_upper_kara_nonboss_trash_actionability_contract_v1(
        resolve_upper_kara_nonboss_trash_target_universe_v1(encounter, audit)
    )
    assert second["direct_candidate_occurrence_ids"] == first[
        "direct_candidate_occurrence_ids"
    ]


@pytest.mark.parametrize("kind", ["boss", "extra"])
def test_boss_flag_or_eligible_extra_blocks_generic_contract(kind: str) -> None:
    encounter, audit = _registry_and_audit()
    if kind == "boss":
        encounter["targets"][0]["metadata_boss_flag"] = True
    else:
        extra = deepcopy(audit["targets"][0])
        extra["target_guid"] = "0xF13000F242276CB4"
        extra["classification"] = UNRESOLVED_EXTRA_DAMAGED_HOSTILE
        audit["targets"].append(extra)
    resolution = resolve_upper_kara_nonboss_trash_target_universe_v1(encounter, audit)
    assert resolution["gate"]["development_case_assembly_authorized"] is False
    with pytest.raises(UpperKaraTrashTargetContractV1Error):
        build_upper_kara_nonboss_trash_actionability_contract_v1(resolution)
