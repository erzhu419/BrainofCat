"""Track A Phase 2 encounter inputs and offline diagnostics.

All timestamps from Chronicle stay on the environment side. The native bridge
owns health, deaths, route unlocks, queue consumption and damage receipts.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import math
from pathlib import Path

from .sim_bridge import BackgroundDamageEventV1
from .sim_bridge_dynamic_v2 import DynamicAttackabilityEventV2, DynamicEffectiveArmorEventV2
from .sim_bridge_dynamic_v6 import ROUTE_GATE_APPLIED, RouteDeathGateConfigV1, RouteDeathGateV1
from .track_a_capability_parity_receipt_v1 import TrackACapabilityParityReceiptV1
from .track_a_historical_build_v1 import TrackATargetV1, build_track_a_historical_v1
from .track_a_mvp_scenarios_v1 import (
    MANIFEST_SHA256, MVPScenarioV1, SCENARIO_IDS, get_scenario as get_frozen_scenario,
)
from .track_a_native_capabilities_v1 import ACTION_RESOURCES
from . import track_a_phase1_environment_v1 as phase1
from .track_a_phase1_pilot_v1 import _ACTIONS, _SKILLS, _is_clear

SCENARIOS = (*SCENARIO_IDS, "R1-C")
STOCK = phase1.STOCK
PROFILES = ("v29", "v30_armor_only", "v30_A", "v30_B", "v30_full")
S6_FIXTURE = Path(__file__).resolve().parents[1] / "configs/track_a/s6_per_target_background_v2.json"
_S6_SHA256 = "d3d839a45675657c23bb3d24487d7553a5fe0f17a3e1687a9fdbdc80982ca626"
_GAP_MS = 8069
_IDLE = ("no_legal_high_value", "active_hold", "macro_blocked", "press_quantization", "unexplained_idle")


def get_scenario(scenario_id: str) -> MVPScenarioV1:
    """Compose consecutive A11/A12 without changing the signed M1 fixture."""
    if scenario_id != "R1-C":
        return get_frozen_scenario(scenario_id)
    s4, s6 = map(get_frozen_scenario, ("S4", "S6"))
    first, boss = s4["waves"][0], s6["waves"][0]
    if (s4["raid_id"] != s6["raid_id"] or s4["focal_guid"] != s6["focal_guid"]
            or boss["start_ms"] - first["end_ms"] != _GAP_MS):
        raise ValueError("inconsistent A11/A12 provenance")
    origin = first["duration_ms"] + _GAP_MS
    a = next(s for s in s4["expert_schedules"] if s["role"] == "focal")
    b = next(s for s in s6["expert_schedules"] if s["role"] == "focal")
    events = a["events"] + [
        {**e, "go_ms": origin + e["go_ms"],
         "start_ms": None if e["start_ms"] is None else origin + e["start_ms"]}
        for e in b["events"]
    ]
    return {
        "scenario_id": scenario_id, "frames": [11, 12], "inter_wave_gaps_ms": [_GAP_MS],
        "raid_id": s4["raid_id"], "focal_guid": s4["focal_guid"],
        "start_ms": first["start_ms"], "end_ms": boss["end_ms"],
        "duration_ms": origin + boss["duration_ms"], "boss_start_route_ms": origin,
        "waves": [{**first, "gear_profile": boss["gear_profile"], "trinkets": boss["trinkets"]},
                  {**boss, "route_start_ms": origin}],
        "equipment_policy": "STATIC_OBSERVED", "initial_fresh_pull_observed": s4["initial_fresh_pull_observed"],
        "initial_cooldown_offsets_ms": s4["initial_cooldown_offsets_ms"],
        "focal_damage": s4["focal_damage"] + s6["focal_damage"],
        "calibration": s6["calibration"], "expert_schedules": [{**a, "events": events}],
    }


@dataclass(frozen=True)
class Scene(phase1.Scene):
    scenario_id: str
    history: dict[str, int]
    legacy_coupled_ticks: bool
    background_mode: str


def _s6_background(wave):
    data = json.loads(S6_FIXTURE.read_text(encoding="utf-8"))
    targets = data["targets"]
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    if (sha256(canonical).hexdigest() != _S6_SHA256
            or data["schema"] != "track_a_s6_per_target_background/v2"
            or data["manifest_sha256"] != MANIFEST_SHA256
            or data["encounter_id"] != wave["encounter_id"] or data["bin_ms"] != 500
            or set(targets) != {t["guid"] for t in wave["targets"]}):
        raise ValueError("mismatched S6 damage fixture")
    return targets


def _pace(wave, target, horizon, bins=None):
    """Normalize positive raw bins to the target budget, including overkill correction.

    Without decoded bins use a *single* raid-trajectory scale over the full
    target lifetime. There is no special Execute boundary. After the recorded
    lifetime keep the average rate for a bounded tail if the target lives.
    """
    if bins is None:
        yield from phase1._pace(wave, target, horizon)
        return
    start, stop = target["arrival_ms"], target["slain_ms"] or wave["duration_ms"]
    budget = (target["hp_point"] or target["censored_damage"]) - target["focal_damage"]
    weights = Counter()
    for index, damage in bins[target["guid"]]:
        at = min(stop, (index + 1) * 500)
        if at < start or damage <= 0:
            raise ValueError("invalid S6 background bin")
        weights[at] += damage
    if budget < 0 or not weights and budget:
        raise ValueError("missing S6 non-focal damage")
    issued, total, last = 0.0, weights.total(), max(weights, default=0)
    for at, weight in sorted(weights.items()):
        amount = budget - issued if at == last else budget * weight / total
        if amount > 0:
            yield at, amount
            issued += amount
    if budget > 0 and target["slain_ms"]:
        for at in range(stop + 500, min(horizon, stop + 15_001), 500):
            yield at, 500 * budget / (stop - start)


def _calibration(profile, registry, trinkets):
    """A adds school masks, B changes SS, full adds mixed buffs and Shieldrender."""
    if profile not in PROFILES:
        raise ValueError(f"unknown v30_profile {profile}")
    if profile == "v29":
        return None
    extended = profile in ("v30_B", "v30_full")
    bosses = [t.target_index for t in registry if t.classification == "WORLDBOSS"]
    return {
        "sunder_target_mode": "boss_targets" if bosses else "index0",
        "boss_target_indexes": bosses,
        "sweeping_duration_sec": 20 if extended else 10,
        "sweeping_consume_without_secondary": not extended,
        "sweeping_rage_cost": 20 if extended else 30,
        "allow_cross_faction_buffs": profile == "v30_full",
        "shieldrender_enabled": profile == "v30_full" and 55131 in trinkets,
        "shieldrender_ppm": 1.5, "shieldrender_icd_ms": 0,
        "shieldrender_charges": 4, "shieldrender_duration_sec": 10,
        "target_allowed_schools": {},
    }


def v30_active(calibration):
    """Mirror TrackACalibration.ForTargets after Go validates the wire fields."""
    c = calibration or {}
    return bool(c.get("sunder_target_mode") in ("boss_targets", "all_targets")
                or any((c.get("target_allowed_schools") or {}).values())
                or c.get("allow_cross_faction_buffs") or c.get("shieldrender_enabled")
                or c.get("sweeping_duration_sec") == 20 or c.get("sweeping_rage_cost") == 20
                or c.get("sweeping_consume_without_secondary") is False)


def s6_fixture_required(require_s6_fixture, s6_per_target_background, legacy_coupled_ticks):
    if require_s6_fixture is None:
        return s6_per_target_background and not legacy_coupled_ticks
    return require_s6_fixture


def build_scene(scenario: MVPScenarioV1 | str, *, v30_profile="v29", v30_calibration=None,
                s6_empirical_armor=True, armor_mode=None, entry_mode="fresh", starting_rage=35.0,
                legacy_coupled_ticks=False, s6_per_target_background=True, require_s6_fixture=None,
                r1c_empirical_armor=False) -> Scene:
    if isinstance(scenario, str):
        scenario = get_scenario(scenario)
    sid = scenario["scenario_id"]
    has_s6 = sid in ("S6", "R1-C")
    require_s6_fixture = s6_fixture_required(require_s6_fixture, s6_per_target_background, legacy_coupled_ticks)
    use_bins = has_s6 and s6_per_target_background and not legacy_coupled_ticks and S6_FIXTURE.is_file()
    if has_s6 and require_s6_fixture and not use_bins:
        raise ValueError("required S6 per-target damage fixture missing or disabled")
    if entry_mode not in ("fresh", "historical_entry") or armor_mode not in (None, "native", "empirical"):
        raise ValueError("invalid entry or armor mode")
    waves = phase1.pilot_waves(scenario)
    route = len(waves) > 1
    historical = entry_mode == "historical_entry"
    history = dict(scenario["initial_cooldown_offsets_ms"]) if historical or route else {}
    if legacy_coupled_ticks:
        if sid == "R1-C" or historical or v30_profile != "v29" or v30_calibration is not None:
            raise ValueError("legacy coupled ticks require an M1 scenario and v29 fresh entry")
        legacy = phase1.build_scene(scenario)
        return Scene(**vars(legacy), scenario_id=sid, history=history,
                     legacy_coupled_ticks=True, background_mode="phase1")
    v30 = v30_profile != "v29" or v30_calibration is not None
    empirical = sid == "S5" or s6_empirical_armor and (
        sid == "S6" or sid == "R1-C" and (v30 or r1c_empirical_armor))
    if armor_mode is not None:
        empirical = armor_mode == "empirical"
    # The empirical owner is global in v29/v30. A route using it must include
    # each wave's ramp or the opening trash would lose its armor debuffs.
    bins = _s6_background(waves[-1]) if use_bins else None
    horizon = scenario["duration_ms"] + (45_000 if route else 15_500)
    registry, groups, gates, availability, damage, relative = [], [], [], [], [], []
    armor = {}
    for n, wave in enumerate(waves):
        indexes, unlocked, pending = {}, [], []
        origin = wave["route_start_ms"]
        is_s6 = has_s6 and n == len(waves) - 1
        for t in sorted(wave["targets"], key=lambda row: row["arrival_ms"]):
            i = len(registry)
            indexes[t["guid"]] = i
            schools = tuple(t.get("allowed_schools", ())) if v30_profile != "v30_armor_only" else ()
            registry.append(TrackATargetV1(t["guid"], i, t["classification"], t["name"],
                                          phase1._hp(t), schools or None))
            gated = n > 0 and (not wave["boss_guid"] or t["arrival_ms"] < 3000)
            if gated:
                unlocked.append(i)
            elif origin + t["arrival_ms"]:
                availability.extend(((0, i, False), (origin + t["arrival_ms"], i, True)))
            for at, amount in _pace(wave, t, horizon, bins if is_s6 else None):
                if gated or (n and is_s6):
                    pending.append((at, i, amount))
                else:
                    damage.append((origin + at, i, amount))
        if n:
            gates.append(RouteDeathGateV1(n - 1, groups[-1], tuple(unlocked),
                                          scenario["inter_wave_gaps_ms"][n - 1]))
        groups.append(tuple(indexes.values()))
        relative.append(tuple(sorted(pending)))
        if empirical:
            for at, i, effective in phase1._armor(wave, indexes):
                relative_time = i in unlocked
                # Apply every aura change in order. The wire permits only one
                # absolute value per target and ms, even for simultaneous fades.
                armor[at if relative_time else origin + at, i] = effective, relative_time
    trinkets = tuple(waves[0]["trinkets"])
    calibration = _calibration(v30_profile, registry, trinkets)
    if v30_calibration is not None:
        calibration = {**(calibration or {}), **v30_calibration}
    build = build_track_a_historical_v1(
        waves[0]["gear_profile"], target_health=[r.max_hp for r in registry],
        target_registry=registry, duration_ms=horizon,
        starting_rage=starting_rage if historical else phase1.OPENING_RAGE,
        initial_stance="WarriorStanceBerserker" if historical and 2458 in waves[0]["buffs"] else None,
        trinkets=trinkets, juju_flurry=True, base_armor=phase1.BASE_ARMOR, v30_calibration=calibration,
        route_gates=RouteDeathGateConfigV1(tuple(gates)) if gates else None,
        effective_armor_events=tuple(DynamicEffectiveArmorEventV2(j, *key, *value)
                                     for j, (key, value) in enumerate(sorted(armor.items()))),
        attackability_events=tuple(DynamicAttackabilityEventV2(j, *r)
                                   for j, r in enumerate(sorted(availability))),
        background_damage_events=tuple(BackgroundDamageEventV1(j, t, i, f"raid-{j}", amount)
                                       for j, (t, i, amount) in enumerate(sorted(damage))),
    )
    return Scene(build, waves, tuple(groups), tuple(relative), sid, history, False,
                 "per_target_500ms" if bins else "raid_trajectory")


def queue_diagnostics(hits, accepted=()):
    """Go increments execution IDs independently per spell and action tag."""
    counters = Counter({f"{name}_{kind}": 0 for name in ("heroic_strike", "cleave")
                        for kind in ("queued", "swings", "positive_hits")})
    for action in accepted:
        if action.key in ("warrior.heroic_strike", "warrior.cleave"):
            counters[action.key.split(".")[1] + "_queued"] += 1
    swings = set()
    for hit in hits:
        ref = hit.action
        if ref.spell_id in (25286, 11567, 20569):
            key = "cleave" if ref.spell_id == 20569 else "heroic_strike"
            signature = ref.spell_id, ref.tag, hit.execution_id
            if signature not in swings:
                counters[key + "_swings"] += 1
                swings.add(signature)
            counters[key + "_positive_hits"] += int(hit.applied_damage > 0)
    return dict(counters)


class DecoupledRouteBackground(phase1.RouteBackground):
    """Send due successor events on every environment tick, before policy input."""

    def __init__(self, scene, *, trace=False):
        super().__init__(scene)
        self.trace = [] if trace else None

    def apply(self, bridge, raw, wave_index, elapsed):
        if self.trace is not None:
            health = {}
            rows = raw["dynamic_target_semantics"]["targets"]
            for at, index, amount in self.pending[wave_index]:
                if at > elapsed:
                    break
                hp = health.get(index, rows[index]["current_health"])
                if hp > 0:
                    self.trace.append((raw["time_ms"], index, min(amount, hp)))
                    health[index] = max(0, hp - amount)
        return super().apply(bridge, raw, wave_index, elapsed)


def _shift_summons(build, shift_ms):
    # A fixed event is legal only on targets outside the opening death gate.
    # Its time is measured from the very same actual pull as the wake events.
    dyn = build.dynamic
    late = {e.target_index for e in dyn.attackability_events
            if e.attackable and e.target_index > max(build.route_gates.owned_unlock_target_indexes)}
    attack = tuple(replace(e, time_ms=e.time_ms + shift_ms)
                   if e.target_index in late and e.attackable else e
                   for e in dyn.attackability_events)
    armor = [replace(e, time_ms=e.time_ms + shift_ms) if e.target_index in late else e
             for e in dyn.effective_armor_events]
    armor.sort(key=lambda e: e.time_ms)
    return replace(build, dynamic=replace(
        dyn, attackability_events=attack,
        effective_armor_events=tuple(replace(e, schedule_index=j) for j, e in enumerate(armor))))


def _repeat_action(bridge, action, raw):
    if raw["target_index"] != action.target_index:
        raise ValueError("route replay target mismatch")
    if action.key.startswith("target:"):
        result = bridge.set_target(int(action.key.split(":")[1]))
        ok = result.changed
    elif action.key == "stop_cast":
        result = bridge.stop_cast()
        ok = result.accepted
    elif action.key == "cancel_queue":
        result = bridge.cancel_queue()
        ok = result.canceled
    else:
        result = bridge.act(action.action, attempt_id=action.attempt_id)
        ok = result.casted and result.consumes_decision == action.consumed_gcd
    if not ok or result.state["gcd_remaining_ms"] != action.gcd_after_ms:
        raise ValueError("route replay acceptance mismatch")
    return result.state


def _replay_to_unlock(bridge, scene, session, raw, tick, start):
    """v29/v30 have no relative attackability field. Replay accepted commands.

    Only the as-yet-unseen late summons' absolute clocks change. No controller
    is called twice and no actor checkpoint is synthesized. Require the same
    native death gate, damage receipts, decisions' effects and live state.
    """
    nominal = session._binding
    build = _shift_summons(scene.build, start - scene.waves[1]["route_start_ms"])
    session.observe_results(bridge)
    hits = bridge.dynamic_candidate_damage_receipts().receipts
    loaded = bridge.load_dynamic_v6(build.request, nominal.seed, build.dynamic, build.route_gates)
    binding = TrackACapabilityParityReceiptV1._from_native_load(
        nominal.policy, build, nominal.seed, loaded.state, bridge.actions(), nominal.profile,
        session._macro, {r.key: r.quantity for r in nominal.resources if r.quantity is not None},
        scene.history, session.combat_start_ms, nominal.trigger_context.allow_explicit_retarget,
    )
    if replace(binding, build_hash=nominal.build_hash, dynamic_config_digest=nominal.dynamic_config_digest,
               environment_generation=nominal.environment_generation,
               trigger_context=nominal.trigger_context) != nominal:
        raise ValueError("route replay changed capability binding")
    bridge.configure_press_clock(tick)
    cursor = 0
    pending, results = {}, []

    def collect_results():
        if pending:
            for event in bridge.server_results_since_last_decision(tuple(pending)).events:
                pending.pop(event.attempt_id)
                results.append(event)

    while True:
        replay = bridge.advance()
        if replay["time_ms"] >= raw["time_ms"] or replay["finished"]:
            break
        while cursor < len(session.accepted) and session.accepted[cursor].time_ms == replay["time_ms"]:
            collect_results()
            action = session.accepted[cursor]
            replay = _repeat_action(bridge, action, replay)
            if action.attempt_id:
                pending[action.attempt_id] = action.key
            cursor += 1
        bridge.finish_press()
    collect_results()
    if results != session.results or pending != session._pending:
        raise ValueError("route replay result mismatch")
    keys = ("time_ms", "target_index", "power", "stance", "gcd_remaining_ms", "current_cast",
            "auras", "swing_queue", "mh_swing_remaining_ms", "target_auras")
    if (cursor != len(session.accepted) or any(raw.get(k) != replay.get(k) for k in keys)
            or hits != bridge.dynamic_candidate_damage_receipts().receipts
            or raw["route_death_gates"]["gates"] != replay["route_death_gates"]["gates"]
            or raw["dynamic_target_semantics"]["targets"] != replay["dynamic_target_semantics"]["targets"]):
        raise ValueError("route replay diverged before wave unlock")
    session._binding = binding
    return replay


class _Monitor:
    """Snapshot each action immediately before its acceptance, even within a key."""

    def __init__(self, session):
        self.session = session
        self.observer = session._observer
        self.prior = None
        self.snapshots = {}
        self.wasted = 0.0

    def __call__(self, state):
        if self.prior and self.prior.stance != state.stance:
            self.wasted += max(0, self.prior.rage - 25)
        self.prior = state
        self.snapshots[len(self.session.accepted)] = state
        if self.observer:
            self.observer(state)

    def idle_reason(self):
        reason = getattr(self.session, "idle_reason", None)
        if reason in _IDLE:
            return reason
        actions = ("warrior.whirlwind", "warrior.execute", "warrior.slam",
                   "warrior.death_wish", "warrior.recklessness")
        if not self.prior or not any(self.prior.ready(key) for key in actions):
            return "no_legal_high_value"
        return "unexplained_idle"


def _whirlwind(action, before, hits):
    primary = action.target_index
    total = sum(hit.applied_damage for hit in hits)
    on_primary = sum(hit.applied_damage for hit in hits if hit.target_index == primary)
    return {
        "time_ms": action.time_ms, "hits": len(hits), "primary_index": primary,
        "positive_hits": sum(hit.applied_damage > 0 for hit in hits),
        "effective_targets": len({hit.target_index for hit in hits if hit.applied_damage > 0}),
        "primary_damage": on_primary, "secondary_damage": total - on_primary,
        "total_damage": total, "overkill": sum(hit.overkill_damage for hit in hits),
        "buffs": sorted(before.buffs),
        "effective_armor": before.effective_armor_by_index.get(primary) if before.v30_active else None,
    }


def ww_diagnostics(casts):
    return {"casts": len(casts), **{key: sum(c[key] for c in casts) for key in (
        "hits", "positive_hits", "effective_targets", "primary_damage", "secondary_damage",
        "total_damage", "overkill")}}


def _diagnose(scene, session, raw, hits, monitor, metrics):
    categories = {}
    for n, wave in enumerate(scene.waves):
        for target in wave["targets"]:
            name = ("boss_damage" if target["is_boss"] else
                    "censored_add_damage" if target["slain_ms"] is None or target["despawn_at_boss_end"]
                    else "required_add_damage")
            categories[target["guid"]] = n, name
    split = dict.fromkeys(("boss_damage", "required_add_damage", "censored_add_damage"), 0.0)
    skills = Counter(dict.fromkeys(sorted(set(_SKILLS.values()) | {"Melee", "Other"}), 0.0))
    wave_damage = [0.0] * len(scene.waves)
    targets = raw["dynamic_target_semantics"]["targets"]
    target_damage = [0.0] * len(targets)
    ww = defaultdict(list)
    for hit in hits:
        name = "Melee" if hit.action.other_id == 7 else _SKILLS.get(hit.action.spell_id, "Other")
        skills[name] += hit.applied_damage
        n, category = categories[scene.build.target_registry[hit.target_index].guid]
        split[category] += hit.applied_damage
        wave_damage[n] += hit.applied_damage
        target_damage[hit.target_index] += hit.applied_damage
        if name == "Whirlwind":
            ww[hit.time_ms].append(hit)
    damage = sum(skills.values())
    if not math.isclose(damage, raw["dynamic_team_background"]["simulated_damage_applied"], abs_tol=1e-5):
        raise ValueError("candidate damage does not match native receipts")
    activation, casts = {}, []
    metrics.update(queue_diagnostics(hits, session.accepted))
    for j, action in enumerate(session.accepted):
        key = ACTION_RESOURCES.get(action.key, action.key.split(".")[-1])
        if key.startswith("target:"):
            metrics["explicit_retargets"] += 1
            continue
        metrics[key] += 1
        if action.key in ACTION_RESOURCES:
            activation.setdefault(key, []).append(action.time_ms)
        if key.endswith("_stance"):
            metrics["stance_switches"] += 1
        if key.startswith("trinket_slot"):
            metrics["trinkets"] += 1
        if key == "whirlwind":
            casts.append(_whirlwind(action, monitor.snapshots[j], ww.pop(action.time_ms, [])))
    if ww:
        raise ValueError("WW damage without accepted cast")
    slam = {a.attempt_id: a for a in session.accepted if a.key == "warrior.slam"}
    stops = {a.time_ms for a in session.accepted if a.key == "stop_cast"}
    for event in session.results:
        if event.action.spell_id != 45961:
            continue
        action = slam.pop(event.attempt_id)
        if event.outcome == "CANCELED":
            metrics["slam_canceled"] += 1
            target = targets[action.target_index]
            reason = ("voluntary" if event.time_ms in stops else
                      "death" if target.get("death_time_ms", math.inf) <= event.time_ms else "end")
            metrics[f"slam_canceled_{reason}"] += 1
        else:
            metrics["slam_completed"] += 1
    metrics["slam_pending_at_end"] = len(slam)
    metrics["slam_canceled_end"] += len(slam)
    metrics["rage_wasted"] = monitor.wasted
    rage = raw.get("rage_metrics")
    if rage is not None:
        metrics["rage_decay"] = rage.get("decay", 0)
    return {
        **split, "wave_damage": wave_damage, "total_damage": damage, "duration_ms": raw["time_ms"],
        "boss_death_ms": next((targets[t.target_index].get("death_time_ms")
                               for t in scene.build.target_registry if t.classification == "WORLDBOSS"), None),
        "target_damage": [{"target_index": i, "applied_damage": amount,
                           "base_armor": targets[i].get("base_armor"),
                           "physical_immune": targets[i].get("physical_immune", False)}
                          for i, amount in enumerate(target_damage)],
        "dps": 1000 * damage / raw["time_ms"], "skill_damage": dict(skills),
        "actions": dict(metrics), "activation_ms": activation, "ww_casts": casts,
        "ww_diagnostics": ww_diagnostics(casts), "sweeping_strikes_cost": session.sweeping_strikes_cost,
        "rage_metrics": rage, "track_a_v30_active": raw.get("track_a_v30_active", False),
    }


def _carry(bridge, session, raw, gate, n):
    cds = {a.action: a.ready_in_ms for a in bridge.actions()}
    now = raw["time_ms"]
    return {"wave": n, "unlock_ms": gate["unlock_at_ms"], "observed_ms": now,
            "triggered_ms": gate["triggered_at_ms"], "rage": raw["power"]["current"],
            "stance": raw["stance"], "stock": dict(session._remaining),
            "cooldowns_ms": {
                r.key: max(cds[r.action], session._ready_at.get(r.action, 0) - now)
                for r in session._binding.resources if r.action in cds
            }}


def advance_environment_and_policy(bridge, scene, session, *, press_ms=250, env_tick_ms=50,
                                   press_phase_ms=0, on_wave=None, before_press=None, trace=False):
    """Run an already bound session. Policy sees only its scheduled key opportunities."""
    tick = press_ms if scene.legacy_coupled_ticks else env_tick_ms
    if (any(type(v) is not int for v in (tick, press_ms, press_phase_ms))
            or tick <= 0 or press_ms <= 0 or press_ms % tick
            or not 0 <= press_phase_ms < press_ms or press_phase_ms % tick):
        raise ValueError("press period and phase must lie on the environment grid")
    bridge.configure_press_clock(tick)
    nominal = session._binding
    monitor = _Monitor(session)
    session._observer = monitor
    metrics = Counter(dict.fromkeys((*_ACTIONS, "slam_canceled_voluntary", "slam_canceled_death",
                                     "slam_canceled_end"), 0))
    background = DecoupledRouteBackground(scene, trace=trace)
    breakdown = dict.fromkeys(_IDLE, 0)
    pulls, executes, carry = [], [], []
    previous = None
    reason = "press_quantization"
    while True:
        raw = bridge.advance()
        now = raw["time_ms"]
        if raw["finished"] or _is_clear(scene, raw):
            break
        if now >= scene.build.dynamic.idle_advance_horizon_ms:
            raise ValueError("phase 2 exceeded environment horizon")
        applied = [r for r in raw.get("route_death_gates", {}).get("gates", ())
                   if r["status"] == ROUTE_GATE_APPLIED]
        n = len(applied)
        if n != len(pulls) - 1:
            if n != len(pulls):
                raise ValueError("skipped native wave transition")
            start = applied[-1]["unlock_at_ms"] if n else 0
            if n and scene.scenario_id == "R1-C" and start != scene.waves[n]["route_start_ms"]:
                raw = _replay_to_unlock(bridge, scene, session, raw, tick, start)
            pulls.append(start)
            if n:
                carry.append(_carry(bridge, session, raw, applied[-1], n))
            if on_wave:
                on_wave(n, start, raw)
            reason = "press_quantization"
        if raw["num_targets"]:
            raw = background.apply(bridge, raw, n, now - pulls[n])
            if raw["finished"] or _is_clear(scene, raw):
                break
        if raw["num_targets"]:
            if raw["target_index"] not in scene.groups[n]:
                raise ValueError("native target outside active wave")
            if (now - press_phase_ms) % press_ms == 0:
                if before_press:
                    raw = before_press(raw) or raw
                index = raw["target_index"]
                if previous is not None and previous != index:
                    metrics["target_switches"] += 1
                previous = index
                if not executes and raw["target_health_percent"] <= 20 and (
                        scene.build.target_registry[index].classification == "WORLDBOSS"):
                    executes.append(now - pulls[n])
                raw = session.press(bridge, raw)
                reason = monitor.idle_reason()
                if raw["finished"] or _is_clear(scene, raw):
                    break
            # Attribute the remainder of this interval after the GCD or cast
            # clears. Keep intentional waits until the next policy opportunity.
            busy = max(raw["gcd_remaining_ms"], raw.get("current_cast", {}).get("remaining_ms", 0))
            if busy:
                reason = "press_quantization"
            if not busy or not scene.legacy_coupled_ticks:
                breakdown[reason] += max(0, tick - busy)
            if raw["power"]["current"] == 100:
                metrics["rage_cap_ms"] += tick
        bridge.finish_press()
    session._observer = monitor.observer
    if not _is_clear(scene, raw) or len(pulls) != len(scene.waves):
        raise ValueError(f"failed to clear {scene.scenario_id} at {raw['time_ms']} ms")
    if scene.build.route_gates:
        gates = bridge.route_death_gate_receipts().receipts
        if [g.fired_at_ms for g in gates] != pulls[1:] or any(
                g.fired_at_ms - g.triggered_at_ms != g.gap_ms for g in gates):
            raise ValueError("native wave succession disagrees with route")
    session.observe_results(bridge)
    hits = bridge.dynamic_candidate_damage_receipts().receipts
    metrics["gcd_idle_ms"] = sum(breakdown.values())
    row = _diagnose(scene, session, raw, hits, monitor, metrics)
    receipt = TrackACapabilityParityReceiptV1.from_session(session)
    row.update(clear=True, completed=True, technical_invalids=session.technical_invalids,
               pulls_ms=pulls, boss_execute_ms=executes, carry=carry, gcd_idle_breakdown_ms=breakdown,
               owner_macro=list(receipt.macro_resources), realized_build_hash=receipt.build_hash,
               realized_dynamic_digest=receipt.dynamic_config_digest)
    if trace:
        fixed = [(r.time_ms, r.target_index, r.applied_damage)
                 for r in bridge.dynamic_damage_receipts().receipts if r.applied_damage > 0]
        row["background_trace"] = sorted(fixed + background.trace)
        row["action_trace"] = [(a.time_ms, a.key, a.target_index) for a in session.accepted]
        row["damage_trace"] = [(h.time_ms, h.action.spell_id, h.action.tag, h.action.other_id,
                                h.target_index, h.applied_damage, h.execution_id) for h in hits]
    if session._binding is not nominal:
        # The realized binding passed Gate 1 above and differed only by the
        # verified summon shift. Compare all lanes on the common route model.
        receipt = replace(nominal, evidence=receipt.evidence, observations=receipt.observations,
                          readiness_checks=receipt.readiness_checks)
    return receipt, row
