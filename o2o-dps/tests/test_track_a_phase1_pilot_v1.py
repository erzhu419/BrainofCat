"""The smoke panel always executes the pinned native binary, without saved scores."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
from itertools import product
import json
from pathlib import Path

import pytest

from o2o_dps.sim_bridge import AvailableAction
from o2o_dps.sim_bridge_dynamic_v6 import ROUTE_GATE_APPLIED, SimulatorBridgeDynamicV6
from o2o_dps.track_a_historical_build_v1 import build_track_a_historical_v1
from o2o_dps.track_a_mvp_scenarios_v1 import CausalMEOccurrenceQueueV1, CausalMETriggerV1, get_scenario
from o2o_dps.track_a_native_capabilities_v1 import NATIVE_ACTION_REFS, TrackAStateV1
from o2o_dps.track_a_phase1_control_v1 import Controller, Plan, PRIOR_SEED, Probes, profile_for, route_card
from o2o_dps.track_a_phase1_environment_v1 import STOCK, build_scene
from o2o_dps.track_a_phase1_pilot_v1 import (
    DEFAULT_PROBES, LANES, PROBES, SCENARIOS, _PilotSession, _lane, reduce_shards, render_report,
    run_shard, validate_shard,
)
from scripts.development_track_a_phase1_worker_v1 import read_verified

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64"
SEEDS = (2026121501, 2026121502)


def _live(pair):
    return run_shard(*pair, bridge=BRIDGE)


@pytest.fixture(scope="module")
def panel():
    # Each shard owns a separate v29 process. Parallelize the independent
    # shards locally, never the eight lanes within an HPC worker.
    with ProcessPoolExecutor(max_workers=5) as pool:
        return list(pool.map(_live, product(SCENARIOS, SEEDS)))


def test_frozen_scenes_and_leave_one_out_pacing():
    assert LANES == ("L1_native_cat", "L2_native_contra", "L3_me_cat", "L4_me_contra",
                     "L5_mo_cat", "L6_mo_contra", "L7_probe_cat", "L8_probe_contra")
    assert PROBES == ("H1", "H2", "H3", "H4", "H5")
    assert DEFAULT_PROBES == ("H1", "H3")
    for sid in ("S4", "S5", "S6"):
        sc = get_scenario(sid)
        wave, = sc["waves"]
        scene = build_scene(sc)
        for row in scene.build.target_registry:
            t = next(t for t in wave["targets"] if t["guid"] == row.guid)
            assert row.classification == t["classification"]
            events = [e for e in scene.build.dynamic.background_damage_events
                      if e.target_index == row.target_index and e.time_ms <= t["slain_ms"]]
            assert all(e.time_ms > t["arrival_ms"] for e in events)
            assert sum(e.damage for e in events) == pytest.approx(t["hp_point"] - t["focal_damage"])
    dynamic = build_scene(get_scenario("S4")).build.dynamic
    assert [e.time_ms for e in dynamic.attackability_events if e.attackable] == [253, 503, 1285, 1693]
    boss = build_scene(get_scenario("S5")).build
    assert boss.manual_sunder_masked and not any(boss.request["raid"]["debuffs"].values())
    ramp = {e.time_ms: e.effective_armor for e in boss.dynamic.effective_armor_events}
    assert ramp[11303] == ramp[11302] - 1700
    assert ramp[41322] == ramp[28960] + 1700
    assert ramp[51064] == ramp[41322] - 5 * 450


def test_planner_card_excludes_future_outcomes_and_recorded_clocks():
    scenario = get_scenario("R1-B")
    cards = route_card(scenario)
    for wave in scenario["waves"]:
        for key in ("start_ms", "duration_ms", "end_ms", "route_start_ms", "targets", "focal_damage",
                    "raid_damage_trajectory", "armor_debuff_ramp"):
            del wave[key]
    assert route_card(scenario) == cards
    assert cards[-1].size == 1  # no foreknowledge of the boss summons
    with pytest.raises(ValueError, match="seed"):
        run_shard("S4", PRIOR_SEED, BRIDGE)


def test_live_v29_80_paired_runs_and_dps_table(panel):
    summary = reduce_shards(panel)
    assert summary["run_count"] == 80 and summary["technical_invalids"] == 0
    assert summary["seeds"] == list(SEEDS)
    assert summary["probe_ids"] == ["H1", "H3"]
    print("\nScenario", *[k[:2] for k in LANES], "shard seconds")
    for sid, section in summary["scenarios"].items():
        pair = [s for s in panel if s["scenario_id"] == sid]
        assert len(pair) == 2
        print(sid, *(round(section["lanes"][k]["mean_dps"], 2) for k in LANES),
              *[s["wall_seconds"] for s in pair])
        for shard in pair:
            assert shard["gate1"] == "PASS" and shard["gate1_lanes"] == list(LANES)
            assert shard["probe_ids"] == summary["probe_ids"]
            assert shard["execution_mode"] == section["execution_mode"]
            assert len(json.dumps(shard, separators=(",", ":"))) < 32_000
            assert shard["initial_stock"] == STOCK
            assert shard["initial_cooldown_offsets_ms"] == (
                get_scenario(sid)["initial_cooldown_offsets_ms"] if sid.startswith("R") else {})
            assert shard["permissions"]["sweeping_strikes"] == (sid != "S5")
            for lane, row in shard["lanes"].items():
                assert row["probe_ids"] == (["H1", "H3"] if lane in LANES[6:] else [])
                receipt = shard["gate1_receipts"][lane]
                assert receipt["permissions"] == shard["permissions"]
                assert receipt["owner_macro"] == row["owner_macro"]
                assert receipt["armor_ownership"] == ("empirical_events" if sid == "S5" else "native")
                assert receipt["execution_mode"] == shard["execution_mode"]
                assert row["technical_invalids"] == 0 and row["clear"] and row["completed"]
                assert row["total_damage"] == pytest.approx(sum(row["skill_damage"].values()))
                assert row["dps"] == pytest.approx(row["total_damage"] * 1000 / row["duration_ms"])
                uses = row["activation_ms"]
                assert all(len(uses.get(key, [])) <= stock for key, stock in STOCK.items())
                assert row["actions"]["rage_decay"] == 0
                if sid == "S4":
                    assert {"sweeping_strikes", "trinket_slot_13", "mighty_rage_potion",
                            "goblin_sapper_charge", "death_wish"} <= uses.keys()
                    if "_me_" in lane:
                        assert len(uses["sweeping_strikes"]) == 1 and uses["sweeping_strikes"][0] >= 3579
                        assert len(uses["trinket_slot_13"]) == 1 and uses["trinket_slot_13"][0] >= 9503
                if sid == "S5":
                    assert shard["manual_sunder_masked"] and not row["actions"].get("sunder_armor")
                    assert 49_000 <= row["boss_execute_ms"][0] <= 56_000
                if sid == "S6":
                    assert 70_000 <= row["boss_execute_ms"][0] <= 76_000
                if sid == "R1-B":
                    assert shard["execution_mode"] == "continuous_native_death_gates"
                    assert len(row["pulls_ms"]) == 6 and not row["carry"]
                    assert all(t >= 42269 for t in uses.get("bloodrage", ()))
                    assert all(t >= 32129 for t in uses.get("trinket_slot_13", ()))
                    assert "recklessness" not in uses and "goblin_sapper_charge" not in uses
                if sid == "R1-A":
                    assert shard["execution_mode"] == "continuous_native_death_gates_static_boss_gear"
                    assert len(row["pulls_ms"]) == 5 and not row["carry"]
                    assert receipt["trinkets"] == [23206, 23041]
                    assert "trinket_slot_13" not in uses
                for key, cd in (("death_wish", 180000), ("bloodrage", 60000), ("sweeping_strikes", 30000),
                                ("juju_flurry", 60000), ("mighty_rage_potion", 120000)):
                    times = uses.get(key, [])
                    assert all(b - a >= cd for a, b in zip(times, times[1:]))
    report = render_report(summary)
    assert "95% CI" in report and "`probe_ids` H1, H3" in report
    assert 'execution_mode = "continuous_native_death_gates_static_boss_gear"' in report
    for row in summary["overall"]["lanes"].values():
        assert row["completed_count"] == row["clear_count"] == 10
        for base in LANES[:2]:
            pair = row["paired"][base]["dps"]
            assert pair["wins"] + pair["ties"] + pair["losses"] == 2
            assert 0 <= pair["p_value"] <= 1
            assert pair["ci95"][0] <= pair["mean_delta"] <= pair["ci95"][1]


def test_fail_closed_before_reduction(panel):
    for field, value in (("gate1", "FAIL"), ("build_hash", "0" * 64), ("initial_stock", {}),
                         ("probes", []), ("technical_invalids", 1)):
        with pytest.raises(ValueError):
            reduce_shards([{**panel[0], field: value}, *panel[1:]])
    bad = deepcopy(panel[0])
    bad["lanes"][LANES[-1]]["technical_invalids"] = 1
    with pytest.raises(ValueError):
        validate_shard(bad, bad["scenario_id"], bad["seed"])
    with pytest.raises(ValueError, match="Incomplete"):
        reduce_shards(panel[:-1])
    with pytest.raises(ValueError, match="duplicate"):
        reduce_shards(panel + panel[:1])


def test_empty_probe_delegation_is_exact_live_v29(panel):
    ablated = run_shard("S4", SEEDS[0], BRIDGE, lanes=LANES[6:], probes=())
    for expert, probe in zip(LANES[4:6], LANES[6:]):
        assert panel[0]["lanes"][expert] == ablated["lanes"][probe]


@pytest.mark.parametrize("sid, earliest", [("S4", 5111), ("S6", 73109)])
def test_live_me_bloodrage_obeys_single_expert_occurrence(panel, sid, earliest):
    for shard in panel:
        if shard["scenario_id"] == sid:
            for lane in LANES[2:4]:
                row = shard["lanes"][lane]
                assert "bloodrage" in row["owner_macro"]
                times = row["activation_ms"].get("bloodrage", [])
                assert len(times) <= 1 and all(t >= earliest for t in times)
                if shard["seed"] == SEEDS[0]:
                    assert len(times) == 1


@pytest.mark.parametrize("expert", [True, False], ids=["M_E", "M_O"])
@pytest.mark.parametrize("approved", [True, False])
def test_live_sweeping_bridge_requires_and_consumes_bloodrage_approval(expert, approved):
    trigger = CausalMETriggerV1(11, 2687, None, 0 if approved else 5111)
    queue = CausalMEOccurrenceQueueV1((trigger,), {"pull": 11}) if expert else None
    plan = None if expert else Plan({("pull", "bloodrage"): (1, 0 if approved else 2)}, {})
    owner = Controller("bloodrage", plan, queue, (trigger,), {})
    owner.begin_wave("pull", 11, 0)
    build = build_track_a_historical_v1(stance="WarriorStanceBerserker", starting_rage=35, juju_flurry=True)
    lane = LANES[2 if expert else 6]
    with SimulatorBridgeDynamicV6(BRIDGE) as bridge:
        session = _PilotSession.load(
            bridge, build, 19, profile_for(lane), lane_id=lane, resource_quantities=STOCK,
            macro_controllers={"sweeping_strikes": lambda s: True, "bloodrage": owner},
            micro_probe=Probes(DEFAULT_PROBES) if not expert else None,
        )
        bridge.configure_press_clock(250)
        session.press(bridge, bridge.advance())
        bloodrage = next(a for a in bridge.actions() if a.action.spell_id == 2687)
    actions = [a.key for a in session.accepted]
    assert actions[0] == "warrior.battle_stance"
    if approved:
        assert actions[1:3] == ["warrior.bloodrage", "warrior.sweeping_strikes"]
        if expert:
            assert len(queue._consumed) == 1 and not queue._pending
    else:
        assert actions == ["warrior.battle_stance"]
    assert owner.pending is None
    with pytest.raises(ValueError, match="matching controller proposal"):
        owner.on_action_accepted(bloodrage.action, 0, bloodrage)


def test_h3_spends_before_battle_and_respects_queued_cleave_and_ww_reserve():
    def available(key, gcd=False, cd=0):
        return AvailableAction(0, NATIVE_ACTION_REFS[key], key, cd == 0, cd, gcd)
    ww, cleave, battle = "warrior.whirlwind", "warrior.cleave", "warrior.battle_stance"
    probe = Probes(DEFAULT_PROBES)
    high = TrackAStateV1(stance="berserker", melee_count=2, rage=70, mh_swing_remaining_ms=1000,
                         actions=(available(ww, True), available(cleave)))
    assert probe(high, battle) == ww
    assert Probes(("H1",))(high, battle) == battle
    assert probe(replace(high, rage=45), battle) == battle
    queued = replace(high, actions=(available(ww, True, 500), available(cleave)))
    assert probe(queued, battle) == cleave
    assert probe(replace(queued, queue=cleave), battle) is None
    assert probe(replace(queued, rage=44), cleave) is None
    assert probe(replace(queued, rage=45), None) == cleave


def test_live_h3_intercepts_macro_sweeping_before_a_high_rage_switch():
    build = build_track_a_historical_v1(stance="WarriorStanceBerserker", starting_rage=80, juju_flurry=True)
    with SimulatorBridgeDynamicV6(BRIDGE) as bridge:
        session = _PilotSession.load(
            bridge, build, 19, profile_for(LANES[6]), lane_id=LANES[6], resource_quantities=STOCK,
            macro_controllers={"sweeping_strikes": lambda s: True}, micro_probe=Probes(DEFAULT_PROBES),
        )
        bridge.configure_press_clock(250)
        session.press(bridge, bridge.advance())
    assert [a.key for a in session.accepted] == ["warrior.whirlwind"]


@pytest.mark.parametrize("sid,lane", [("R1-A", LANES[0]), ("R1-B", LANES[2])])
def test_live_death_gates_keep_one_session_native_rage_and_active_auras(monkeypatch, sid, lane):
    scenario = get_scenario(sid)
    scene = build_scene(scenario)
    assert len(scene.build.route_gates.gates) == len(scenario["waves"]) - 1
    if sid == "R1-A":
        assert all(c.gear == "N_boss" and c.trinkets == (23206, 23041) for c in route_card(scenario))
    original = _PilotSession.visible_state
    sessions, entries = set(), {}

    def observe(session, raw, actions):
        state = original(session, raw, actions)
        assert state.rage == raw["power"]["current"]
        sessions.add(session)
        wave = sum(g["status"] == ROUTE_GATE_APPLIED for g in raw["route_death_gates"]["gates"])
        entries.setdefault(wave, (state.now_ms, raw["auras"]))
        return state

    monkeypatch.setattr(_PilotSession, "visible_state", observe)
    with SimulatorBridgeDynamicV6(BRIDGE) as bridge:
        _, row = _lane(bridge, scenario, scene, SEEDS[0], lane, None, ())
    assert len(sessions) == 1 and len(entries) == len(scenario["waves"])
    if sid == "R1-A":
        for wave, key, ref, duration in ((2, "trinket_slot_14", {"item_id": 23041}, 20000),
                                         (4, "death_wish", {"spell_id": 12328}, 30000)):
            now, auras = entries[wave]
            expected = row["activation_ms"][key][0] + duration - now
            assert expected > 0
            assert [a["remaining_ms"] for a in auras if a["action"] == ref] == [expected]
    else:
        assert row["actions"]["execute"] > 0


def test_read_verified_rejects_inconsistent_gate1_receipts(panel, tmp_path):
    path = tmp_path / "shard.json"
    lane = LANES[2]
    for field, value in (("permissions", {**panel[0]["permissions"], "bloodrage": False}),
                         ("owner_macro", ["bloodrage"]), ("armor_ownership", "empirical_events"),
                         ("execution_mode", "continuous_native_death_gates"), ("trinkets", [23206, 23041])):
        shard = deepcopy(panel[0])
        shard["gate1_receipts"][lane][field] = value
        if field == "owner_macro":
            shard["lanes"][lane][field] = value
        if field == "permissions":
            shard[field] = value
            for receipt in shard["gate1_receipts"].values():
                receipt[field] = value
        path.write_text(json.dumps(shard))
        with pytest.raises(ValueError, match="Gate 1"):
            read_verified(path, shard["scenario_id"], shard["seed"])
