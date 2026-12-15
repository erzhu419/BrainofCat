from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import gzip
import json

import pytest

from o2o_dps.upper_kara_resolved_dynamic_v4_adapter_v1 import (
    ResolvedDynamicLoadV4, ResolvedDynamicTargetIndexV1,
)
from o2o_dps.upper_kara_trash_dynamic_v4_adapter_v1 import (
    CompiledResolvedTrashDynamicV4CaseV1,
)
from scripts import development_offline_route_d15_scenarios_v1 as builder
from test_offline_route_authority_runtime_v1 import (
    FURY, MAGE, _case, _compiled_and_authority,
)


def _standalone(wave_id: str, *, count: int = 3, duration_ms: int = 17_000):
    guids = tuple(f"mob-{index}" for index in range(count))
    case = _case(wave_id, guids, duration_ms=duration_ms,
        actors=({"player_guid": FURY, "class": "WARRIOR", "spec_key": "FURY"},
                {"player_guid": MAGE, "class": "MAGE", "spec_key": "FIRE"}))
    request = deepcopy(case.request)
    request["raid"]["buffs"] = {"markOfTheWild": "TristateEffectRegular",
                                 "battleShout": "TristateEffectImproved"}
    player = request["raid"]["parties"][0]["players"][0]
    player["talentsString"] = "source-fury"
    player["warrior"] = {"options": {"startingRage": 100,
                                    "stance": "WarriorStanceBerserker"}}
    case = replace(case, request=request)
    rows = tuple(ResolvedDynamicTargetIndexV1(index, f"occ-{index}", guid,
        "CREATURE_GUID", 123) for index, guid in enumerate(guids))
    fixed = CompiledResolvedTrashDynamicV4CaseV1(request=deepcopy(request),
        dynamic_config=case.dynamic_config, dynamic_load=ResolvedDynamicLoadV4(case.dynamic_config),
        occurrence_index_registry=rows, team_only_sidecar=(),
        observation_provider=lambda snapshot: {}, receipt={"source": {"wave_id": wave_id}})
    actionability = {"full_environment_occurrence_ids": [row.occurrence_id for row in rows],
                     "gate": {"exact_nonboss_registry_hostiles": True}}
    return fixed, case, actionability


def _exact_build(request):
    return {"request": deepcopy(request), "historical_runtime_executable": True,
        "source_identity": {"instance_id": builder.d6.INSTANCE_ID,
            "player_guid": builder.d6.FOCAL_GUID, "build_segment_id": "segment-0042"},
        "source_valid_from": {"encounter_id": builder.d6.PREDECESSOR_ENCOUNTER_ID}}


