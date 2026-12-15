from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from o2o_dps.offline_wave_feedback_fragments_v1 import FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1
from o2o_dps.sim_bridge import ActionRef
from scripts import development_offline_route_d15_standalone_smoke_v1 as smoke


BT, WW, EXECUTE = (ActionRef(spell_id=spell) for spell in (23894, 1680, 20662))


def _guide(action=BT, index=0):
    fragment = FeedbackFragmentV1(f"donor-{index}", gcd_rules=(GuardedActionV1(action),))
    program = FragmentWaveProgramV1(f"donor-program-{index}", (fragment,), fragment)
    return {"candidate_id": program.program_id, "program": program.to_dict(),
            "source_guide": {"player_guid": f"player-{index}"}}


@dataclass
class _Scenario:
    scenario_id: str
    wave_id: str
    buff_hypothesis: str
    starting_rage: int = 100

    @property
    def case(self):
        return SimpleNamespace(request={"raid": {"parties": [{"players": [{
            "warrior": {"options": {"startingRage": self.starting_rage}}}]}]}})

    @property
    def occurrence_index_registry(self):
        return (SimpleNamespace(target_index=0, target_guid=f"target-{self.wave_id}"),)

    def frozen_case_v1(self):
        return {"scenario_id": self.scenario_id, "request": self.case.request,
                "target_guid": self.occurrence_index_registry[0].target_guid}


def test_guide_selection_is_source_order_with_no_scores_or_execute_only_opening():
    candidates = [_guide(EXECUTE, 0), _guide(WW, 1), _guide(BT, 2), _guide(BT, 3)]
    chosen = smoke.select_standalone_guides_v1({"parent_manifests": candidates})
    assert [row["candidate_id"] for row in chosen] == ["donor-program-1", "donor-program-2"]
    assert all("source_guide" in row for row in chosen)
    with pytest.raises(ValueError, match="pre-execute"):
        smoke.select_standalone_guides_v1({"parent_manifests": candidates[:1]})


def test_each_wave_context_freezes_its_own_registry_and_build_before_lanes(monkeypatch):
    frozen = []

    def freeze(case, **kwargs):
        frozen.append((case, kwargs))
        return {smoke.CAT: SimpleNamespace(program_id=f"cat-{case['scenario_id']}")}

    monkeypatch.setattr(smoke, "freeze_native_inventory_baseline_programs_from_named_route_v1", freeze)
    scenarios = [_Scenario(f"{wave}-{buff}", wave, buff)
                 for wave in ("one", "two", "three", "four") for buff in smoke.BUFF_HYPOTHESES]
    pools = {wave: {"parent_manifests": [_guide(BT), _guide(WW, 1)]} for wave in ("one", "two", "three", "four")}
    lanes = smoke.build_standalone_lanes_v1(scenarios, pools_by_wave_id=pools,
        metadata={"same": "metadata"}, exact_build={"same": "build"}, metadata_artifact_identity="existing",
        deployed_runtime_binding={"same": "manual burst"})
    assert len(lanes) == 24 and len(frozen) == 8
    assert len({row[0]["scenario_id"] for row in frozen}) == 8
    assert all(row[1]["deployed_runtime_binding"] == {"same": "manual burst"} for row in frozen)
    assert all(lanes[index].imported_program is not None for index in range(0, 24, 3))
    assert all(lanes[index].guide_manifest is not None for index in range(1, 24, 3))


def test_uncontrolled_start_is_not_silently_relabelled_100_rage(monkeypatch):
    monkeypatch.setattr(smoke, "freeze_native_inventory_baseline_programs_from_named_route_v1",
                        lambda *args, **kwargs: pytest.fail("wrong-start case must not freeze"))
    with pytest.raises(ValueError, match="100 starting rage"):
        smoke.build_standalone_lanes_v1([_Scenario("wrong", "wave", smoke.BUFF_HYPOTHESES[0], 0)],
            pools_by_wave_id={}, metadata={}, exact_build={}, metadata_artifact_identity="existing",
            deployed_runtime_binding={})


