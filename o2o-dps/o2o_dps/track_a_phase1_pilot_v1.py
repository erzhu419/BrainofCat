"""Paired Track A v29 pilot. The native bridge owns HP, casts and damage."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import time

from .sim_bridge_dynamic_v6 import ROUTE_GATE_APPLIED, SimulatorBridgeDynamicV6
from .track_a_capability_parity_receipt_v1 import (
    TrackACapabilityParityReceiptV1, native_build_hash, verify_track_a_capability_parity,
)
from .track_a_mvp_scenarios_v1 import SCENARIO_IDS, get_scenario
from .track_a_native_capabilities_v1 import (
    ACTION_RESOURCES, RESOURCE_ACTION_KEYS, TrackAPressSessionV1,
)
from .track_a_phase1_control_v1 import PRIOR_SEED, Probes, controllers, plan_route, profile_for, route_card
from .track_a_phase1_stats_v1 import reduce_shards, render_report
from .track_a_phase1_environment_v1 import (
    PRESS_MS, STOCK, RouteBackground, build_scene,
)

SCENARIOS = SCENARIO_IDS
LANES = ("L1_native_cat", "L2_native_contra", "L3_me_cat", "L4_me_contra",
         "L5_mo_cat", "L6_mo_contra", "L7_probe_cat", "L8_probe_contra")
PROBES = ("H1", "H2", "H3", "H4", "H5")
DEFAULT_PROBES = ("H1", "H3")
BRIDGE_SHA256 = "33f26bf9efddbb25ffa8c47849a598246b68903f83f1d441dfbded97f7eada43"
SCHEMA = "track_a_phase1_shard/v1"
_MODES = {"R1-B": "continuous_native_death_gates", "R1-A": "continuous_native_death_gates_static_boss_gear"}
_SKILLS = {45961: "Slam", 1680: "Whirlwind", 12723: "Sweeping Strikes", 26654: "Sweeping Strikes",
           20569: "Cleave", 25286: "Heroic Strike", 11567: "Heroic Strike", 20662: "Execute",
           20647: "Execute"}
_ACTIONS = tuple(RESOURCE_ACTION_KEYS) + (
    "slam", "slam_completed", "slam_canceled", "whirlwind", "cleave", "heroic_strike",
    "execute", "trinkets", "stance_switches", "gcd_idle_ms", "rage_wasted",
    "target_switches", "explicit_retargets", "rage_decay", "rage_cap_ms",
    "cleave_swings", "heroic_strike_swings", "slam_pending_at_end",
)


class _PilotSession(TrackAPressSessionV1):
    """Observe stance waste without modifying native rage or action legality."""
    wasted = 0.0
    prior = None

    def visible_state(self, raw, actions):
        s = super().visible_state(raw, actions)
        if self.prior and self.prior.stance != s.stance:
            self.wasted += max(0, self.prior.rage - 25)
        self.prior = s
        return s


def _load(bridge, scene, sid, seed, lane, stock, history, plan, enabled):
    gates = controllers(lane, sid, scene, plan, stock)
    probes = Probes(enabled)
    session = _PilotSession.load(
        bridge, scene.build, seed, profile_for(lane), lane_id=lane,
        resource_quantities=stock, initial_cooldown_offsets_ms=history,
        macro_controllers=gates, micro_probe=probes if enabled else None,
        sweeping_bloodrage_bridge="_me_" in lane or "H1" in enabled, allow_explicit_retarget=True,
    )
    bridge.configure_press_clock(PRESS_MS)
    return session, gates, probes


def _is_clear(scene, raw):
    rows = raw["dynamic_target_semantics"]["targets"]
    wave = scene.waves[-1]
    if wave["boss_guid"]:
        return next(rows[i]["dead"] for i in scene.groups[-1]
                    if scene.build.target_registry[i].guid == wave["boss_guid"])
    return all(t["dead"] for t in rows)


def _diagnose(bridge, session, raw, metrics, skills):
    session.observe_results(bridge)
    hits = bridge.dynamic_candidate_damage_receipts().receipts
    total = 0
    swings = set()
    for hit in hits:
        ref = hit.action
        name = "Melee" if ref.other_id == 7 else _SKILLS.get(ref.spell_id, "Other")
        if name in ("Cleave", "Heroic Strike") and hit.execution_id not in swings:
            swings.add(hit.execution_id)
            metrics[name.lower().replace(" ", "_") + "_swings"] += 1
        skills[name] += hit.applied_damage
        total += hit.applied_damage
    if not math.isclose(total, raw["dynamic_team_background"]["simulated_damage_applied"], abs_tol=1e-5):
        raise ValueError("native candidate damage does not reconcile")
    for a in session.accepted:
        key = ACTION_RESOURCES.get(a.key, a.key.split(".")[-1])
        metrics[key] += 1
        if key.endswith("_stance"):
            metrics["stance_switches"] += 1
        if key.startswith("trinket_slot"):
            metrics["trinkets"] += 1
    for event in session.results:
        if event.action.spell_id == 45961:
            metrics["slam_canceled" if event.outcome == "CANCELED" else "slam_completed"] += 1
    metrics["slam_pending_at_end"] = metrics["slam"] - metrics["slam_completed"] - metrics["slam_canceled"]
    metrics["rage_wasted"] += session.wasted
    return TrackACapabilityParityReceiptV1.from_session(session)


def _play(bridge, scene, sid, seed, lane, stock, history, plan, enabled, metrics, skills,
          *, first_press_only=False):
    session, gates, probes = _load(bridge, scene, sid, seed, lane, stock, history, plan, enabled)
    background = RouteBackground(scene)
    wave_index, start, previous = -1, 0, None
    pulls, executes = [], []
    while True:
        raw = bridge.advance()
        now = raw["time_ms"]
        if raw["finished"] or _is_clear(scene, raw):
            break
        if now >= scene.build.dynamic.idle_advance_horizon_ms:
            raise ValueError("native pilot exceeded its environment horizon")
        applied = [r for r in raw.get("route_death_gates", {}).get("gates", ())
                   if r["status"] == ROUTE_GATE_APPLIED]
        n = len(applied)
        if n != wave_index:
            if n != wave_index + 1:
                raise ValueError("missing native wave transition")
            wave_index = n
            start = applied[-1]["unlock_at_ms"] if n else 0
            if n:
                probes = Probes(enabled)
                session._micro_probe = probes if enabled else None
            wave = scene.waves[n]
            pulls.append(start)
            for ctrl in gates.values():
                ctrl.begin_wave(wave["encounter_id"], wave["frame"], start)
        if raw["num_targets"]:
            raw = background.apply(bridge, raw, n, now - start)
            if raw["finished"] or _is_clear(scene, raw):
                break
        if raw["num_targets"]:
            if raw["target_index"] not in scene.groups[n]:
                raise ValueError("selected target outside current death-gated wave")
            if enabled:
                i = probes.target(raw, session.execute_cost)
                if i is not None:
                    changed = bridge.set_target(i)
                    if not changed.changed or changed.target_index != i:
                        raise ValueError("native target change failed")
                    raw = changed.state
                    metrics["explicit_retargets"] += 1
            index = raw["target_index"]
            if previous is not None and index != previous:
                metrics["target_switches"] += 1
            previous = index
            if not executes and raw["target_health_percent"] <= 20 and (
                    scene.build.target_registry[index].classification == "WORLDBOSS"):
                executes.append(now - start)
            raw = session.press(bridge, raw)
            if not raw["gcd_remaining_ms"] and not raw.get("current_cast"):
                metrics["gcd_idle_ms"] += PRESS_MS
            if raw["power"]["current"] == 100:
                metrics["rage_cap_ms"] += PRESS_MS
            if first_press_only or raw["finished"] or _is_clear(scene, raw):
                break
        bridge.finish_press()
    if not first_press_only:
        if not _is_clear(scene, raw) or len(pulls) != len(scene.waves):
            raise ValueError(f"{lane} failed to clear {sid} at {raw['time_ms']} ms")
        if scene.build.route_gates:
            receipts = bridge.route_death_gate_receipts().receipts
            if [g.fired_at_ms for g in receipts] != pulls[1:] or any(
                    g.fired_at_ms - g.triggered_at_ms != g.gap_ms for g in receipts):
                raise ValueError("native wave succession disagrees with route")
    receipt = _diagnose(bridge, session, raw, metrics, skills)
    return receipt, session, raw, pulls, executes


def _lane(bridge, scenario, scene, seed, lane, plan, probes, *, preflight=False):
    sid = scenario["scenario_id"]
    metrics = Counter(dict.fromkeys(_ACTIONS, 0))
    skills = Counter(dict.fromkeys(sorted(set(_SKILLS.values()) | {"Melee", "Other"}), 0.0))
    history = scenario["initial_cooldown_offsets_ms"] if sid.startswith("R") else {}
    enabled = probes if "_probe_" in lane else ()
    receipt, session, raw, pulls, executes = _play(
        bridge, scene, sid, seed, lane, dict(STOCK), history, plan, enabled, metrics, skills,
        first_press_only=preflight)
    initiators = {}
    for a in session.accepted:
        if a.key in ACTION_RESOURCES:
            initiators.setdefault(ACTION_RESOURCES[a.key], []).append(a.time_ms)
    return receipt, {
        "total_damage": sum(skills.values()), "duration_ms": raw["time_ms"],
        "clear": True, "completed": True, "technical_invalids": session.technical_invalids,
        "actions": dict(metrics), "skill_damage": dict(skills), "activation_ms": initiators,
        "pulls_ms": pulls, "boss_execute_ms": executes, "carry": [],
        "owner_macro": list(receipt.macro_resources), "probe_ids": list(enabled),
    }


def _selection(lanes, probes):
    if not lanes or tuple(lanes) != tuple(x for x in LANES if x in lanes):
        raise ValueError("expected distinct manifest lanes in order")
    if tuple(probes) != tuple(x for x in PROBES if x in probes):
        raise ValueError("expected distinct H1..H5 probes in order")


def run_shard(scenario_id, seed, bridge, lanes=LANES, probes=DEFAULT_PROBES):
    """All eight bindings are checked even when requesting only a subset."""
    start = time.monotonic()
    _selection(lanes, probes)
    if type(seed) is not int or seed == PRIOR_SEED:
        raise ValueError("invalid seed or collision with the independent planner seed")
    bridge = Path(bridge).resolve()
    if sha256(bridge.read_bytes()).hexdigest() != BRIDGE_SHA256:
        raise ValueError("expected the frozen Linux v29 bridge")
    os.environ["GOMAXPROCS"] = "1"
    scenario = get_scenario(scenario_id)
    history = scenario["initial_cooldown_offsets_ms"] if scenario_id.startswith("R") else {}
    scene = build_scene(scenario)
    plan = plan_route(bridge, route_card(scenario), history)
    receipts, scores = [], {}
    with SimulatorBridgeDynamicV6(bridge) as native:
        for lane in LANES:
            receipt, row = _lane(native, scenario, scene, seed, lane, plan, probes,
                                 preflight=lane not in lanes)
            receipts.append(receipt)
            if lane in lanes:
                scores[lane] = row
    if not verify_track_a_capability_parity(receipts):
        raise ValueError("Gate 1 failed")
    for row in scores.values():
        row["dps"] = 1000 * row["total_damage"] / row["duration_ms"]
    mode = _MODES[scenario_id] if scene.build.route_gates else "fresh_encounter"
    shard = {
        "schema": SCHEMA, "bridge_sha256": BRIDGE_SHA256, "scenario_id": scenario_id, "seed": seed,
        "gate1": "PASS", "gate1_lanes": list(LANES), "build_hash": receipts[0].build_hash,
        "model_hash": scene.model_hash, "manual_sunder_masked": scene.build.manual_sunder_masked,
        "permissions": dict(receipts[0].permissions), "technical_invalids": 0, "probes": list(probes),
        "initial_cooldown_offsets_ms": history, "initial_stock": STOCK.copy(),
        "execution_mode": mode, "route_execution_mode": mode, "probe_ids": list(probes),
        "gate1_receipts": {r.policy: {
            "permissions": dict(r.permissions), "owner_macro": list(r.macro_resources),
            "armor_ownership": r.armor_ownership, "manual_sunder_masked": r.manual_sunder_masked,
            "execution_mode": mode, "trinkets": list(r.gear[12:14]),
        } for r in receipts},
        "planner": {"prior_seed": PRIOR_SEED, "nominated": [[*k, v] for k, v in plan.nominated.items()]},
        "lanes": scores, "wall_seconds": round(time.monotonic() - start, 4),
    }
    validate_shard(shard, scenario_id, seed, lanes, probes)
    return shard


@lru_cache(maxsize=len(SCENARIOS))
def _expected_inputs(scenario_id):
    scenario = get_scenario(scenario_id)
    scene = build_scene(scenario)
    b = scene.build
    trinkets = scene.waves[0]["trinkets"]
    permissions = profile_for(LANES[0]).capability_permissions(dict(enumerate(trinkets, 13)))
    # S5 has one target. The frozen R1-B Recklessness and Sapper locks
    # outlast even the native advance horizon.
    if scenario_id == "S5":
        permissions["sweeping_strikes"] = False
    if scenario_id == "R1-B":
        permissions["recklessness"] = permissions["goblin_sapper_charge"] = False
    mode = _MODES.get(scenario_id, "fresh_encounter")
    return {
        "permissions": permissions, "execution_mode": mode,
        "gate1_receipts": {lane: {
            "permissions": permissions, "owner_macro": sorted(controllers(lane, scenario_id, scene, None, STOCK)),
            "armor_ownership": b.armor_ownership, "manual_sunder_masked": b.manual_sunder_masked,
            "execution_mode": mode, "trinkets": trinkets,
        } for lane in LANES},
        "build_hash": native_build_hash(b.request, b.dynamic.to_wire(), b.route_gates.to_wire() if b.route_gates else None),
        "model_hash": scene.model_hash,
        "initial_cooldown_offsets_ms": scenario["initial_cooldown_offsets_ms"] if scenario_id.startswith("R") else {},
    }


def validate_shard(shard, scenario_id, seed, lanes=LANES, probes=DEFAULT_PROBES):
    _selection(lanes, probes)
    expected = {"schema": SCHEMA, "bridge_sha256": BRIDGE_SHA256, "gate1": "PASS",
                "gate1_lanes": list(LANES), "scenario_id": scenario_id, "seed": seed,
                "technical_invalids": 0, "probes": list(probes), "probe_ids": list(probes), "initial_stock": STOCK,
                "manual_sunder_masked": scenario_id == "S5",
                "route_execution_mode": _MODES.get(scenario_id, "fresh_encounter")}
    if (scenario_id not in SCENARIOS or type(seed) is not int or seed == PRIOR_SEED
            or not isinstance(shard, dict) or type(shard.get("seed")) is not int
            or any(shard.get(k) != v for k, v in _expected_inputs(scenario_id).items())
            or shard.get("planner", {}).get("prior_seed") != PRIOR_SEED
            or any(shard.get(k) != v for k, v in expected.items())
            or set(shard.get("lanes", {})) != set(lanes)
            or any(type(value) is not bool for fields in (shard, *shard["gate1_receipts"].values())
                   for value in fields["permissions"].values())
            or not 0 < shard.get("wall_seconds", 0)):
        raise ValueError("invalid Phase 1 shard identity or Gate 1")
    for lane, row in shard["lanes"].items():
        starts = row.get("pulls_ms", [])
        if (len(starts) != {"R1-B": 6, "R1-A": 5}.get(scenario_id, 1) or starts[0] != 0
                or any(a >= b for a, b in zip(starts, starts[1:] + [row.get("duration_ms", 0)]))
                or row.get("carry") != [] or row.get("actions", {}).get("rage_decay") != 0
                or row.get("owner_macro") != shard["gate1_receipts"][lane]["owner_macro"]
                or row.get("probe_ids") != (list(probes) if "_probe_" in lane else [])
                or not set(_SKILLS.values()) | {"Melee"} <= row.get("skill_damage", {}).keys()
                or any(v < 0 for v in row.get("actions", {}).values())
                or any(v < 0 for v in row.get("skill_damage", {}).values())
                or any(len(row.get("activation_ms", {}).get(k, [])) != row.get("actions", {}).get(k)
                       for k in RESOURCE_ACTION_KEYS)):
            raise ValueError(f"missing or inconsistent native diagnostics for {lane}")
        if (row.get("technical_invalids") != 0 or row.get("completed") is not True
                or row.get("clear") is not True or not row.get("duration_ms", 0) > 0
                or not row.get("total_damage", 0) > 0 or not set(_ACTIONS) <= row.get("actions", {}).keys()
                or not math.isclose(sum(row.get("skill_damage", {}).values()), row["total_damage"])
                or not math.isclose(row.get("dps", 0), 1000 * row["total_damage"] / row["duration_ms"])):
            raise ValueError("invalid native Phase 1 score or technical invalid")
    json.dumps(shard, allow_nan=False)