def _write_stage5(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def _selected_rows():
    return [{"wave": {"wave_id": f"{encounter}:external-v2-wave:1",
                      "instance_id": builder.d6.INSTANCE_ID}}
            for _, encounter in builder.WAVE_SPECS]


@pytest.mark.parametrize("hypothesis,shout", [
    (builder.NO_SHOUT, None), (builder.NORMAL_SHOUT, "TristateEffectRegular")])
def test_buff_hypothesis_changes_only_declared_shout(hypothesis, shout):
    _, case, _ = _standalone("test-wave")
    original = deepcopy(case.request)
    changed = builder.request_with_buff_hypothesis_v1(original, hypothesis)
    assert changed["raid"]["buffs"].get("battleShout") == shout
    assert changed["raid"]["buffs"]["markOfTheWild"] == "TristateEffectRegular"
    assert changed["raid"]["parties"] == original["raid"]["parties"]
    assert original["raid"]["buffs"]["battleShout"] == "TristateEffectImproved"
    changed["raid"]["parties"][0]["players"][0]["equipment"]["items"][0]["id"] = 999
    assert original["raid"]["parties"][0]["players"][0]["equipment"]["items"][0]["id"] == 1


def test_invalid_buff_context_is_not_silently_mapped():
    with pytest.raises(ValueError, match="unsupported D15 buff hypothesis"):
        builder.request_with_buff_hypothesis_v1({"raid": {}}, "historical-guessed-shout")


def test_stage5_selects_four_records_and_stops_before_unused_suffix(tmp_path):
    path = tmp_path / "stage5.jsonl.gz"
    wrong_instance = deepcopy(_selected_rows()[0])
    wrong_instance["wave"]["instance_id"] = "other-instance"
    _write_stage5(path, [wrong_instance, *_selected_rows()])
    with gzip.open(path, "at", encoding="utf-8") as handle:
        handle.write("unused-non-json-suffix\n")
    selected = builder._selected_records_v1(path)
    assert len(selected) == 4
    assert sorted(row[0] for row in selected.values()) == [2, 3, 4, 5]


def test_stage5_missing_selected_wave_is_reported(tmp_path):
    path = tmp_path / "stage5.jsonl.gz"
    _write_stage5(path, _selected_rows()[:-1])
    with pytest.raises(ValueError, match="873514b5"):
        builder._selected_records_v1(path)


def test_builder_returns_distinct_wave_registry_and_isolated_buff_runtime(tmp_path, monkeypatch):
    path = tmp_path / "stage5.jsonl.gz"
    _write_stage5(path, _selected_rows())
    encounters = [{"encounter_id": encounter, "duration_ms": 7_000 + index * 10_000}
                  for index, (_, encounter) in enumerate(builder.WAVE_SPECS)]
    registry = {"instances": [{"instance_id": builder.d6.INSTANCE_ID,
                               "encounters": encounters}]}
    monkeypatch.setattr(builder, "build_route_wave_registry_v1", lambda metadata: registry)
    compiled_calls = []
    def compile_wave(**kwargs):
        compiled_calls.append(kwargs)
        return _standalone(kwargs["record"]["wave"]["wave_id"],
            count=len(compiled_calls), duration_ms=kwargs["encounter"]["duration_ms"])
    monkeypatch.setattr(builder, "_compile_wave_v1", compile_wave)
    _, template, _ = _standalone("source-wave")
    scenarios = builder.build_d15_wave_scenarios_v1(stage5_path=path,
        metadata={"units": {}, "players": {}}, exact_build=_exact_build(template.request))
    assert len(compiled_calls) == 4
    assert len(scenarios) == 8
    assert [row.summary_v1()["target_count"] for row in scenarios] == [1, 1, 2, 2, 3, 3, 4, 4]
    assert [row.summary_v1()["horizon_ms"] for row in scenarios][::2] == [7_000, 17_000, 27_000, 37_000]
    first, second = scenarios[:2]
    assert first.case.runtime is not second.case.runtime
    first.case.runtime.health["mob-0"] = 1
    assert second.case.runtime.health["mob-0"] == 9_000
    assert first.case.request["raid"]["parties"] == second.case.request["raid"]["parties"]
    summary = second.summary_v1()
    assert summary["controlled_player_reset"]["historical_raid_carry_claimed"] is False
    assert summary["performance_comparison_authorized"] is False
    assert summary["actionability"]["target_search_authorized"] is False
    wire = second.frozen_case_v1()
    json.dumps(wire, allow_nan=False)
    assert wire["occurrence_index_registry"][0]["target_guid"] == "mob-0"
    assert wire["request"]["encounter"]["targets"][0]["name"] == "mob-0"
    assert wire["dynamic_config"]["background_damage_events"] == []
    assert "exact_trace" not in wire
    assert wire["summary"]["buff_provenance"] == "EXPLICIT_DEVELOPMENT_RAID_CONTEXT_NOT_OBSERVED"


def test_compile_wave_uses_generic_registry_horizon_and_native_introductions(monkeypatch, tmp_path):
    fixed, response, actionability = _standalone("test-wave", count=4, duration_ms=31_000)
    record = {"wave": {"wave_id": "test-wave"}}
    calls = {}
    monkeypatch.setattr(builder.reducer, "_reduce_record", lambda *args, **kwargs: {"reduced": True})
    monkeypatch.setattr(builder, "audit_upper_kara_target_universe_v1", lambda *args, **kwargs: {})
    monkeypatch.setattr(builder, "resolve_upper_kara_nonboss_trash_target_universe_v1", lambda *args: {})
    monkeypatch.setattr(builder, "build_upper_kara_nonboss_trash_actionability_contract_v1", lambda *args: actionability)
    monkeypatch.setattr(builder, "build_compact_encounter_development_model_v1", lambda *args, **kwargs: {})
    def compile_fixed(*args, **kwargs):
        calls.update(kwargs)
        return fixed
    monkeypatch.setattr(builder, "compile_resolved_nonboss_trash_dynamic_v4_case_v1", compile_fixed)
    monkeypatch.setattr(builder, "compile_responsive_trash_case_v1", lambda *args, **kwargs: response)
    compiled_fixed, case, contract = builder._compile_wave_v1(stage5_path=tmp_path / "stage5.gz",
        line_number=2, record=record, metadata={"units": {}, "players": {}},
        encounter={"duration_ms": 31_000}, exact_build={"request": response.request}, membership={})
    assert calls["horizon_ms"] == 31_000
    assert calls["selected_armor_by_occurrence_id"] == {f"occ-{index}": builder.d6.SELECTED_ARMOR for index in range(4)}
    assert calls["attackability_mode"] == builder.OBSERVED_ONSET_UNTIL_SIM_DEATH
    assert compiled_fixed is fixed
    assert contract is actionability
    assert case.runtime.authoritative_target_introduction is True
    assert case.runtime.health == {f"mob-{index}": 9_000 + index for index in range(4)}
    assert case.receipt["target_introduction_source"] == "LIVE_NATIVE_ATTACKABILITY"


def test_adjacent_cases_preserve_frozen_route_owned_cooldown_plan():
    source, authority = _compiled_and_authority()
    source_authority = deepcopy(authority)
    variants = builder.build_d15_adjacent_route_scenarios_v1({"native_route_case": authority})
    assert tuple(variants) == builder.BUFF_HYPOTHESES
    for hypothesis, compiled in variants.items():
        assert compiled.route_program.to_dict() == source.route_program.to_dict()
        assert compiled.route_gates.to_wire() == source.route_gates.to_wire()
        assert compiled.actor_lifecycle.to_wire() == source.actor_lifecycle.to_wire()
        assert compiled.case.dynamic_config.to_wire() == source.case.dynamic_config.to_wire()
        assert compiled.case.request["raid"]["buffs"].get("battleShout") == (
            "TristateEffectRegular" if hypothesis == builder.NORMAL_SHOUT else None)
    assert variants[builder.NO_SHOUT].case.runtime is not variants[builder.NORMAL_SHOUT].case.runtime
    assert authority == source_authority
