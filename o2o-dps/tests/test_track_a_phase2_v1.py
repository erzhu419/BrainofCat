"""Phase 2 contracts and fresh live v29 and v30 receipts. No saved scores."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from o2o_dps.sim_bridge import ActionRef, AvailableAction
from o2o_dps.sim_bridge_dynamic_v6 import SimulatorBridgeDynamicV6
from o2o_dps.track_a_macro_v2 import (
    CANDIDATES, UNIVERSAL_TRACK_A_V2, MacroControllerV2, MacroV2PolicyTable, PlanEntry, RoutePrior,
    SweepingPrepRequest, fit_macro_v2_policy,
)
from o2o_dps.track_a_native_capabilities_v1 import (
    LANE_GCD, NATIVE_ACTION_LANES, NATIVE_ACTION_REFS, TrackAPressSessionV1, TrackAStateV1,
)
from o2o_dps.track_a_option_teacher_v2 import (
    DistilledOptionPolicyV2, OptionController, can_queue, distill_sparse_option_guards,
)
from o2o_dps.track_a_phase1_control_v1 import profile_for
from o2o_dps.track_a_phase1_environment_v1 import STOCK, build_scene as build_legacy
from o2o_dps.track_a_phase1_pilot_v1 import _play
from o2o_dps.track_a_phase2_control_v1 import Arbitration, Factors, HysteresisSwitcher, factorial_specs
from o2o_dps.track_a_phase2_environment_v1 import (
    SCENARIOS, advance_environment_and_policy, build_scene, get_scenario, queue_diagnostics,
)
from o2o_dps.track_a_phase2_runner_v1 import (
    MATRIX, PANELS, _section, reduce_phase2_shards, run_lane, run_phase2_shard, validate_shard,
)

BRIDGE = next((Path(__file__).resolve().parents[1] / "bin").glob("*v29*linux-amd64"))
V30_BRIDGE = next(BRIDGE.parent.glob("*v30*linux-amd64"))
SEED = 3046120001
DW, SS, BR = "warrior.death_wish", "warrior.sweeping_strikes", "warrior.bloodrage"
BATTLE, WW, CLEAVE = "warrior.battle_stance", "warrior.whirlwind", "warrior.cleave"
SLAM, EXECUTE = "warrior.slam", "warrior.execute"
POTION, HS = "item.mighty_rage_potion", "warrior.heroic_strike"


def available(key, cd=0, *, legal=True, duration=30000):
    return AvailableAction(0, NATIVE_ACTION_REFS[key], key, legal and not cd, cd,
                           NATIVE_ACTION_LANES[key] == LANE_GCD, cooldown_duration_ms=duration)


def state(*keys, **kw):
    actions = tuple(available(k) if isinstance(k, str) else k for k in keys)
    return replace(TrackAStateV1(actions=actions, now_ms=1000, rage=55, melee_count=2, nearby_count=2,
                                 attackable_target_indexes=(0, 1), target_health_by_index={0: 50000, 1: 3000},
                                 target_health_pct_by_index={0: 100, 1: 10}), **kw)


def entry(**kw):
    return replace(PlanEntry("wave", "burn", "death_wish", 0, "delayed", 100, 20, 5500, 9000), **kw)


def macro(*entries, **kw):
    ctrl = MacroControllerV2(entries=entries, **kw)
    ctrl.begin_wave("wave", 11, 0)
    return ctrl


def test_macro_delegate_negative_expired_and_same_package_price():
    s = state(DW)
    for entries in [(), (entry(gain_now=-5000),), (entry(cost=100),), (entry(supported=False),),
                    (entry(expires_ms=1000),)]:
        assert macro(*entries).propose(s, None, "death_wish").mode == "DELEGATE"
    selected = entry()
    ctrl = macro(entry(package_id="early", delay_ms=0, gain_now=-1), selected)
    assert ctrl.entries[selected.key] == selected
    hold = ctrl.propose(s, None, "death_wish")
    assert (hold.mode, hold.until_ms) == ("HOLD", 5500)
    assert ctrl.propose(replace(s, now_ms=5500), None, "death_wish").mode == "USE"
    assert macro(entry(trigger_min_targets=2)).propose(s, None, "death_wish").mode == "USE"
    assert macro(entry(trigger_min_targets=2, cost=110)).propose(s, None, "death_wish").mode == "DELEGATE"


def test_acceptance_requires_matching_id_and_clock():
    r = "mighty_rage_potion"
    ctrl = macro(entry(resource=r, delay_ms=0), stock={r: 1})
    s = state(POTION)
    a = s.action(POTION)
    assert ctrl.propose(state(available(POTION, 3000)), None, r).mode != "USE"
    first, second = (ctrl.propose(s, None, r) for _ in range(2))
    assert first.proposal_id and second.proposal_id != first.proposal_id
    receipt = replace(a, ready_in_ms=a.cooldown_duration_ms)
    for prop, witness in ((first, receipt), (second, a)):
        with pytest.raises(ValueError):
            ctrl.on_accepted(prop.proposal_id, a.action, s.now_ms, witness)
    assert ctrl.stock[r] == 1 and ctrl.cursor["wave", r] == 0
    ctrl.on_accepted(second.proposal_id, a.action, s.now_ms, receipt)
    assert ctrl.stock[r] == 0 and ctrl.cursor["wave", r] == 1
    with pytest.raises(ValueError):
        ctrl.on_accepted(second.proposal_id, a.action, s.now_ms, receipt)
    assert macro(entry(resource=r, delay_ms=0), stock={r: 0}).propose(s, None, r).mode != "USE"


def test_hold_only_suppresses_named_resource_and_prep():
    scene = build_scene("S4")
    encounter = scene.waves[0]["encounter_id"]
    ctrl = MacroControllerV2(entries=(entry(encounter_id=encounter, delay_ms=8000),))
    _, row = run_lane("S4", SEED, BRIDGE, controller=ctrl, trace=True)
    assert min(row["activation_ms"]["death_wish"]) >= 8000
    assert any(t < 8000 and key != DW for t, key, _ in row["action_trace"])
    assert any(t < 8000 and NATIVE_ACTION_LANES.get(key) == LANE_GCD for t, key, _ in row["action_trace"])
    assert SweepingPrepRequest().action(state(available(SS, legal=False), WW)) is None
    assert SweepingPrepRequest().action(state(available(SS, legal=False), BR, stance="battle", rage=20)) == BR


def test_fit_is_paired_and_disjoint(tmp_path):
    with pytest.raises(ValueError, match="disjoint"):
        fit_macro_v2_policy(BRIDGE, ["S4"], [123, 456], "contra", eval_seeds=[456])
    table = fit_macro_v2_policy(BRIDGE, ["S4"], [19001, 19002], "contra", eval_seeds=[SEED])
    policy = tmp_path / "macro.json"
    policy.write_text(json.dumps(table.to_dict()))
    assert MacroV2PolicyTable.from_dict(json.loads(policy.read_bytes())) == table
    scores = table.scores["S4"]
    assert {"DELEGATE_ALL", "M_E", "S4_ALL_IN"} <= scores.keys()
    assert scores[table.selected["S4"]]["mean_delta_dps"] >= 0
    with pytest.raises(ValueError, match="training"):
        run_lane("S4", 19001, BRIDGE, macro_table=table)


@pytest.mark.parametrize("template", ["ROUTE_OPPORTUNITY_COST", UNIVERSAL_TRACK_A_V2])
def test_suffix_replan_uses_actual_cooldown(template):
    priors = (RoutePrior("pack", "TRASH", 10000, "sweep", "start", "early",
                         (("sweeping_strikes", 0),), 30, 5),
              RoutePrior("boss", "BOSS", 70000, "sweep", "burn", "late",
                         (("sweeping_strikes", 0),), 80, 5))
    ctrl = MacroControllerV2(template, route_priors=priors)
    ctrl.begin_wave("pack", 11, 0)
    assert ctrl.propose(state(SS, stance="battle"), None, "sweeping_strikes").mode == "HOLD"
    ctrl.begin_wave("boss", 12, 15000)
    d = ctrl.propose(state(available(SS, 3500), now_ms=15000), None, "sweeping_strikes")
    assert (d.mode, d.until_ms) == ("HOLD", 18500)
    assert ctrl.propose(state(SS, stance="battle", now_ms=18500), None, "sweeping_strikes").mode == "USE"


def test_universal_opener_and_route_reservations():
    assert all(UNIVERSAL_TRACK_A_V2 in CANDIDATES[sid] for sid in SCENARIOS)
    ctrl = macro(template=UNIVERSAL_TRACK_A_V2)
    opening = state(BR, POTION, "warrior.berserker_stance", melee_count=1, stance="battle",
                    now_ms=1500, wave_age_ms=1500)
    assert ctrl.stance_action(opening) == "warrior.berserker_stance"
    for r in ("bloodrage", "mighty_rage_potion"):
        assert ctrl.propose(opening, None, r).mode == "HOLD"
        for normal in (replace(opening, stance="berserker"), replace(opening, wave_age_ms=1501)):
            assert ctrl.propose(normal, None, r).mode == "DELEGATE"
            assert ctrl.stance_action(normal) is None
    pack = state(SS, DW, POTION, "item.juju_flurry", "item.goblin_sapper_charge", stance="battle",
                 melee_count=3, target_max_hp=10000)
    for r in ("death_wish", "sweeping_strikes", "goblin_sapper_charge", "mighty_rage_potion", "juju_flurry"):
        assert ctrl.propose(pack, None, r).mode == "USE"
    boss = replace(pack, boss_indexes=(0,), wave_age_ms=5000)
    assert ctrl.propose(boss, None, "death_wish").mode == "USE"
    assert ctrl.propose(replace(boss, wave_age_ms=5001), None, "death_wish").mode == "DELEGATE"
    priors = (RoutePrior("pack", "TRASH", 10000, "burst", "start", "early",
                         (("death_wish", 0),), 30, 4),
              RoutePrior("boss", "BOSS", 70000, "burst", "burn", "late",
                         (("death_wish", 0),), 80, 4))
    ctrl = MacroControllerV2(UNIVERSAL_TRACK_A_V2, route_priors=priors)
    ctrl.begin_wave("pack", 1, 0, has_next_wave=True)
    assert ctrl.propose(pack, None, "death_wish").mode == "HOLD"
    assert ctrl.propose(pack, None, "sweeping_strikes").mode == "USE"
    ctrl.begin_wave("boss", 2, 8500, has_next_wave=False)
    assert ctrl.propose(replace(boss, now_ms=8500), None, "death_wish").mode == "USE"


def test_joint_fit_uses_prior_subset_and_all_paired_seeds(monkeypatch):
    from o2o_dps import track_a_macro_v2 as fit, track_a_phase2_runner_v1 as runner

    seeds = (9, 5, 11, 1, 3, 8)
    factors = Factors(h3a=True, h3b=True)
    policy = DistilledOptionPolicyV2(training_groups=(("S4", 20),))
    measured, scored = [], []

    def measure(waves, subset, rollout):
        measured.append(subset)
        return ()

    def play(sid, seed, bridge, *, controller, macro, options, factors, option_policy, **kwargs):
        assert options and factors.h3a and factors.h3b and option_policy == policy
        name = controller.template if controller else macro
        scored.append((name, seed))
        # A paired mean of 1.5 and SE of 1 passes 1.28 but fails 1.96.
        gain = (6.5 if seed == seeds[0] else 0.5) if name == UNIVERSAL_TRACK_A_V2 else 0
        return seed, dict(dps=1000 + gain, total_damage=1000 + gain, duration_ms=1000)

    monkeypatch.setattr(fit, "_measure_route", measure)
    monkeypatch.setattr(runner, "run_lane", play)
    monkeypatch.setattr(fit, "verify_track_a_capability_parity", lambda pair: pair[0] == pair[1])
    params = dict(options_enabled=True, factors=factors, option_policy=policy.to_dict())
    table = fit_macro_v2_policy(V30_BRIDGE, ["R1-C"], seeds, "cat", **params)
    assert measured == [seeds[:4]]
    for name in ("Native", "M_E", *CANDIDATES["R1-C"]):
        assert [k for template, k in scored if template == name] == list(seeds)
    assert table.selected["R1-C"] == UNIVERSAL_TRACK_A_V2
    score = table.scores["R1-C"][UNIVERSAL_TRACK_A_V2]
    assert score["lower95_delta_dps"] < 0 < score["selection_lower_delta_dps"]
    assert set(table.train_seeds) == {*seeds, 20}
    assert MacroV2PolicyTable.from_dict(table.to_dict()) == table
    with pytest.raises(ValueError, match="omit joint option training"):
        MacroV2PolicyTable.from_dict(dict(table.to_dict(), train_seeds=list(seeds)))
    for z in (1.96, None):
        strict = fit_macro_v2_policy(V30_BRIDGE, ["R1-C"], seeds, "cat", prior_seeds=10,
                                     selection_z=z, **params)
        assert strict.selected["R1-C"] == "DELEGATE_ALL" and measured[-1] == seeds
    for args in (dict(prior_seeds=0), dict(selection_z=-1), dict(eval_seeds=[20])):
        with pytest.raises(ValueError):
            fit_macro_v2_policy(V30_BRIDGE, ["R1-C"], seeds, "cat", **args, **params)


@pytest.mark.parametrize("sid", ["S4", "S5"])
@pytest.mark.parametrize("lane", ["L1_native_cat", "L2_native_contra"])
def test_live_empty_residual_exact_phase1(sid, lane):
    from collections import Counter
    with SimulatorBridgeDynamicV6(BRIDGE) as b:
        _, original, raw, *_ = _play(b, build_legacy(get_scenario(sid)), sid, SEED, lane,
                                     dict(STOCK), {}, None, (), Counter(), Counter())
    _, row = run_lane(sid, SEED, BRIDGE, base=lane.split("_")[-1], legacy_coupled_ticks=True,
                      trace=True, options=OptionController())
    assert row["_accepted"] == original.accepted
    assert raw["time_ms"] == row["duration_ms"]
    assert row["total_damage"] == pytest.approx(raw["dynamic_team_background"]["simulated_damage_applied"])


def test_hs_cleave_counter_with_per_spell_and_per_tag_id():
    def hit(spell, tag=0, value=13):
        return SimpleNamespace(action=ActionRef(spell_id=spell, tag=tag), execution_id=1, applied_damage=value)
    hits = [hit(20569), hit(20569), hit(25286), hit(11567, value=0), hit(25286, tag=2)]
    counts = queue_diagnostics(hits, [SimpleNamespace(key=CLEAVE)])
    assert counts == {"cleave_queued": 1, "cleave_swings": 1, "cleave_positive_hits": 2,
                      "heroic_strike_queued": 0, "heroic_strike_swings": 3, "heroic_strike_positive_hits": 2}


def test_wire_and_historical_modes():
    for sid in SCENARIOS[:-1]:
        old = build_legacy(get_scenario(sid)).build
        new = build_scene(sid, legacy_coupled_ticks=True).build
        assert old.request == new.request and old.dynamic.to_wire() == new.dynamic.to_wire()
        assert "track_a_v30_calibration" not in new.dynamic.to_wire()
        assert all("relative_to_wave_unlock" not in e for e in new.dynamic.to_wire().get("effective_armor_events", []))
    s = build_scene("S6", entry_mode="historical_entry", starting_rage=60)
    opening = s.build.player["warrior"]["options"]
    assert opening["stance"] == "WarriorStanceBerserker" and opening["startingRage"] == 60
    assert s.history == get_scenario("S6")["initial_cooldown_offsets_ms"]
    assert not build_scene("S6").history
    assert len(s.waves[0]["armor_debuff_ramp"]) == 44
    assert s.build.manual_sunder_masked and len(s.build.dynamic.effective_armor_events) == 41
    assert not build_scene("S6", armor_mode="native").build.manual_sunder_masked
    v30 = build_scene("S6", v30_profile="v30_full").build.dynamic.to_wire()["track_a_v30_calibration"]
    assert v30["boss_target_indexes"] == [2] and ["FROST"] in v30["target_allowed_schools"].values()
    assert v30["shieldrender_enabled"] and v30["sweeping_consume_without_secondary"] is False
    route = build_scene("R1-C", v30_profile="v30_B").build
    assert any(e.get("relative_to_wave_unlock") for e in route.dynamic.to_wire()["effective_armor_events"])
    bad = tuple(replace(e, relative_to_wave_unlock=False) for e in route.dynamic.effective_armor_events)
    with pytest.raises(ValueError):
        route.route_gates.validate_against(replace(route.dynamic, effective_armor_events=bad))


@pytest.mark.parametrize("use_bins", [True, False])
def test_s6_budget(use_bins):
    scene = build_scene("S6", s6_per_target_background=use_bins)
    assert (scene.background_mode == "per_target_500ms") == use_bins
    for t in scene.waves[0]["targets"]:
        i = next(r.target_index for r in scene.build.target_registry if r.guid == t["guid"])
        budget = (t["hp_point"] or t["censored_damage"]) - t["focal_damage"]
        end = t["slain_ms"] or scene.waves[0]["duration_ms"]
        assert sum(e.damage for e in scene.build.dynamic.background_damage_events
                   if e.target_index == i and e.time_ms <= end) == pytest.approx(budget)


def test_wait_only_environment_grid_invariant():
    scene = build_scene("R1-C")
    def run(period, phase):
        with SimulatorBridgeDynamicV6(BRIDGE) as b:
            observed = []
            actor = TrackAPressSessionV1.load(
                b, scene.build, SEED, profile_for("contra"), lane_id="wait",
                resource_quantities=STOCK, initial_cooldown_offsets_ms=scene.history,
                arbitrator=SimpleNamespace(decide=lambda session, s, ready: observed.append(s.now_ms)))
            _, row = advance_environment_and_policy(b, scene, actor, press_ms=period, press_phase_ms=phase,
                                                    trace=True)
            assert observed and all((t - phase) % period == 0 for t in observed)
            return row
    slow, fast = run(250, 0), run(100, 50)
    assert not slow["action_trace"] and slow["background_trace"] == fast["background_trace"]
    assert slow["duration_ms"] == fast["duration_ms"] and slow["pulls_ms"] == fast["pulls_ms"]
    assert any(t > slow["pulls_ms"][1] for t, i, _ in slow["background_trace"] if i in scene.groups[1])


def test_live_r1c_native_carry():
    scene = build_scene("R1-C")
    assert [w["frame"] for w in scene.waves] == [11, 12]
    assert scene.waves[1]["route_start_ms"] == 29506
    assert all(w["gear_profile"] == "N_boss" for w in scene.waves)
    receipt, row = run_lane("R1-C", SEED, BRIDGE, trace=True)
    carry, = row["carry"]
    assert row["clear"] and carry["unlock_ms"] == row["pulls_ms"][1] == carry["triggered_ms"] + 8069
    assert carry["rage"] != 35 and carry["stock"]["goblin_sapper_charge"] == 0
    ss = row["activation_ms"]["sweeping_strikes"][0]
    assert ss < carry["triggered_ms"]
    assert carry["cooldowns_ms"]["sweeping_strikes"] == max(0, ss + 30000 - carry["observed_ms"])
    assert row["boss_damage"] > 0 and row["required_add_damage"] > 0
    print("R1-C", receipt.policy, row["dps"], row["duration_ms"], carry)


@pytest.mark.parametrize("template,bridge,profile", [
    ("S4_WW_CLEAVE_THEN_SS", BRIDGE, "v29"), (UNIVERSAL_TRACK_A_V2, V30_BRIDGE, "v30_B"),
])
def test_no_future_damage_leakage(template, bridge, profile):
    original = build_scene("S4", v30_profile=profile)
    dyn = original.build.dynamic
    events = tuple(replace(e, damage=e.damage * 0.8) if e.time_ms >= 10000 else e
                   for e in dyn.background_damage_events)
    alternate = replace(original, build=replace(original.build, dynamic=replace(dyn, background_damage_events=events)))
    def run(scene):
        return run_lane("S4", SEED, bridge, scene=scene, trace=True,
                        controller=MacroControllerV2(template), options=True)[1]
    a, b = run(original), run(alternate)
    assert a["background_trace"] != b["background_trace"]
    prefix = lambda row: [event for event in row["action_trace"] if event[0] < 10000]
    assert prefix(a) and prefix(a) == prefix(b)
    assert [e for e in a["proposal_trace"] if e[0] < 10000] == [
        e for e in b["proposal_trace"] if e[0] < 10000]


def test_live_s5_v30_b_full_slam_recovery_and_joint_artifact():
    tables = {base: MacroV2PolicyTable(
        base, selected={"S5": UNIVERSAL_TRACK_A_V2},
        config={"factors": {"h3a": True}} if base == "hysteresis_switcher" else {},
    ).to_dict() for base in ("cat", "contra", "hysteresis_switcher")}
    # A supplied empty residual must delegate exactly, including on the switcher.
    artifact = {"macro": tables, "options": {"hysteresis_switcher": DistilledOptionPolicyV2().to_dict()}}
    shard = run_phase2_shard("phase2_matrix", "S5", SEED, V30_BRIDGE, v30_profile="v30_B",
                             policy_artifact=artifact)
    scores = shard["lanes"]
    assert shard["gate1"] == "PASS" and tuple(scores) == MATRIX and len(scores) == 11
    for row in (scores[f"P2_full_{base}"] for base in ("cat", "contra", "hysteresis")):
        assert row["macro_template"] == UNIVERSAL_TRACK_A_V2
        assert row["rage_metrics"]["lost_to_stance"] <= 25
        assert all(row["macro_decisions"][r + ".HOLD"] for r in ("bloodrage", "mighty_rage_potion"))
    for base, ref in (("cat", "L1_native_cat"), ("contra", "L2_native_contra")):
        row = scores["P2_full_" + base]
        assert row["actions"]["slam_completed"] >= 16
        assert row["dps"] >= 0.90 * scores[ref]["dps"]
        idle = row["gcd_idle_breakdown_ms"]["unexplained_idle"]
        assert idle < scores[ref]["gcd_idle_breakdown_ms"]["unexplained_idle"]
    switch = scores["P2_full_hysteresis"]
    assert switch["factors"]["h3a"] and scores["P2_mo_v2_hysteresis"]["factors"] is None
    assert switch["dps"] == scores["P2_mo_v2_hysteresis"]["dps"]
    assert not any(c["entries"] for k, c in switch["interventions"].items() if k.startswith("O"))


def test_live_r1c_v30_b_full_attacks_through_wave_end():
    _, row = run_lane("R1-C", SEED, V30_BRIDGE, v30_profile="v30_B", options=True, trace=True,
                      controller=MacroControllerV2(UNIVERSAL_TRACK_A_V2))
    assert row["clear"] and row["completed"] and row["technical_invalids"] == 0
    carry, = row["carry"]
    assert carry["triggered_ms"] + 8069 == carry["unlock_ms"] == row["pulls_ms"][1]
    assert row["actions"]["slam_completed"] >= 16 and row["actions"]["cleave_swings"] > 0
    assert row["interventions"]["O5"]["accepted_native_submissions"] == 0
    assert row["interventions"]["O3"]["entries"] > 0
    for start, end in ((carry["triggered_ms"] - 5000, carry["triggered_ms"]),
                       (carry["unlock_ms"], row["duration_ms"])):
        assert any(start <= t < end and key in (WW, CLEAVE, SLAM, EXECUTE)
                   for t, key, _ in row["action_trace"])


def test_elapsed_switcher_safe_points_and_transitions():
    switch = HysteresisSwitcher(1000)
    s = state(classification="WORLDBOSS", melee_count=1)
    for time in (1000, 1500, 1999):
        assert switch.update(replace(s, now_ms=time)) == "contra"
    assert switch.update(replace(s, now_ms=2000, slam_remaining_ms=60)) == "contra"
    assert switch.update(replace(s, now_ms=2100, queue=CLEAVE)) == "contra"
    assert switch.update(replace(s, now_ms=2200), True) == "contra"
    assert switch.update(replace(s, now_ms=2400)) == "cat"
    assert switch.update(replace(s, now_ms=2500, melee_count=2)) == "contra"
    assert switch.update(replace(s, wave_index=1, now_ms=4500)) == "contra"
    assert switch.transitions == 2


def test_separate_factor_interventions():
    assert len(set(factorial_specs())) == 8
    arb = Arbitration("contra", None, None, Factors(True, True, True), press_ms=250,
                      phase_ms=0, hysteresis_ms=500, sweeping_cost=30)
    arb.interventions = {}
    for s, initial, expected in (
        (state(BR, available(SS, legal=False), stance="battle", rage=20), None, BR),
        (state(BATTLE, WW, rage=46), BATTLE, WW),
        (state(CLEAVE, available(WW, 1000), rage=44), CLEAVE, None),
    ):
        assert arb._factors(s, initial, lambda: None, True, True) == expected
        arb._count_acceptance(expected)
    assert all(t["eligible"] >= t["changed"] > 0 for t in arb.telemetry.values())
    assert arb.telemetry["H1"]["accepted"] and arb.telemetry["H3b_ww"]["accepted"]
    assert not can_queue(state(available(WW, 700), rage=44), CLEAVE)
    assert can_queue(state(available(WW, 700), rage=45), CLEAVE)


def test_options_o1_through_o5_and_charge_guard():
    assert OptionController(enabled="O1").decide(state(WW), None) == WW
    single = state(SLAM, available(WW, 6000), melee_count=1, mh_swing_remaining_ms=3000)
    assert OptionController(enabled="O2").decide(single, None) == SLAM
    assert OptionController(enabled="O2").decide(replace(single, target_hp_pct=21), SLAM) == SLAM
    assert OptionController(enabled="O2").decide(replace(single, target_hp_pct=20), SLAM) is None
    s = state(available(SS, legal=False), BATTLE, BR)
    opt = OptionController(enabled="O3")
    assert opt.decide(s, None) == BATTLE
    assert opt.decide(replace(s, stance="battle", rage=25), None) == BR
    assert opt.decide(state(SS, stance="battle"), None) == SS
    for active, consume in ((False, False), (True, True), (True, False)):
        opt = OptionController(enabled="O3", allow_1t_precast=True, sweeping_consume_without_secondary=consume)
        assert opt.decide(replace(s, v30_active=active, melee_count=1, rage=35), None) == (
            BATTLE if active and not consume else None)
    retarget = OptionController(enabled="O4")
    assert retarget.decide(state(available(EXECUTE, legal=False), boss_indexes=(0,)), None) == "target:1"
    assert retarget.decide(state(EXECUTE, target_index=1, now_ms=1250, target_hp_pct=10), None) == EXECUTE
    assert retarget.decide(state(target_index=1, now_ms=1500, target_hp_pct=10), None) == "target:0"
    opt = OptionController(enabled="O5")
    opt.decide(state(target_health_by_index={0: 100000, 2: 900000}), None, has_next_wave=True)
    assert opt.decide(state(DW, target_health_by_index={0: 1000, 3: 100}, now_ms=2000), DW,
                      has_next_wave=True) is None
    assert opt.memory.dps_by_index == {0: 99000}
    assert opt.decide(state(DW, now_ms=3000, wave_index=1), DW) == DW
    assert opt.memory.wave_ttk_ms is None


def test_o1_reserves_only_imminent_ww_and_preserves_single_target_hs():
    def choose(s, base):
        return OptionController(enabled="O1").decide(s, base)
    pack = state(CLEAVE, available(WW, 1500), rage=44)
    assert choose(pack, CLEAVE) is None
    assert choose(replace(pack, rage=45), CLEAVE) == CLEAVE
    for filler in (BATTLE, "warrior.hamstring", SLAM):
        assert choose(pack, filler) is None
    assert choose(state(WW, queue=CLEAVE, rage=25), None) == WW
    single = state(HS, available(WW, 750), melee_count=1, rage=36)
    assert choose(single, HS) is None
    assert choose(replace(single, rage=37), HS) == HS
    assert choose(replace(single, queue=HS), None) is None
    assert choose(state(HS, WW, melee_count=1, rage=55), HS) == HS
    assert choose(state(HS, available(WW, 751), melee_count=1, rage=35), HS) == HS
    assert OptionController(enabled="O1_WHITE").decide(replace(single, queue=HS), None) == "cancel_queue"
    assert OptionController(enabled="O1_HOLD").decide(state(WW), WW) is None


def test_o2_short_swing_projection_and_commit_emergencies():
    s = state(SLAM, available(WW, 501), melee_count=1, mh_swing_remaining_ms=1, rage=15)
    for base in (None, "warrior.hamstring", SLAM):
        assert OptionController(enabled="O2").decide(s, base) == SLAM
    assert OptionController(enabled="O2_SKIP").decide(s, SLAM) is None
    assert OptionController(enabled="O2").decide(replace(s, target_hp_pct=20.5), None) is None
    assert OptionController(enabled="O2").decide(state(SLAM, WW, melee_count=1), SLAM) == WW
    assert OptionController(enabled="O2").decide(
        state(SLAM, EXECUTE, melee_count=1, target_hp_pct=20), SLAM) == EXECUTE
    opt = OptionController(enabled="O2")
    opt.decide(state(melee_count=1, target_health_by_index={0: 24000}), None)
    assert opt.decide(replace(s, now_ms=2000, target_health_by_index={0: 22000}, target_hp_pct=22), SLAM) is None
    opt = OptionController(enabled="O2")
    assert opt.decide(s, None) == SLAM
    casting = state(EXECUTE, melee_count=1, now_ms=1250, slam_remaining_ms=300, target_hp_pct=20)
    assert opt.decide(casting, "stop_cast") is None
    assert opt.decide(replace(s, now_ms=1500), None) == SLAM
    for emergency in (replace(casting, slam_remaining_ms=301), replace(casting, target_hp_pct=2),
                      state(WW, slam_remaining_ms=1)):
        assert OptionController(enabled="O2").decide(emergency, None) == "stop_cast"


def test_o3_spends_before_clipping_and_obeys_precast_limits():
    s = state(available(SS, legal=False), BATTLE, WW, rage=40, sweeping_strikes_cost=20)
    assert OptionController(enabled="O3").decide(s, BATTLE) == WW
    assert OptionController(enabled="O3").decide(replace(s, rage=39), None) == BATTLE
    s = state(available(SS, legal=False), BATTLE, CLEAVE, available(WW, 3000),
              rage=51, mh_swing_remaining_ms=600, sweeping_strikes_cost=20)
    opt = OptionController(enabled="O3")
    assert opt.decide(s, BATTLE) == CLEAVE
    assert opt.decide(replace(s, queue=CLEAVE), BATTLE) is None
    assert opt.decide(replace(s, now_ms=1750, last_mh_swing_ms=1600, rage=31), None) == BATTLE
    assert OptionController(enabled="O3").decide(replace(s, mh_swing_remaining_ms=601), None) == BATTLE
    single = state(SS, stance="battle", v30_active=True, melee_count=1, rage=35, sweeping_strikes_cost=20)
    settings = dict(enabled="O3", allow_1t_precast=True, sweeping_consume_without_secondary=False)
    assert OptionController(**settings).decide(single, None) == SS
    assert OptionController(**settings).decide(replace(single, rage=36), None) is None
    assert OptionController(**settings).decide(single, None, blocked={"sweeping_strikes"}) is None


def test_o4_anchor_requires_visible_death_before_swing_by_default():
    s = state(CLEAVE, target_hp_pct=11, queue=CLEAVE, mh_swing_remaining_ms=1000,
              target_health_by_index={0: 1100, 1: 50000}, target_health_pct_by_index={0: 11, 1: 100})
    assert OptionController(enabled="O4_ANCHOR").decide(s, None) == "target:1"
    for observed_hp, pct, expected in ((2000, 11, None), (3000, 12, None), (3000, 11, "target:1")):
        opt = OptionController(enabled="O4")
        assert opt.decide(replace(s, target_health_by_index={0: observed_hp, 1: 50000}), None) is None
        assert opt.decide(replace(s, now_ms=2000, target_hp_pct=pct), None) == expected


def test_o5_preserves_only_long_cooldowns_without_cancelling_queued_attacks():
    def choose(base, has_next=True):
        opt = OptionController(enabled="O5")
        s = state(queue=CLEAVE, rage=20, target_health_by_index={0: 6000})
        opt.decide(s, None, has_next_wave=has_next)
        return opt.decide(replace(s, now_ms=2000, target_health_by_index={0: 5000}), base,
                          has_next_wave=has_next)
    for base in (WW, SLAM, EXECUTE, CLEAVE, HS, SS, BR, "item.juju_flurry", "warrior.hamstring", None):
        assert choose(base) == base
    for base in (DW, "warrior.recklessness", "trinket.13", "trinket.14", "item.goblin_sapper_charge", POTION):
        assert choose(base) is None and choose(base, False) == base


def test_o5_falls_through_to_execute_on_same_press_without_bypassing_hold():
    ctrl = macro(entry(resource="bloodrage"))
    options = OptionController(enabled="O5")
    arb = Arbitration("contra", ctrl, options, None, press_ms=250, phase_ms=0, hysteresis_ms=1000)
    arb.has_next = True
    session = SimpleNamespace(
        policy=lambda s: next((a for a in (DW, POTION, BR, EXECUTE) if s.ready(a)), None),
        _binding=SimpleNamespace(profile=profile_for("contra")), _permissions={},
        _macro={"bloodrage": ctrl.propose}, _eligible=set(), accepted=[], results=[])
    options.memory.update(state(target_health_by_index={0: 6000}))
    end = state(DW, POTION, BR, EXECUTE, now_ms=2000, melee_count=1,
                target_health_by_index={0: 1000}, target_hp_pct=6)
    assert arb.decide(session, end, {"death_wish", "mighty_rage_potion", "bloodrage"}) == EXECUTE
    assert arb.modes["bloodrage", "HOLD"] == 1
    assert options.pending == (EXECUTE, "O5") and not arb.pending


@pytest.mark.parametrize("mode,sid,n", [
    ("diag_2x2", "S5", 8), ("diag_2x2", "S6", 8), ("ablation_h1_h3", "S4", 32),
    ("phase2_matrix", "S4", 11), ("option_collect", "S4", 1),
])
def test_live_shards_gate1_modes(mode, sid, n):
    shard = run_phase2_shard(mode, sid, SEED, BRIDGE, max_entries=1)
    assert shard["gate1"] == "PASS" and len(shard["lanes"]) == n
    assert shard["bridge_sha256"] == sha256(BRIDGE.read_bytes()).hexdigest()
    summary = reduce_phase2_shards([shard])
    assert summary["statistics"]["smoke_only"]
    scores = shard["lanes"]
    print(mode, sid, {name: round(row["dps"], 2) for name, row in scores.items()})
    if mode == "phase2_matrix":
        assert tuple(scores) == MATRIX
        for expert, native in (("cat", MATRIX[0]), ("contra", MATRIX[1])):
            row = scores[f"P2_mo_v2_{expert}"]
            assert row["activation_ms"] == scores[native]["activation_ms"]
            assert row["dps"] == scores[native]["dps"]
            assert all(c["total_damage"] == pytest.approx(c["primary_damage"] + c["secondary_damage"])
                       and c["effective_armor"] is None for c in row["ww_casts"])
        with pytest.raises(ValueError):
            reduce_phase2_shards([shard, shard])
        with pytest.raises(ValueError):
            validate_shard({**shard, "gate1": "FAIL"})
        with pytest.raises(ValueError):
            validate_shard({**shard, "scenario_id": "S5"})
        # Exercise equal weighting independently of the native input checks.
        panel = {name: {SEED: {**shard, "lanes": {k: dict(v, dps=i + 1.) for k, v in scores.items()}}}
                 for i, name in enumerate(SCENARIOS)}
        for name, expected in (("equal_5", 3), ("equal_6", 3.5), ("ex_S4", 3.5), ("boss", 2.5), ("route", 5)):
            assert _section(panel, PANELS[name], [SEED])["lanes"][MATRIX[0]]["mean_dps"] == expected
        pair = summary["scenarios"][sid]["lanes"][MATRIX[-1]]["paired"][MATRIX[0]]
        assert pair["wins"] + pair["ties"] + pair["losses"] == 1 and len(pair["ci95"]) == 2
        assert pair["shortfall_6pct"] == pytest.approx(scores[MATRIX[-1]]["dps"] - 1.06 * scores[MATRIX[0]]["dps"])
    if mode == "ablation_h1_h3":
        assert len(summary["scenarios"][sid]["factorial"]) == 4
        assert all(0 <= t["accepted"] <= t["changed"] <= t["eligible"]
                   for row in scores.values() for t in row["interventions"].values())
        assert any(t["changed"] for row in scores.values() for t in row["interventions"].values())
    if mode == "option_collect":
        rows = shard["advantage_rows"]
        assert {"WAIT", "DELEGATE"} < {r["option_id"] for r in rows}
        assert all(r["accepted"] and r["prefix_verified"] and r["event"] == "OPTION_ENTRY" for r in rows)
        assert len({r["visible_digest"] for r in rows}) == 1
        assert next(r for r in rows if r["option_id"] == "DELEGATE")["delta_dps"] == 0
        assert not distill_sparse_option_guards(rows, min_support=1).guards


def test_distiller_counts_fights_and_round_trips():
    rows = [dict(scenario_id="S4", seed=i, press=j, option_id="O1", delta_dps=20 if j >= 4 else -10,
                 visible_features={"rage": j * 10}) for i in range(1, 9) for j in range(9)]
    policy = distill_sparse_option_guards(rows, min_support=6)
    assert policy.guards[0]["support"] == 8
    assert policy.choose({"rage": 50}, ["O1"]) == "O1"
    assert policy.choose({"rage": 0}, ["O1"]) is None
    assert DistilledOptionPolicyV2.from_dict(json.loads(json.dumps(policy.to_dict()))) == policy


def test_distiller_changed_only_preserves_entry_denominator_and_seed_confidence():
    rows = []
    for seed in range(1, 11):
        for press in range(5):
            point = dict(event="OPTION_ENTRY", scenario_id="S6", seed=seed, press=press, substep=0,
                         visible_features={"rage": 60}, prefix_verified=True, accepted=True)
            changed = press == 0 and seed <= 8
            rows.append(dict(point, option_id="REFERENCE_POLICY", changed=False, delta_dps=0))
            rows.append(dict(point, option_id="O3_WW_FIRST", changed=changed,
                             delta_dps=10 if changed and seed <= 2 else 0))
            rows.append(dict(point, option_id="O1_WHITE", changed=changed, delta_dps=-5 if changed else 0))
    policy = distill_sparse_option_guards(rows, changed_only=True, max_depth=1)
    assert policy == distill_sparse_option_guards(rows)
    assert policy.n_unique_seeds == 10
    guard, = policy.guards
    assert guard["option_id"] == "O3_WW_FIRST" and len(guard["predicates"]) == 1
    for stats in (guard, guard["cross_fit"]):
        assert stats["support"] == 8 and stats["mean_delta_dps"] == 2.5
        assert stats["trigger_frequency"] == pytest.approx(8 / 50)
        assert stats["lower95_delta_dps"] < 0
    assert not distill_sparse_option_guards(rows, cv_lower_z=1.96).guards
    assert not distill_sparse_option_guards(rows, final_z=1.96).guards
    assert not distill_sparse_option_guards(rows, min_mean_delta_dps=2.5).guards
    assert not distill_sparse_option_guards(rows, changed_only=False, min_mean_delta_dps=1).guards
    for delta in (0, -5):
        assert not distill_sparse_option_guards([dict(r, delta_dps=delta) for r in rows]).guards
    assert not distill_sparse_option_guards([r for r in rows if r["seed"] == 1], min_support=1).guards
    with pytest.raises(ValueError, match="disjoint"):
        distill_sparse_option_guards(rows, eval_seeds=[10])


def test_distiller_depth_two_is_opt_in():
    rows = [dict(scenario_id="S6", seed=seed, press=i, option_id="O3", changed=True,
                 visible_features={"rage": rage, "melee_count": count},
                 delta_dps=10 if rage == 65 and count == 8 else -15)
            for seed in range(1, 33)
            for i, (rage, count) in enumerate(((30, 2), (30, 8), (65, 2), (65, 8)))]
    assert not distill_sparse_option_guards(rows).guards
    guard, = distill_sparse_option_guards(rows, max_depth=2).guards
    assert len(guard["predicates"]) == 2 and guard["cross_fit"]["mean_delta_dps"] == 10
    for kwargs in ({"max_depth": 3}, {"cv_lower_z": -1}, {"final_z": float("nan")}):
        with pytest.raises(ValueError, match="thresholds"):
            distill_sparse_option_guards(rows, **kwargs)


def test_remote_specs_and_delta_stage(tmp_path, monkeypatch):
    import argparse
    import shlex
    import shutil
    import subprocess
    import sys
    from scripts import development_track_a_phase2_remote_v1 as hpc
    from scripts import development_track_a_phase2_worker_v1 as worker

    parser = argparse.ArgumentParser()
    worker.add_settings(parser)
    args = parser.parse_args(["--mode", "option_collect", "--no-h3b-ww", "--base", "cat", "--max-entries", "1"])
    params = worker.settings(args)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setattr(hpc.remote, "RUNTIME", str(runtime))
    monkeypatch.setattr(hpc.remote, "REMOTE_PYTHON", sys.executable)
    sources = {hpc.WORKER: hpc.ROOT / hpc.WORKER, "solver": BRIDGE}
    (runtime / "bin").mkdir()
    (runtime / "bin" / BRIDGE.name).symlink_to(BRIDGE)
    manifest = {k: worker.digest(v) for k, v in sources.items()}
    args = (args.mode, ("S4",), 2, SEED)
    revision = hpc._revision(manifest, *args, params)
    plan = hpc.Plan(revision, *args, manifest["solver"], None, params)
    assert hpc._response('banner\nTRACK_A_JSON:{"ok":1}\nlogout') == {"ok": 1}
    with pytest.raises(ValueError):
        hpc._response("TRACK_A_JSON:{}\nTRACK_A_JSON:{}")
    canary, = hpc.build_task_specs_v1(plan, canary=True)
    assert canary["signature"].endswith("/canary")
    assert len(hpc.build_task_specs_v1(plan)) == 2
    command = shlex.split(canary["cmd"])
    assert command[3].endswith("phase2_worker_v1.py") and "--no-h3b-ww" in command
    monkeypatch.setattr(hpc, "_control", lambda _, cmd, **kw: (
        subprocess.check_output(cmd, shell=True, text=True), ""))
    monkeypatch.setattr(hpc, "_upload_file_ssh_v1", lambda _, src, dst: shutil.copyfile(src, dst))
    def local(_, plan, operation):
        with monkeypatch.context() as patch:
            patch.setattr(hpc, "ROOT", Path(plan.base) / "src")
            return hpc.on_node_v1(plan, operation)
    monkeypatch.setattr(hpc, "_invoke", local)
    staged = hpc.stage_sources_v1(None, plan, sources, manifest)
    assert staged["uploaded_files"] == 1 and staged["reused_files"] == 1
    assert hpc.stage_sources_v1(None, plan, sources, manifest)["uploaded_files"] == 0
    monkeypatch.setattr(hpc.p1, "_tasks", lambda *a: [])
    with pytest.raises(ValueError, match="canary"):
        hpc.submit_v1(None, plan)
    assert worker.main(command[4:]) == 0
    assert local(None, plan, "canary")["canary_passed"]
    assert worker.main(command[4:]) == 0
    with pytest.raises(ValueError, match="reduce"):
        local(None, plan, "reduce")


def test_v30_opt_in_live_if_present():
    binaries = list(BRIDGE.parent.glob("*v30*linux-amd64"))
    if not binaries:
        pytest.skip("v30 binary unavailable")
    _, row = run_lane("S6", SEED, binaries[0], v30_profile="v30_full", entry_mode="historical_entry")
    assert row["track_a_v30_active"]
    assert {"gained", "spent", "lost_to_cap", "lost_to_stance", "decay"} <= row["rage_metrics"].keys()
    assert any(c["effective_armor"] is not None for c in row["ww_casts"])


@pytest.mark.parametrize("sid,relative_count", [("R1-C", 36), ("R1-B", 54), ("R1-A", 70)])
def test_p0_08_live_relative_armor_receipts(sid, relative_count):
    scene = build_scene(sid, v30_profile="v30_B", armor_mode="empirical")
    events = scene.build.dynamic.effective_armor_events
    assert sum(e.relative_to_wave_unlock for e in events) == relative_count
    with SimulatorBridgeDynamicV6(V30_BRIDGE) as bridge:
        run_lane(sid, SEED, V30_BRIDGE, native=bridge, scene=scene)
        batch = bridge.dynamic_armor_receipts()
        gates = bridge.route_death_gate_receipts()
        assert bridge.dynamic_armor_receipts(cursor=3).receipts == batch.receipts[3:]
    if sid == "R1-C":
        from o2o_dps.track_a_phase2_environment_v1 import _shift_summons
        shift = gates.receipts[0].fired_at_ms - scene.waves[1]["route_start_ms"]
        events = _shift_summons(scene.build, shift).dynamic.effective_armor_events
    unlocks = {i: gate.fired_at_ms for gate in gates.receipts for i in gate.unlock_target_indexes}
    assert batch.schedule_complete and batch.next_cursor == len(events)
    assert sorted(r.schedule_index for r in batch.receipts) == list(range(len(events)))
    for receipt in batch.receipts:
        event = events[receipt.schedule_index]
        assert receipt.time_ms == event.time_ms + (unlocks[event.target_index] if event.relative_to_wave_unlock else 0)
    applied = [r.time_ms for r in batch.receipts if r.status in ("APPLIED", "NO_CHANGE")]
    assert applied == sorted(applied)


@pytest.mark.parametrize("complete,truncate", [(False, True), (False, False), (True, True)])
def test_p0_08_terminal_armor_requires_complete_schedule_and_all_receipts(monkeypatch, complete, truncate):
    read = SimulatorBridgeDynamicV6.dynamic_armor_receipts

    def incomplete(bridge):
        batch = read(bridge)
        assert batch.schedule_complete and batch.receipts
        receipts = batch.receipts[:-1] if truncate else batch.receipts
        return replace(batch, schedule_complete=complete, receipts=receipts, next_cursor=len(receipts))

    monkeypatch.setattr(SimulatorBridgeDynamicV6, "dynamic_armor_receipts", incomplete)
    with pytest.raises(ValueError, match="incomplete terminal armor"):
        run_lane("S5", SEED, BRIDGE)


def test_p0_08_armor_receipts_reject_tampering_and_keep_absolute_order():
    from o2o_dps.sim_bridge import DynamicTargetHealthV1, SimBridgeProtocolError
    from o2o_dps.sim_bridge_dynamic_v2 import (
        DYNAMIC_TARGET_SEMANTICS_SCHEMA_V2, DynamicEffectiveArmorEventV2,
        DynamicTargetSemanticsConfigV2, _armor_batch_v2,
    )

    events = (DynamicEffectiveArmorEventV2(0, 10, 1, 1500, True),
              DynamicEffectiveArmorEventV2(1, 20, 0, 2400))
    config = DynamicTargetSemanticsConfigV2(
        tuple(DynamicTargetHealthV1(i, 5000) for i in range(2)), effective_armor_events=events)

    def receipt(event, at):
        return dict(schedule_index=event.schedule_index, time_ms=at, target_index=event.target_index,
                    requested_effective_armor=event.effective_armor, previous_target_armor=4000,
                    resulting_target_armor=event.effective_armor, status="APPLIED")

    def check(rows, unlocks=None, cfg=config):
        raw = dict(schema=DYNAMIC_TARGET_SEMANTICS_SCHEMA_V2, config_digest=cfg.content_sha256,
                   environment_generation=1, cursor=0, next_cursor=2, schedule_complete=True, receipts=rows)
        return _armor_batch_v2(raw, requested_cursor=0, generation=1, config=cfg, unlock_times_ms=unlocks)

    early, late = receipt(events[1], 20), receipt(events[0], 35)
    check([early, late])
    check([early, late], {1: 25})
    canceled = dict(late, status="CANCELED_ENCOUNTER_FINISHED", resulting_target_armor=4000, time_ms=10)
    check([early, canceled], {})
    for rows, gates in (
        ([early, early], None), ([early, dict(late, schedule_index=2)], None),
        ([late, early], None), ([early, late], {1: 24}), ([early, late], {}),
        ([dict(late, time_ms=9), early], None), ([early, dict(canceled, time_ms=11)], {}),
    ):
        with pytest.raises(SimBridgeProtocolError):
            check(rows, gates)
    absolute = replace(config, effective_armor_events=(replace(events[0], relative_to_wave_unlock=False,
                                                              time_ms=20), events[1]))
    with pytest.raises(SimBridgeProtocolError):
        check([early, dict(late, time_ms=20)], cfg=absolute)


@pytest.mark.parametrize("order", [(6, 4, 6), (4, 6, 4)])
def test_p0_09_live_mixed_load_bindings(order):
    from o2o_dps.sim_bridge import SimBridgeProtocolError

    route = build_scene("R1-C", v30_profile="v30_B").build
    solo = build_scene("S6").build
    with SimulatorBridgeDynamicV6(V30_BRIDGE) as bridge:
        for version in order:
            if version == 6:
                bridge.load_dynamic_v6(route.request, SEED, route.dynamic, route.route_gates)
                assert bridge.route_death_gate_state().next_gate_index == 0
            else:
                bridge.load_dynamic_v4(solo.request, SEED, solo.dynamic)
                with pytest.raises(SimBridgeProtocolError, match="not route"):
                    bridge.route_death_gate_state()
            current = bridge.state()
            assert ("route_death_gates" in current) == (version == 6)
            want = route.dynamic if version == 6 else solo.dynamic
            assert bridge.parsed_dynamic_state(current).target_semantics.config_digest == want.content_sha256
            bridge.configure_press_clock(250)


def test_p0_09_live_route_replaced_by_each_earlier_dynamic_load():
    from o2o_dps.sim_bridge import SimBridgeProtocolError
    from o2o_dps.sim_bridge_dynamic_v4 import _v2_projection, _v3_projection
    from o2o_dps.sim_bridge_dynamic_v5 import PlayerStateCheckpointV1

    route = build_scene("R1-C").build
    pack = build_scene("S4").build
    checkpoint = PlayerStateCheckpointV1(35, "BERSERKER", 700, (), 900, None, "NONE")
    with SimulatorBridgeDynamicV6(BRIDGE) as bridge:
        for load, args in (
            (bridge.load_dynamic_v2, (_v2_projection(pack.dynamic),)),
            (bridge.load_dynamic_v3, (_v3_projection(pack.dynamic),)),
            (bridge.load_dynamic_v4, (pack.dynamic,)),
            (bridge.load_dynamic_v5, (pack.dynamic, checkpoint)),
        ):
            bridge.load_dynamic_v6(route.request, SEED, route.dynamic, route.route_gates)
            assert bridge.route_death_gate_state().gates
            loaded = load(pack.request, SEED, *args)
            assert bridge.state()["time_ms"] == loaded.state["time_ms"]
            with pytest.raises(SimBridgeProtocolError, match="not route-v6 bound"):
                bridge.route_death_gate_state()


def test_p1_04_calibrated_wire_round_trip_and_two_armor_clocks():
    from o2o_dps.sim_bridge_dynamic_v2 import DynamicEffectiveArmorEventV2
    from o2o_dps.sim_bridge_dynamic_v4 import dynamic_target_semantics_config_from_wire_v4 as parse

    route = build_scene("R1-C", v30_profile="v30_B").build
    assert parse(json.loads(json.dumps(route.dynamic.to_wire()))) == route.dynamic
    index = route.route_gates.owned_unlock_target_indexes[0]
    events = (DynamicEffectiveArmorEventV2(0, 0, index, 3000), DynamicEffectiveArmorEventV2(1, 0, index, 1500, True))
    simultaneous = replace(route.dynamic, effective_armor_events=events)
    assert parse(simultaneous.to_wire()) == simultaneous
    with pytest.raises(ValueError, match="duplicate"):
        replace(simultaneous, effective_armor_events=(events[0], replace(events[1], relative_to_wave_unlock=False)))
    invalid = simultaneous.to_wire()
    invalid["effective_armor_events"][1]["relative_to_wave_unlock"] = 1
    with pytest.raises(ValueError):
        parse(invalid)
    with SimulatorBridgeDynamicV6(V30_BRIDGE) as bridge:
        bridge.load_dynamic_v6(route.request, SEED, simultaneous, route.route_gates)
        initial = bridge.dynamic_armor_receipts()
        assert not initial.schedule_complete and [r.schedule_index for r in initial.receipts] == [0]


def test_p1_04_live_typed_target_metadata_and_legacy_defaults():
    from o2o_dps.sim_bridge_dynamic_v4 import _v2_projection, _v3_projection

    build = build_scene("S4", v30_profile="v30_B", v30_calibration={"target_allowed_schools": {"0": ["FROST"]}}).build
    with SimulatorBridgeDynamicV6(V30_BRIDGE) as bridge:
        bridge.load_dynamic_v2(build.request, SEED, _v2_projection(build.dynamic))
        assert bridge.parsed_dynamic_state()[1].targets[0].base_armor == 4000
        bridge.load_dynamic_v3(build.request, SEED, _v3_projection(build.dynamic))
        assert bridge.parsed_dynamic_state().target_semantics.targets[0].base_armor == 4000
        raw = bridge.load_dynamic_v4(build.request, SEED, build.dynamic).state
        target = bridge.parsed_dynamic_state(raw).target_semantics.targets[0]
        assert target.base_armor == 4000 and target.physical_immune
        for key in ("base_armor", "physical_immune"):
            del raw["dynamic_target_semantics"]["targets"][0][key]
        legacy = bridge.parsed_dynamic_state(raw).target_semantics.targets[0]
        assert legacy.base_armor is None and not legacy.physical_immune


@pytest.mark.parametrize("seed", [0, -1])
def test_p0_07_worker_and_coordinator_reject_nonpositive_seeds(seed, tmp_path):
    from scripts import development_track_a_phase2_remote_v1 as hpc
    from scripts import development_track_a_phase2_worker_v1 as worker

    with pytest.raises(ValueError, match="positive"):
        worker.main(["--seed", str(seed), "--scenario-id", "S4", "--output", str(tmp_path / "out")])
    with pytest.raises(ValueError, match="positive"):
        hpc.Plan("revision", "phase2_matrix", ("S4",), 1, seed, "", None, {})


def test_p0_11_remote_auto_selects_verified_linux_bridge(capsys, tmp_path, monkeypatch):
    import shlex
    from scripts import development_track_a_phase2_remote_v1 as hpc
    from scripts import development_track_a_phase2_worker_v1 as worker

    monkeypatch.setattr(hpc.p1, "sources_v1", lambda: (hpc.WORKER,))
    v30_hash = "047b00939fb29d30060f1652c6de81272e15398717d7979ad7632b5498f683dc"
    v29_hash = "33f26bf9efddbb25ffa8c47849a598246b68903f83f1d441dfbded97f7eada43"
    for flags, expected, expected_hash in (
        (["--v30-profile", "v30_B"], V30_BRIDGE, v30_hash),
        (["--scenarios", "R1-C", "--s6-empirical-armor"], V30_BRIDGE, v30_hash),
        (["--scenarios", "R1-B", "--armor-mode", "empirical"], V30_BRIDGE, v30_hash),
        (["--scenarios", "S4"], BRIDGE, v29_hash),
    ):
        assert hpc.main(["submit", "--dry-run", *flags]) == 0
        receipt = hpc._response(capsys.readouterr().out)
        command = shlex.split(receipt["example"]["cmd"])
        assert Path(receipt["bridge"]) == expected and receipt["bridge_sha256"] == expected_hash
        assert command[command.index("--bridge-sha256") + 1] == expected_hash
        assert command[command.index("--shard-timeout-s") + 1] == "600"
        assert command[command.index("--max-entries") + 1] == "15"
    bad = ["--v30-profile", "v30_B", "--bridge", str(BRIDGE)]
    with pytest.raises(ValueError, match="incompatible bridge"):
        hpc.main(["submit", "--dry-run", *bad])
    with pytest.raises(ValueError, match="incompatible bridge"):
        worker.main(["--seed", str(SEED), "--scenario-id", "S4", "--output", str(tmp_path / "out"), *bad])
    with pytest.raises(ValueError, match="legacy coupled ticks"):
        hpc.main(["submit", "--dry-run", "--scenarios", "S4,R1-C", "--legacy-coupled-ticks"])


def test_p0_11_worker_autoselects_v30_and_verifies_override(tmp_path, monkeypatch):
    from scripts import development_track_a_phase2_worker_v1 as worker

    def run(mode, sid, seed, bridge, **params):
        assert bridge == V30_BRIDGE and params["require_s6_fixture"]
        return {"bridge_sha256": worker.digest(bridge), "config": {"policy_sha256": None}}

    monkeypatch.setattr(worker, "run_phase2_shard", run)
    args = ["--seed", str(SEED), "--scenario-id", "S6", "--v30-profile", "v30_B",
            "--output", str(tmp_path / "out")]
    assert worker.main(args) == 0
    fake = tmp_path / V30_BRIDGE.name
    fake.write_bytes(b"wrong binary")
    with pytest.raises(ValueError, match="incompatible bridge"):
        worker.main([*args, "--bridge", str(fake)])


def test_p0_12_bounded_ssh_control_upload_and_deadline(monkeypatch, tmp_path):
    import subprocess
    from scripts import development_track_a_phase2_remote_v1 as hpc

    calls = []
    now = [0.0]

    def timeout(*args, **kwargs):
        calls.append(kwargs["timeout"])
        raise subprocess.TimeoutExpired("ssh", kwargs["timeout"], stderr=b"node unreachable")

    scheduler = SimpleNamespace(run_on=timeout, _ssh_base_arg_variants=lambda node: [["ssh", node]])
    monkeypatch.setattr(hpc, "time", SimpleNamespace(monotonic=lambda: now[0],
                                                    sleep=lambda delay: now.__setitem__(0, now[0] + delay)))
    monkeypatch.setattr(hpc.subprocess, "run", timeout)
    with pytest.raises(RuntimeError, match="8 attempts.*node unreachable"):
        hpc._control(scheduler, "echo test")
    assert len(calls) == 8
    calls.clear()
    source = tmp_path / "source"
    source.write_bytes(b"data")
    with pytest.raises(RuntimeError, match="3 attempts.*node unreachable"):
        hpc._upload_file_ssh_v1(scheduler, source, "dst", max_attempts=3)
    assert len(calls) == 3
    calls.clear()
    with pytest.raises(RuntimeError, match="1 attempts"):
        hpc._control(scheduler, "echo test", deadline=now[0] + 0.25)
    assert calls == [0.25]
    scheduler.run_on = lambda *args, **kwargs: (2, "", "bad invocation")
    with pytest.raises(RuntimeError, match="rc=2.*bad invocation"):
        hpc._control(scheduler, "exit 2")


@pytest.mark.parametrize("prefix", ["", "{"])
def test_p0_12_bridge_kills_hung_or_partial_response(prefix):
    import sys
    from o2o_dps.sim_bridge import SimBridgeProtocolError, SimulatorBridge

    script = f"import sys,time; sys.stdin.readline(); sys.stdout.write({prefix!r}); sys.stdout.flush(); time.sleep(8)"
    with SimulatorBridge(sys.executable, arguments=("-c", script), response_timeout_s=0.15) as bridge:
        with pytest.raises(SimBridgeProtocolError, match="response timeout.*state"):
            bridge.state()
        assert bridge._process.poll() is not None


def test_p0_12_worker_watchdog_preserves_failure_evidence(monkeypatch, tmp_path):
    import sys
    from o2o_dps.sim_bridge import SimulatorBridge
    from scripts import development_track_a_phase2_worker_v1 as worker

    output = tmp_path / "shard.json"
    children = []

    def stalled(args):
        script = "import time; time.sleep(8)"
        with SimulatorBridge(sys.executable, arguments=("-c", script)) as bridge:
            children.append(bridge._process)
            bridge.state()

    monkeypatch.setattr(worker, "_run", stalled)
    with pytest.raises(TimeoutError, match="watchdog"):
        worker.main(["--seed", str(SEED), "--scenario-id", "S4", "--output", str(output),
                     "--shard-timeout-s", "0.15"])
    assert not output.exists() and children[0].poll() is not None
    evidence = json.loads((tmp_path / "shard.json.failure.json").read_bytes())
    assert evidence["seed"] == SEED and evidence["status"] == "TIMEOUT"


def test_p0_03_option_prep_uses_session_sweeping_cost():
    expensive = state(SS, BR, stance="battle", rage=25)
    affordable = replace(expensive, sweeping_strikes_cost=20)
    for threshold in (0, 20, 30):
        opt = OptionController(enabled="O3", sweeping_cost=threshold)
        assert opt.params.sweeping_cost == (threshold or 30)
        assert opt.decide(affordable, None) == SS
        assert OptionController(enabled="O3", sweeping_cost=threshold).decide(expensive, None) == BR


@pytest.mark.parametrize("seed", [0, -1, True, 1.0])
def test_p0_07_option_collection_and_training_reject_invalid_seeds(seed):
    from o2o_dps.track_a_option_teacher_v2 import collect_option_advantages

    with pytest.raises(ValueError, match="seed"):
        collect_option_advantages("S4", seed, lambda tape: pytest.fail("invalid seed reached rollout"))
    with pytest.raises(ValueError, match="seed"):
        distill_sparse_option_guards([{"scenario_id": "S4", "seed": seed}])
    with pytest.raises(ValueError, match="seed"):
        DistilledOptionPolicyV2(training_groups=(("S4", seed),))
    with pytest.raises(ValueError, match="seed"):
        distill_sparse_option_guards([], eval_seeds=[seed])


def test_p0_07_cross_fit_keeps_all_scenarios_of_a_seed_together():
    rows = [{"scenario_id": sid, "seed": SEED, "option_id": "WAIT",
             "visible_features": {"rage": 50}, "delta_dps": 10} for sid in SCENARIOS]
    policy = distill_sparse_option_guards(rows, min_support=1)
    assert len(policy.training_groups) == 6
    assert policy.n_unique_seeds == 1 and not policy.guards
    data = policy.to_dict()
    data.pop("train_seeds")
    assert DistilledOptionPolicyV2.from_dict(data).train_seeds == (SEED,)
    for bad in (dict(data, train_seeds=[]), dict(data, training_groups=[["S4", SEED]] * 2),
                dict(data, training_groups=[["S4"]])):
        with pytest.raises(ValueError, match="training"):
            DistilledOptionPolicyV2.from_dict(bad)
    with pytest.raises(ValueError, match="disjoint"):
        distill_sparse_option_guards(rows, eval_seeds=[SEED])
    independent = [dict(r, seed=SEED + i) for i in range(6) for r in rows]
    guard, = distill_sparse_option_guards(independent).guards
    assert guard["fold_count"] == 3
    assert guard["support"] == guard["cross_fit"]["support"] == 6


def test_p1_01_options_retarget_return_ttk_and_teacher_exclude_immune_targets():
    from o2o_dps.track_a_option_teacher_v2 import OptionReplayTape

    pack = state(available(EXECUTE, legal=False), boss_indexes=(2,), physical_immune_indexes=(2,),
                 attackable_target_indexes=(0, 1, 2), target_health_by_index={0: 50000, 1: 3000, 2: 99000},
                 target_health_pct_by_index={0: 100, 1: 10, 2: 15})
    assert pack.physical_attackable_target_indexes == (0, 1)
    assert OptionController(enabled=True).decide(replace(pack, target_index=2), EXECUTE) == "target:0"
    tape = OptionReplayTape()
    opt = OptionController(enabled="O4", tape=tape)
    assert opt.decide(pack, None) == "target:1" and opt.memory.return_target == 0
    assert "target:1" in tape.points[0].legal and "target:2" not in tape.points[0].legal
    assert opt.decide(state(EXECUTE, target_index=1, now_ms=1250, target_hp_pct=10), None) == EXECUTE
    # The original return target became immune while the option was active.
    assert opt.decide(replace(pack, target_index=1, now_ms=1500, physical_immune_indexes=(0, 2)), None) is None
    pool = OptionController(enabled="O5")
    start = state(DW, physical_immune_indexes=(1,), target_health_by_index={0: 40000, 1: 1000000})
    assert pool.decide(start, DW, has_next_wave=True) == DW
    end = replace(start, now_ms=2000, target_health_by_index={0: 10000, 1: 999999})
    assert pool.decide(end, DW, has_next_wave=True) is None
    assert pool.memory.wave_ttk_ms == pytest.approx(1000 / 3)
    assert pool.memory.dps_by_index == {0: 30000}


def test_p1_02_live_stratification_covers_all_five_families_and_phases():
    from o2o_dps.track_a_option_teacher_v2 import DEFAULT_MAX_ENTRIES, OptionReplayTape, _stratified_entries

    tape = OptionReplayTape()
    _, score = run_lane("R1-C", SEED, V30_BRIDGE, v30_profile="v30_B", tape=tape, trace=True)
    tape.validate(score)
    chosen = _stratified_entries(tape.points, DEFAULT_MAX_ENTRIES)
    assert len(set(chosen)) == 15
    points = [tape.points[i] for i in chosen]
    assert {p.wave for p in points} == {0, 1}
    assert len({p.base_action for p in points}) > 1
    assert len({p.features["wave_age_ms"] // 10000 for p in points}) > 1
    families = {offer.split("_")[0] for p in points for offer in p.offers}
    assert families == {"O1", "O2", "O3", "O4", "O5"}


def test_p1_03_live_expert_delegation_bypasses_supplied_wait_guard(tmp_path):
    policy = DistilledOptionPolicyV2(({"option_id": "WAIT", "predicates": [["rage", ">=", 0]]},),
                                     training_groups=(("S4", SEED + 1),))
    artifact = tmp_path / "wait.json"
    artifact.write_text(json.dumps(policy.to_dict()))
    shard = run_phase2_shard("option_collect", "S4", SEED, V30_BRIDGE, max_entries=1,
                             v30_profile="v30_B", policy_artifact=artifact)
    rows = {r["intervention"]: r for r in shard["advantage_rows"]}
    ref, expert = rows["REFERENCE_POLICY"], rows["EXPERT_DELEGATE"]
    assert ref["reference_action"] is None and ref["proposal"] is None and not ref["changed"]
    assert expert["proposal"] == expert["base_action"] == "warrior.berserker_stance"
    assert expert["option_id"] == "DELEGATE" and expert["changed"] and rows["WAIT"]["proposal"] is None
    assert shard["family_coverage_counts"] == {"O1": 1, "O2": 0, "O3": 0, "O4": 0, "O5": 0}
    assert reduce_phase2_shards([shard])["family_coverage_counts"] == shard["family_coverage_counts"]


def test_p1_07_option_waits_and_native_receipts_are_distinct():
    opts = OptionController(enabled="O2")
    single = state(SLAM, available(WW, 6000), melee_count=1, target_hp_pct=20)
    assert opts.decide(single, SLAM) is None
    counts = opts.telemetry["O2"]
    assert counts["waits_acknowledged"] == counts["entries"] == 1
    assert counts["accepted_native_submissions"] == counts["accepted"] == 0
    opts = OptionController(enabled="O1")
    assert opts.decide(state(WW), None) == WW
    counts = opts.telemetry["O1"]
    assert counts["accepted_native_submissions"] == 0
    opts.on_accepted(WW)
    assert counts["accepted_native_submissions"] == counts["accepted"] == 1
    assert counts["waits_acknowledged"] == 0


def test_p0_01_live_future_s6_spawns_do_not_grant_o3(monkeypatch):
    scene = build_scene("S6", v30_profile="v30_B")
    dynamic = scene.build.dynamic
    assert dynamic.idle_advance_horizon_ms == 95306
    future = tuple(replace(e, time_ms=95306) if e.time_ms > 0 else e
                   for e in dynamic.attackability_events)
    assert future != dynamic.attackability_events
    delayed = replace(scene, build=replace(scene.build, dynamic=replace(dynamic, attackability_events=future)))
    press = TrackAPressSessionV1.press
    openings = []

    class FirstPressComplete(Exception):
        pass

    def first_press(session, bridge, raw):
        assert raw["time_ms"] == 0
        visible = session.visible_state(raw, bridge.actions())
        press(session, bridge, raw)
        openings.append((visible, session.policy(visible), session._permissions, session.accepted,
                         dict(session._binding.permissions)))
        raise FirstPressComplete

    monkeypatch.setattr(TrackAPressSessionV1, "press", first_press)
    for variant in (scene, delayed):
        with pytest.raises(FirstPressComplete):
            run_lane("S6", SEED, V30_BRIDGE, scene=variant, base="contra", options=True, allow_1t_precast=True)
    original, modified = openings
    assert original[:4] == modified[:4]
    assert original[0].attackable_target_indexes == (0,) and original[1] == DW
    assert original[2]["sweeping_strikes"] and original[3][0].key == SS
    assert original[4]["sweeping_strikes"] and not modified[4]["sweeping_strikes"]


@pytest.mark.parametrize("sid,template", [
    ("R1-C", "S4_HOLD_SS_FOR_S6"), ("S6", "S6_SS_ADD_WINDOW_ONLY"),
])
def test_p0_02_live_hold_blocks_o3_precast(sid, template):
    _, row = run_lane(sid, SEED, V30_BRIDGE, base="contra", controller=MacroControllerV2(template),
                      v30_profile="v30_B", options=True, allow_1t_precast=True, trace=True)
    assert row["macro_decisions"]["sweeping_strikes.HOLD"] > 0
    assert (0, 0, "sweeping_strikes", "HOLD", None, template) in row["proposal_trace"]
    first_allowed = row["pulls_ms"][1] if sid == "R1-C" else 713
    assert all(t >= first_allowed for t, key, _ in row["action_trace"] if key == SS)


@pytest.mark.parametrize("expert", ["cat", "contra"])
def test_p0_03_live_native_experts_cast_at_25_rage(expert, monkeypatch):
    decide = TrackAPressSessionV1._decide
    casts = []

    def observe(session, s):
        choice = decide(session, s)
        if choice == SS:
            assert s.ready(SS) and "sweeping_strikes" in session._binding.profile.eligible_resources(s)
            casts.append((s.now_ms, s.rage, s.sweeping_strikes_cost))
        return choice

    monkeypatch.setattr(TrackAPressSessionV1, "_decide", observe)
    _, row = run_lane("S4", SEED, V30_BRIDGE, v30_profile="v30_B", macro="Native", base=expert)
    assert casts[0] == (1250, 25, 20)
    assert row["activation_ms"]["sweeping_strikes"][0] == 1250
    assert SweepingPrepRequest().action(state(SS, BR, stance="battle", rage=25, sweeping_strikes_cost=20)) is None


def test_p0_03_zero_sweeping_cost_uses_go_default():
    assert TrackAStateV1().sweeping_strikes_cost == 30
    _, row = run_lane("S4", SEED, V30_BRIDGE, v30_calibration={"sweeping_rage_cost": 0}, options=True)
    assert row["sweeping_strikes_cost"] == 30 and not row["track_a_v30_active"]


@pytest.mark.parametrize("macro_name", ["Native", "M_E", "M_O_v2"])
@pytest.mark.parametrize("expert", ["cat", "contra"])
@pytest.mark.parametrize("sid", ["S4", "S6"])
def test_p0_04_empty_guards_and_passive_tape_exact_trajectory(sid, expert, macro_name):
    from o2o_dps.track_a_option_teacher_v2 import OptionReplayTape

    treatment = ({"macro_table": MacroV2PolicyTable(base_expert=expert, selected={sid: "M_E"})}
                 if macro_name == "M_E" else {"macro": macro_name})
    with SimulatorBridgeDynamicV6(BRIDGE) as native:
        def play(**residual):
            return run_lane(sid, SEED, BRIDGE, native=native, base=expert, trace=True, **treatment, **residual)[1]

        original = play()
        if macro_name == "M_E":
            assert original["macro_template"] == "M_E"
        tape = OptionReplayTape()
        for row in (play(option_policy=DistilledOptionPolicyV2()), play(tape=tape)):
            for key in ("_accepted", "action_trace", "damage_trace", "duration_ms", "total_damage", "dps"):
                assert row[key] == original[key]
        tape.validate(row)


@pytest.mark.parametrize("expert", ["cat", "contra"])
@pytest.mark.parametrize("macro_name", ["Native", "M_E"])
def test_p0_04_factorial_zero_matches_matrix_baseline(expert, macro_name):
    from o2o_dps.track_a_phase2_runner_v1 import _specs

    cells = dict(_specs("ablation_h1_h3", "S4", expert, None, None, 1500))
    zero = cells[f"{expert}_{macro_name}_H10_H3a0_H3b0"]
    with SimulatorBridgeDynamicV6(BRIDGE) as native:
        def play(**spec):
            return run_lane("S4", SEED, BRIDGE, native=native, trace=True, **spec)[1]

        baseline = play(base=expert, macro=macro_name)
        if expert == "contra" and macro_name == "M_E":
            assert round(baseline["dps"], 2) == 2841.83
        for spec in (zero, dict(base=expert, macro=macro_name, factors=Factors())):
            row = play(**spec)
            assert row["factors"] is not None
            for key in ("_accepted", "action_trace", "damage_trace", "duration_ms", "total_damage", "dps"):
                assert row[key] == baseline[key]


def test_p1_03_passive_tape_preserves_supplied_wait_controller():
    from o2o_dps.track_a_option_teacher_v2 import OptionReplayTape

    table = MacroV2PolicyTable(base_expert="contra", selected={"S4": "M_E"})
    policy = DistilledOptionPolicyV2(({"option_id": "WAIT", "predicates": [["rage", ">=", 0]]},),
                                     training_groups=(("S4", SEED + 1),))
    with SimulatorBridgeDynamicV6(BRIDGE) as native:
        def play(tape=None):
            return run_lane("S4", SEED, BRIDGE, native=native, macro_table=table, trace=True,
                            options=OptionController(policy=policy), tape=tape)[1]

        original = play()
        tape = OptionReplayTape()
        recorded = play(tape)
        tape.validate(recorded)
        assert sum(p.kind == "WAIT" for p in tape.points) == 89
        assert recorded["macro_template"] == "M_E" and round(recorded["dps"], 2) == 775.05
        assert recorded["interventions"]["WAIT"]["entries"] == 89
        for key in ("_accepted", "action_trace", "damage_trace", "interventions", "duration_ms", "dps"):
            assert recorded[key] == original[key]


@pytest.mark.parametrize("expert,expected", [("cat", "trinket.13"), ("contra", CLEAVE)])
def test_p0_05_live_delegate_preserves_native_priority_at_3250(expert, expected, monkeypatch):
    decide = Arbitration.decide
    results = []

    def check(arb, session, s, ready):
        first = s.now_ms == 3250 and not results
        before = arb.modes.copy()
        choice = decide(arb, session, s, ready)
        if first:
            assert set(arb.modes - before) == {(r, "DELEGATE") for r in session._macro}
            results.append((session.policy(s), choice))
        return choice

    monkeypatch.setattr(Arbitration, "decide", check)
    _, row = run_lane("S4", SEED, BRIDGE, base=expert, trace=True,
                      controller=MacroControllerV2("S4_WW_CLEAVE_THEN_SS"))
    assert results == [(expected, expected)]
    assert next(k for t, k, _ in row["action_trace"] if t == 3250) == expected


@pytest.mark.parametrize("unsafe", ["slam", "queue", "option"])
def test_p0_06_bidirectional_pending_transition(unsafe):
    switch = HysteresisSwitcher(0)
    conditions = {"slam_remaining_ms": 100} if unsafe == "slam" else {"queue": CLEAVE} if unsafe == "queue" else {}
    for targets, before, after in [(1, "contra", "cat"), (2, "cat", "contra")]:
        s = state(classification="WORLDBOSS", melee_count=targets, wave_index=targets)
        assert switch.update(replace(s, **conditions), unsafe == "option") == before
        assert switch.pending == after
        assert switch.update(replace(s, now_ms=1250)) == after and switch.pending is None
    assert switch.transitions == 2


@pytest.mark.parametrize("seed", [3046120001, 3046120003])
def test_p0_06_live_s6_switches_only_at_safe_presses(monkeypatch, seed):
    update = HysteresisSwitcher.update
    transitions = []

    def check(switch, s, active_option=False):
        before = switch.cat
        expert = update(switch, s, active_option)
        if switch.cat != before:
            assert not s.slam_remaining_ms and not s.queue and not active_option
            transitions.append((s.now_ms, expert))
        return expert

    monkeypatch.setattr(HysteresisSwitcher, "update", check)
    _, row = run_lane("S6", seed, V30_BRIDGE, base="hysteresis_switcher", options=True, v30_profile="v30_B")
    assert len(transitions) == row["switcher_transitions"] >= 2
    assert any(t >= 53000 and expert == "contra" for t, expert in transitions)


@pytest.mark.parametrize("seed", [0, -1])
def test_p0_07_reject_seed_aliases_at_all_runner_and_macro_boundaries(seed):
    for run in (lambda: run_lane("S4", seed, BRIDGE),
                lambda: run_phase2_shard("option_collect", "S4", seed, BRIDGE),
                lambda: fit_macro_v2_policy(BRIDGE, ["S4"], [seed], "cat"),
                lambda: fit_macro_v2_policy(BRIDGE, ["S4"], [SEED], "cat", eval_seeds=[seed]),
                lambda: MacroV2PolicyTable(train_seeds=(seed,)),
                lambda: MacroV2PolicyTable.from_dict(dict(MacroV2PolicyTable().to_dict(), train_seeds=[seed])),
                lambda: TrackAPressSessionV1.load(None, None, seed, profile_for("cat"), lane_id="invalid"),
                lambda: validate_shard(dict(seed=seed, scenario_id="S4", mode="option_collect", config={}))):
        with pytest.raises(ValueError, match="seed"):
            run()


def test_p0_07_direct_macro_controller_preserves_training_seeds():
    table = MacroV2PolicyTable(train_seeds=(SEED, SEED + 1), selected={"S4": "S4_ALL_IN"})
    controller = table.controller("S4")
    assert controller.train_seeds == table.train_seeds
    with pytest.raises(ValueError, match="macro training seed"):
        run_lane("S4", SEED, BRIDGE, controller=controller)


def test_p0_07_reject_guards_with_stripped_training_groups():
    policy = distill_sparse_option_guards([
        dict(scenario_id="S4", seed=seed, option_id="WAIT", visible_features={"rage": 50}, delta_dps=20)
        for seed in (SEED, SEED + 1)
    ], min_support=2)
    assert policy.guards
    with pytest.raises(ValueError, match="training groups"):
        DistilledOptionPolicyV2(guards=policy.guards)
    stripped = dict(policy.to_dict(), training_groups=[], train_seeds=[], n_unique_seeds=0)
    with pytest.raises(ValueError, match="training groups"):
        OptionController(policy=stripped)
    with pytest.raises(ValueError, match="training groups"):
        run_lane("S4", SEED, BRIDGE, option_policy=stripped)


def test_p0_07_option_seed_overlap_direct_and_deserialized(tmp_path):
    policy = DistilledOptionPolicyV2(training_groups=(("S6", SEED),))
    data = policy.to_dict()
    del data["train_seeds"]
    for kwargs in [dict(option_policy=policy), dict(option_policy=data), dict(options=OptionController(policy=policy))]:
        with pytest.raises(ValueError, match="option training seed"):
            run_lane("S4", SEED, BRIDGE, **kwargs)
    path = tmp_path / "options.json"
    path.write_text(json.dumps({"options": {"contra": data}}))
    with pytest.raises(ValueError, match="option training seed"):
        run_phase2_shard("option_collect", "S4", SEED, BRIDGE, policy_artifact=path)


@pytest.mark.parametrize("profile,active,cost", [
    ("v30_armor_only", False, 30), ("v30_A", False, 30), ("v30_B", True, 20), ("v30_full", True, 20),
])
def test_p0_10_s4_effective_v30_activation_and_binary(profile, active, cost):
    _, row = run_lane("S4", SEED, V30_BRIDGE, v30_profile=profile)
    assert row["track_a_v30_active"] is active and row["sweeping_strikes_cost"] == cost
    with pytest.raises(ValueError, match="incompatible bridge"):
        run_lane("S4", SEED, BRIDGE, v30_profile=profile)


def test_p0_13_strict_resume_rejects_truncated_and_misbound_forks():
    from copy import deepcopy

    complete = run_phase2_shard("option_collect", "S4", SEED, V30_BRIDGE, v30_profile="v30_B", max_entries=1)
    validate_shard(json.loads(json.dumps(complete)))
    for key in ("rage", "delta_dps", "delta_damage"):
        invalid = [None, float("nan"), float("inf"), -float("inf"), "0", False]
        if key == "delta_dps":
            invalid.extend([10_000_001, -10_000_001])
        for value in invalid:
            damaged = deepcopy(complete)
            for row in damaged["advantage_rows"]:
                if key == "rage":
                    row["visible_features"][key] = value
                elif row["option_id"] == "WAIT":
                    row[key] = value
            with pytest.raises(ValueError):
                validate_shard(damaged)
    for field in ("switcher_transitions", "interventions", "actions", "skill_damage", "ww_casts",
                  "ww_diagnostics", "rage_metrics", "gcd_idle_breakdown_ms", "realized_dynamic_digest"):
        damaged = deepcopy(complete)
        del damaged["lanes"]["branch_0"][field]
        with pytest.raises(ValueError):
            validate_shard(damaged)
    for mutate in (
        lambda s: s.update(advantage_rows=[], gate1_receipts={"branch_0": s["gate1_receipts"]["branch_0"]}),
        lambda s: s["lanes"]["branch_0"].update(track_a_v30_active=False),
        lambda s: s["lanes"]["branch_0"].update(realized_build_hash="0" * 64),
        lambda s: s["gate1_receipts"]["branch_1"].update(realized_build_hash="0" * 64),
        lambda s: s["gate1_receipts"]["branch_2"].update(track_a_v30_active=False),
        lambda s: s["advantage_rows"][1].update(s["advantage_rows"][0]),
        lambda s: s["gate1_receipts"].update(fake=s["gate1_receipts"].pop("branch_1")),
        lambda s: s["gate1_receipts"]["branch_1"]["fork"].update(press=42),
        lambda s: s["lanes"]["branch_0"]["ww_casts"][0].pop("secondary_damage"),
        lambda s: s["lanes"]["branch_0"]["actions"].pop("slam"),
        lambda s: s["lanes"]["branch_0"]["skill_damage"].pop("Other"),
        lambda s: s["lanes"]["branch_0"].update(rage_metrics=None),
        lambda s: s["lanes"]["branch_0"]["interventions"].pop("O3"),
        lambda s: s["lanes"]["branch_0"]["interventions"].update(O1={}),
    ):
        damaged = deepcopy(complete)
        mutate(damaged)
        with pytest.raises(ValueError):
            reduce_phase2_shards([damaged])
    for mandatory in ("WAIT", "DELEGATE", "REFERENCE_POLICY"):
        damaged = deepcopy(complete)
        rows, receipts = damaged["advantage_rows"], damaged["gate1_receipts"]
        index = next(i for i, row in enumerate(rows) if row["option_id"] == mandatory)
        receipts.pop(rows.pop(index)["branch_id"])
        for i, row in enumerate(rows, 1):
            receipts[f"branch_{i}"] = receipts.pop(row["branch_id"])
            row["branch_id"] = f"branch_{i}"
        with pytest.raises(ValueError, match="incomplete option entry"):
            validate_shard(damaged)


@pytest.mark.parametrize("expert,options", [("cat", False), ("contra", False), ("contra", True)])
def test_p1_01_live_immune_primary_guard(expert, options):
    _, row = run_lane("S4", SEED, V30_BRIDGE, base=expert, macro="Native", options=options,
                      trace=True, v30_profile="v30_B", v30_calibration={"target_allowed_schools": {"0": ["FROST"]}})
    assert row["target_damage"][0]["physical_immune"]
    actions = row["action_trace"]
    assert any(k.startswith("target:") for _, k, _ in actions)
    assert not [(t, k) for t, k, target in actions if target == 0 and k in (WW, SLAM, CLEAVE, EXECUTE)]


@pytest.mark.parametrize("template,resource", [
    ("S5_OPENER_RECK_SUNDER5_OR_EXEC", "recklessness"),
    ("S6_HOLD_BURST_FOR_CLEAVE_OR_SUNDER", "death_wish"),
])
def test_p1_06_macro_uses_observed_armor_or_native_sunder(template, resource):
    from o2o_dps.track_a_native_capabilities_v1 import RESOURCE_ACTION_KEYS

    ctrl = macro(template=template)
    boss = state(RESOURCE_ACTION_KEYS[resource], classification="WORLDBOSS", melee_count=1,
                 manual_sunder_masked=True, target_index=1, effective_armor_by_index={0: 100, 1: 1501})
    assert boss.target_effective_armor == 1501 and not boss.armor_sunder_equivalent_met
    assert ctrl.propose(boss, None, resource).mode == "HOLD"
    for s in (replace(boss, effective_armor_by_index={1: 1500}),
              replace(boss, manual_sunder_masked=False, sunder_stacks=5),
              replace(boss, manual_sunder_masked=False, v30_active=True, effective_armor_by_index={1: 0})):
        assert s.armor_sunder_equivalent_met
        assert ctrl.propose(s, None, resource).mode == "USE"
    assert not state(effective_armor_by_index={0: 1000}).armor_sunder_equivalent_met


def test_p1_07_fixture_strict_mode_and_factor_waits(tmp_path, monkeypatch):
    from o2o_dps import track_a_phase2_environment_v1 as env
    from scripts import development_track_a_phase2_worker_v1 as worker

    assert build_scene("S6", require_s6_fixture=True).background_mode == "per_target_500ms"
    monkeypatch.setattr(env, "S6_FIXTURE", tmp_path / "missing.json")
    for sid in ("S6", "R1-C"):
        with pytest.raises(ValueError, match="required S6"):
            build_scene(sid, v30_profile="v30_B", require_s6_fixture=True)
        with pytest.raises(ValueError, match="required S6"):
            build_scene(sid)
        with pytest.raises(ValueError, match="required S6"):
            run_phase2_shard("phase2_matrix", sid, SEED, V30_BRIDGE, v30_profile="v30_B")
        with pytest.raises(ValueError, match="required S6"):
            worker.main(["--seed", str(SEED), "--scenario-id", sid, "--v30-profile", "v30_B",
                         "--output", str(tmp_path / "out")])
        assert build_scene(sid, s6_per_target_background=False).background_mode == "raid_trajectory"
        assert build_scene(sid, require_s6_fixture=False).background_mode == "raid_trajectory"
    arb = Arbitration("contra", None, None, Factors(h3b=True), press_ms=250, phase_ms=0, hysteresis_ms=1000)
    arb.interventions = {}
    assert arb._intervene("H3b_ww", SLAM, None) is None
    arb._count_acceptance(None)
    counts = arb.telemetry["H3b_ww"]
    assert counts["waits_acknowledged"] == 1 and counts["accepted"] == counts["accepted_native_submissions"] == 0
