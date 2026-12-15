"""Frozen encounter inputs. Nothing here is passed to an online policy.

The fixture supplies raid totals per bin and focal totals per target, but no
per-target background series. Reweight the leave-one-out trajectory within
each observed lifetime, then extrapolate the last rate if the target survives.
Death and every route unlock remain native HP events.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from hashlib import sha256
import json

from .sim_bridge import BackgroundDamageEventV1
from .sim_bridge_dynamic_v2 import DynamicAttackabilityEventV2, DynamicEffectiveArmorEventV2
from .sim_bridge_dynamic_v6 import RouteDeathGateConfigV1, RouteDeathGateV1
from .track_a_historical_build_v1 import (
    TrackAHistoricalBuildV1, TrackATargetV1, build_track_a_historical_v1,
)
from .track_a_mvp_scenarios_v1 import MVPScenarioV1, MVPWaveV1, MVPTargetV1

# Controlled assumptions. Censored damage is a lower bound, never an HP cap.
OPENING_RAGE = 35.0
BASE_ARMOR = 4000
ARMOR_LOSS = {11597: 450, 11198: 1700, 9907: 505, 17392: 505, 11717: 640, 51144: 250}
STOCK = {"mighty_rage_potion": 2, "goblin_sapper_charge": 1, "juju_flurry": 3}
PRESS_MS = 250


def _hp(t: MVPTargetV1) -> int:
    if t["hp_point"]:
        return t["hp_point"]
    return max(t["censored_damage"] + 1, 8500 if "幼龙" in t["name"] else 150_000)


def _armor(wave, indexes):
    stacks = defaultdict(dict)
    for row in wave["armor_debuff_ramp"]:
        i = indexes[row["target_guid"]]
        key = row["spell_id"]
        stacks[i][key] = row["stacks"] * ARMOR_LOSS[key]
        yield row["offset_ms"], i, max(0, BASE_ARMOR - sum(stacks[i].values()))


def _pace(wave, target, horizon, phase=None):
    start = target["arrival_ms"]
    stop = target["slain_ms"] or wave["duration_ms"]
    budget = (target["hp_point"] or target["censored_damage"]) - target["focal_damage"]
    # S6 has a separate focal boss-damage calibration for its final Execute
    # phase. Preserve the total non-focal budget and the shape within each
    # phase. Only the environment knows this retrospective boundary.
    split = phase["start_ms"] if phase else stop
    tail = 0.20 * target["hp_point"] - phase["boss_damage"] if phase else 0
    samples = []
    for row in wave["raid_damage_trajectory"]:
        t = max(row["start_ms"], start)
        end = min(row["end_ms"], stop)
        while t < end:
            next_ms = min(t + 500, end, split if t < split else end)
            samples.append((next_ms, row["background_dps"] * (next_ms - t)))
            t = next_ms
    early_scale = (budget - tail) / sum(v for at, v in samples if at <= split)
    late_scale = tail / sum(v for at, v in samples if at > split) if tail else 0
    for time_ms, weight in samples:
        if weight > 0:
            yield time_ms, weight * (early_scale if time_ms <= split else late_scale)
    if target["slain_ms"]:
        rate = budget / (stop - start)
        # Keep DPS running at the mean. Never force a kill at the logged time.
        for time_ms in range(stop + 500, min(horizon, stop + 15_001), 500):
            yield time_ms, rate * 500


@dataclass(frozen=True)
class Scene:
    build: TrackAHistoricalBuildV1
    waves: tuple[MVPWaveV1, ...]
    groups: tuple[tuple[int, ...], ...]
    # Only gate-owned successors need wake-based background damage.
    relative_damage: tuple[tuple[tuple[int, int, float], ...], ...]

    @property
    def model_hash(self):
        return sha256(json.dumps(self.relative_damage, separators=(",", ":")).encode()).hexdigest()


def pilot_waves(scenario: MVPScenarioV1) -> tuple[MVPWaveV1, ...]:
    """Use the Echo loadout for the entire route, including the planner's trials."""
    waves = tuple(scenario["waves"])
    if scenario["scenario_id"] == "R1-A":
        boss = waves[-1]
        return tuple({**w, "gear_profile": boss["gear_profile"], "trinkets": boss["trinkets"]}
                     for w in waves)
    return waves


