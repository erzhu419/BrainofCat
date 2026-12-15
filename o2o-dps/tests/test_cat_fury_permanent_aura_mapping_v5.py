from copy import deepcopy
from dataclasses import replace
import math
from types import SimpleNamespace

import pytest

from o2o_dps import fury_full_policy_rollout_v2 as frozen
from o2o_dps.cat_fury_full_policy_readiness_v4 import CatFuryFullPolicyAdapterV4
from o2o_dps.cat_fury_full_policy_rollout_v5 import CatFurySimulatorInputsV5, _cat_state_mapper
from o2o_dps.offline_route_baseline_program_v1 import CAT, ImportedBaselineWaveProgramSessionV1
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from tests.test_fury_dynamic_target_semantics_v4 import request_v4
from tests.test_fury_full_policy_rollout_v4 import _DynamicV2FullBridge
from test_offline_route_baseline_program_v1 import _fixture


SHOUT = ActionRef(spell_id=25289)
TARGET = {"target_index": 0, "target_health_pct": 100, "target_max_health": 200,
          "target_classification": "worldboss", "target_name": "Target 0",
          "target_distance_yards": 3}


def _map(auras):
    bridge = _DynamicV2FullBridge()
    state = bridge._state()
    state["auras"] = deepcopy(auras)
    original = deepcopy(state)
    request, available = request_v4(), bridge.actions()
    controls = SimpleNamespace(used_locators=(), autoattack_active=True)
    mapped = _cat_state_mapper(controls, CatFurySimulatorInputsV5())(
        state, available, request, TARGET, last_gcd_action="")
    assert state == original
    return mapped, frozen._combat_state(state, available, request, TARGET, last_gcd_action="")


def test_native_permanent_shout_is_active_nonexpiring_without_recast_or_raw_state_mutation():
    mapped, _ = _map([{"action": SHOUT.to_wire(), "label": "Battle Shout",
                      "remaining_ms": -1, "stacks": 0}])
    assert mapped.combat.has_battle_shout
    assert math.isfinite(mapped.combat.battle_shout_remaining_s)
    assert mapped.combat.battle_shout_remaining_s > 5
    proposal = CatFuryFullPolicyAdapterV4().propose(mapped)
    assert not any(sink.channel == "gcd" and sink.value == "战斗怒吼"
                   for sink in proposal.raw_sink_order)


@pytest.mark.parametrize("auras", [[],
    [{"label": "Battle Shout", "remaining_ms": 3500, "stacks": 0}],
    [{"label": "Battle Shout", "remaining_ms": 600000, "stacks": 0}],
    [{"label": "Battle Shout", "remaining_ms": 0, "stacks": 0}],
])
def test_finite_and_absent_aura_mapping_exactly_preserves_frozen_source_observation(auras):
    mapped, prior = _map(auras)
    assert mapped.combat == prior


def test_no_shout_permanent_stance_and_proc_trigger_auras_do_not_change_source_decision():
    mapped, prior = _map([
        {"label": "Berserker Stance", "remaining_ms": -1, "stacks": 0},
        {"label": "Flurry Trigger", "remaining_ms": -1, "stacks": 0},
        {"label": "Flurry", "remaining_ms": 1000, "stacks": 3},
    ])
    assert mapped.combat == prior
    adapter = CatFuryFullPolicyAdapterV4()
    assert adapter.propose(mapped).raw_sink_order == adapter.propose(replace(mapped, combat=prior)).raw_sink_order


@pytest.mark.parametrize("remaining,expected_shout", [(-1, False), (600000, False), (None, True)])
def test_imported_cat_baseline_uses_the_same_corrected_source_observation(remaining, expected_shout):
    program, wave, observation, available = _fixture(CAT)
    state = deepcopy(observation.state)
    state["auras"] = [row for row in state.get("auras", [])
                      if row.get("label") != "Battle Shout"]
    if remaining is not None:
        state["auras"].append({"action": SHOUT.to_wire(), "label": "Battle Shout",
                                "remaining_ms": remaining, "stacks": 0})
    native = deepcopy(state)
    observation = replace(observation, state=state)
    available = (*available, AvailableAction(99, SHOUT, "Battle Shout", True, 0, True))
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    decision = session(observation, available)
    assert (decision.gcd_action == SHOUT) is expected_shout
    assert state == native