def test_node_runner_can_rerun_only_warm_lanes_without_overwriting_original_evidence(monkeypatch, tmp_path):
    waves = ("one", "two", "three", "four")
    preparation = {"stage5_paths": ["node/stage5.gz"], "source_authority_filename": "authority.json",
                   "pools_by_wave_id": {wave: {"parent_manifests": [_guide(), _guide(WW, 1)]}
                                        for wave in waves}}
    metadata, exact_build = {"metadata": "same"}, {"build": "same"}
    reads = {smoke.PREPARATION_FILENAME: preparation, "authority.json": {},
             "metadata.json": metadata, "build.json": exact_build}
    monkeypatch.setattr(smoke.remote, "RUNTIME", str(tmp_path))
    monkeypatch.setattr(smoke, "_read", lambda path: reads[path.name])
    monkeypatch.setattr(smoke.common, "smoke_args_v1", lambda *args: SimpleNamespace(
        metadata="metadata.json", exact_build="build.json", deployed_runtime_binding="binding.json"))
    monkeypatch.setattr(smoke, "load_deployed_contra_runtime_binding_v1", lambda path: {})
    monkeypatch.setattr(smoke, "freeze_native_inventory_baseline_programs_from_named_route_v1",
                        lambda case, **kwargs: {smoke.CAT: SimpleNamespace(program_id="cat")})
    seen = {}

    def scenarios(**kwargs):
        seen["scenario_args"] = kwargs
        return tuple(_Scenario(f"{wave}-{buff}", wave, buff)
                     for wave in waves for buff in kwargs["buff_hypotheses"])

    monkeypatch.setattr(smoke, "build_d15_wave_scenarios_v1", scenarios)
    monkeypatch.setattr(smoke.multiprocessing, "get_context", lambda name: name)

    class Pool:
        def __init__(self, **kwargs):
            seen["pool_args"] = kwargs

        def __enter__(self):
            seen["evidence_dir"] = smoke._CONTEXT.evidence_dir
            return self

        def __exit__(self, *args):
            return False

        def submit(self, function, index):
            return SimpleNamespace(result=lambda: {"lane_index": index})

    monkeypatch.setattr(smoke, "ProcessPoolExecutor", Pool)
    result = smoke.run_standalone_smoke_on_node_v1(buff_hypotheses=(smoke.NORMAL_SHOUT,))
    assert seen["scenario_args"] == {"stage5_path": "node/stage5.gz", "metadata": metadata,
                                    "exact_build": exact_build, "buff_hypotheses": (smoke.NORMAL_SHOUT,)}
    assert result["buff_hypotheses"] == [smoke.NORMAL_SHOUT]
    assert result["real_wave_count"] == result["scenario_count"] == 4
    assert result["native_lane_count"] == 12
    assert seen["pool_args"] == {"max_workers": 4, "mp_context": "fork"}
    assert seen["evidence_dir"].name == "d15-standalone-private-aura-corrected-node-evidence"
    assert smoke._CONTEXT is None


def _result(tmp_path, *, warm=False):
    scenario = _Scenario("scenario", "wave", smoke.NORMAL_SHOUT if warm else smoke.BUFF_HYPOTHESES[0])
    receipt = {"kind": "TERMINAL_GCD", "decision_index": 0, "state_time_ms": 1, "action": BT.to_wire()}
    hits = [{"time_ms": time, "target_index": 0, "action": BT.to_wire(), "outcome": outcome,
             "status": "APPLIED" if damage else "NO_DAMAGE", "applied_damage": damage}
            for time, outcome, damage in ((100, "HIT", 200), (200, "DODGE", 0))]
    state = {"power": {"current": 100}, "auras": [
        {"action": smoke.SHOUT.to_wire(), "remaining_ms": -1}] if warm else []}
    return smoke.compact_standalone_lane_v1(scenario=scenario,
        lane=smoke._LaneV1(0, "donor", guide_manifest=_guide()),
        outcome=SimpleNamespace(receipts=[receipt], status=SimpleNamespace(value="COMPLETE"), elapsed_ms=6109),
        observations=[{"state": state, "selected_native_target_index": 0}], damage_capture={"receipts": hits},
        session=SimpleNamespace(domain_fallback_calls=0, audit_events=[]), evidence_path=tmp_path / "native.json")


def test_compact_receipt_counts_native_acceptance_and_hit_outcomes_not_macro_presses(tmp_path):
    result = _result(tmp_path)
    assert result["accepted_lane_counts"] == {"TERMINAL_GCD": 1}
    assert result["actual_damage_event_count"] == 2
    assert result["actual_damage_outcome_counts"] == {"HIT": 1, "DODGE": 1}
    assert result["landed_hit_counts_by_action"] == {"spell:23894:tag:0": 1}
    assert result["first_accepted_actions"][0]["native_target_index"] == 0
    assert result["performance_comparison_authorized"] is False
    assert "receipts" not in result and "observations" not in result
    smoke.validate_standalone_lane_v1(result, independent=True)


def test_warm_aura_requires_native_presence_and_no_wasted_shout(tmp_path):
    result = _result(tmp_path, warm=True)
    smoke.validate_standalone_lane_v1(result, independent=True)
    result["initial_battle_shout_aura_remaining_ms"] = []
    with pytest.raises(RuntimeError, match="initial native aura"):
        smoke.validate_standalone_lane_v1(result, independent=True)
    result["initial_battle_shout_aura_remaining_ms"] = [-1]
    result["accepted_battle_shout_count"] = 1
    with pytest.raises(RuntimeError, match="unnecessarily recast"):
        smoke.validate_standalone_lane_v1(result, independent=True)


@pytest.mark.parametrize("field,value,reason", [
    ("status", "INVALID", "did not finish"),
    ("domain_fallback_calls", 1, "out-of-wave fallback"),
    ("accepted_lane_counts", {}, "no native GCD"),
    ("actual_damage_event_count", 0, "native damage stream"),
    ("controller", "CAT", "source controller"),
])
def test_incomplete_native_implementation_receipt_is_not_accepted(tmp_path, field, value, reason):
    result = _result(tmp_path)
    result[field] = value
    with pytest.raises(RuntimeError, match=reason):
        smoke.validate_standalone_lane_v1(result, independent=True)