def build_scene(scenario: MVPScenarioV1) -> Scene:
    waves = pilot_waves(scenario)
    continuous = len(waves) > 1
    horizon = (scenario["duration_ms"] + 45_000 if continuous else waves[0]["duration_ms"] + 15_500)
    registry, groups, gates, armor, availability, damage, relative = [], [], [], [], [], [], []
    for n, wave in enumerate(waves):
        indexes, unlocked, pending = {}, [], []
        for t in sorted(wave["targets"], key=lambda t: t["arrival_ms"]):
            i = len(registry)
            indexes[t["guid"]] = i
            registry.append(TrackATargetV1(t["guid"], i, t["classification"], t["name"], _hp(t)))
            # v6 owns each pack's opening cohort. It forbids a second fixed
            # unlock for a gate-owned target. Late boss summons are independent
            # targets on the frozen route clock, outside the death gates.
            gated = n > 0 and (not wave["boss_guid"] or t["arrival_ms"] < 3000)
            if gated:
                unlocked.append(i)
            else:
                origin = wave["route_start_ms"] if continuous else 0
                if origin + t["arrival_ms"]:
                    availability.extend(((0, i, False), (origin + t["arrival_ms"], i, True)))
            phase = (scenario["calibration"]["phases"][-1]
                     if scenario["scenario_id"] == "S6" and t["is_boss"] else None)
            for at, amount in _pace(wave, t, horizon, phase):
                if gated:
                    pending.append((at, i, amount))
                else:
                    damage.append((origin + at, i, amount))
        if n:
            gates.append(RouteDeathGateV1(n - 1, groups[-1], tuple(unlocked),
                                          scenario["inter_wave_gaps_ms"][n - 1]))
        groups.append(tuple(indexes.values()))
        relative.append(tuple(sorted(pending)))
        if scenario["scenario_id"] == "S5":
            armor.extend(_armor(wave, indexes))
    build = build_track_a_historical_v1(
        waves[0]["gear_profile"], target_health=[r.max_hp for r in registry],
        target_registry=registry, duration_ms=horizon, starting_rage=OPENING_RAGE,
        trinkets=tuple(waves[0]["trinkets"]),
        juju_flurry=True, base_armor=BASE_ARMOR,
        route_gates=RouteDeathGateConfigV1(tuple(gates)) if gates else None,
        effective_armor_events=tuple(DynamicEffectiveArmorEventV2(j, *r) for j, r in enumerate(armor)),
        attackability_events=tuple(DynamicAttackabilityEventV2(j, *r)
                                   for j, r in enumerate(sorted(availability))),
        background_damage_events=tuple(BackgroundDamageEventV1(j, t, i, f"raid-{j}", amount)
                                       for j, (t, i, amount) in enumerate(sorted(damage))),
    )
    return Scene(build, waves, tuple(groups), tuple(relative))


class RouteBackground:
    """Apply due leave-one-out damage at physical ticks relative to real unlocks."""

    def __init__(self, scene):
        self.pending = [deque(events) for events in scene.relative_damage]
        self.digest = scene.model_hash
        self.sequence = 0

    def apply(self, bridge, raw, wave_index, elapsed):
        pending = self.pending[wave_index]
        while pending and pending[0][0] <= elapsed:
            _, index, amount = pending.popleft()
            target = raw["dynamic_target_semantics"]["targets"][index]
            if target["dead"]:
                continue
            if not target["attackable"]:
                raise ValueError("background event outside an applied native gate")
            self.sequence += 1
            uid = f"phase1-{self.sequence}"
            wake = {"schema": "o2o_dynamic_team_wake/v1", "wake_id": uid,
                    "model_content_sha256": self.digest, "time_ms": raw["time_ms"]}
            armed = bridge._request("arm_dynamic_team_wake", responsive=wake)
            if armed["responsive_team_wake"] != dict(wake, status="ARMED"):
                raise ValueError("mismatched native team wake")
            event = {"schema": "o2o_dynamic_team_event/v2", "wake_id": uid,
                     "event_id": uid, "actor_guid": "raid-minus-focal", "event_type": "DMG",
                     "model_content_sha256": self.digest, "target_index": index,
                     "observed_damage": amount, "requested_damage": amount}
            result = bridge._request("emit_dynamic_team_event", responsive=event)
            receipt = result["responsive_team_event"]
            if (receipt["status"] != "APPLIED" or receipt["event_id"] != uid
                    or receipt["time_ms"] != raw["time_ms"] or receipt["target_index"] != index
                    or abs(receipt["applied_damage"] - min(amount, target["current_health"])) > 1e-5):
                raise ValueError("native route damage witness mismatch")
            raw = bridge._bound_state(result, "emit_dynamic_team_event")
            if raw["finished"] or not raw["num_targets"]:
                break
        return raw
