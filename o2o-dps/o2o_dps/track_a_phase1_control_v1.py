"""Causal Phase 1 control. Measured DP priors never use the evaluation seed."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from .cat_warrior_evil_policy_v1 import WarriorEvilProfileV1, choose_cat_warrior_evil_action
from .contra260817_xxkbz_policy_v1 import ContraBurstStageV1, ContraXXKBZProfileV1
from .continuous_route_replay_v1 import AcceptedCooldownUseAuditV1, OnlineCooldownOpportunityV1
from .raid_cooldown_schedule_v1 import (
    BOSS, TRASH, CooldownPackageV1, CooldownUseV1, EncounterCooldownCellV1,
    allocate_raid_cooldown_packages_v1,
)
from .sim_bridge_dynamic_v4 import SimulatorBridgeDynamicV4
from .track_a_historical_build_v1 import build_track_a_historical_v1
from .track_a_mvp_scenarios_v1 import CausalMEOccurrenceQueueV1, compile_causal_me_triggers
from .track_a_native_capabilities_v1 import (
    ACTION_RESOURCES, NATIVE_ACTION_REFS, RESOURCE_ACTION_KEYS, TrackAPressSessionV1,
)
from .track_a_phase1_environment_v1 import pilot_waves
from .trinket_cooldowns_v1 import TRINKET_CLOCKS

SWEEP = "sweeping_strikes"
RAGE = "bloodrage"
POTION = "mighty_rage_potion"
SAPPER = "goblin_sapper_charge"
PRIOR_SEED = 183502
_PRIORITY = (SWEEP, "trinket_slot_13", "trinket_slot_14", SAPPER, "juju_flurry",
             "death_wish", "recklessness", RAGE, POTION)


def profile_for(lane):
    if lane.endswith("cat"):
        return WarriorEvilProfileV1(
            sweeping_enabled=True, death_wish_enabled=True, death_wish_boss_only=False,
            recklessness_enabled=True, potion_enabled=True, sapper_enabled=True,
            juju_flurry_enabled=True,
        )
    return ContraXXKBZProfileV1(
        burst_enabled=True, sweeping_hp_threshold=0, sweeping_on_boss=True,
        stage1=ContraBurstStageV1(always=True, racials_enabled=False, juju_flurry_enabled=True),
        stage2=ContraBurstStageV1(),
    )


def _resources(trinkets):
    for resource in _PRIORITY:
        key = RESOURCE_ACTION_KEYS[resource]
        if resource.startswith("trinket_slot_"):
            clock = TRINKET_CLOCKS.get(trinkets[int(resource[-2:]) - 13])
            if clock:
                yield resource, clock.action
        else:
            yield resource, NATIVE_ACTION_REFS[key]


@dataclass(frozen=True)
class Prior:
    """Coarse route card known before the run. No timestamps or future spawns."""
    encounter_id: str = field(compare=False)
    gear: str
    trinkets: tuple[int, int]
    kind: str
    size: int

    @property
    def typical_ms(self):
        return 70_000 if self.kind == BOSS else {1: 7000, 2: 12_000, 3: 8000, 4: 22_000}[self.size]


def route_card(scenario):
    return tuple(Prior(w["encounter_id"], w["gear_profile"], tuple(w["trinkets"]),
                       BOSS if w["boss_guid"] else TRASH,
                       1 if w["boss_guid"] else min(4, w["metadata_hostile_count"]))
                 for w in pilot_waves(scenario))


@lru_cache(maxsize=64)
def _measure_openers(bridge_path, card: Prior):
    """Paired, isolated opener trials on synthetic packs, separate from scoring.

    Each intervention is one legal activation followed by the same Cat micro.
    The marginal values are approximate transfer priors for dispatch, never
    used as pilot results or labeled as measurements of the held-out route.
    """
    end = min(card.typical_ms, 30_000)
    build = build_track_a_historical_v1(
        card.gear, target_health=(1_000_000,) * card.size, trinkets=card.trinkets,
        duration_ms=end + 1000, starting_rage=35, juju_flurry=True,
    )
    micro = WarriorEvilProfileV1(trinket_13_enabled=False, trinket_14_enabled=False,
                                 bloodrage_enabled=False)
    def trial(bridge, key, delay=0):
        bridge.load_dynamic_v4(build.request, PRIOR_SEED, build.dynamic)
        fired = False
        def policy(s):
            nonlocal fired
            if key and not fired and s.now_ms >= delay and s.ready(key) and not s.slam_remaining_ms:
                fired = True
                return key
            return choose_cat_warrior_evil_action(s, micro)

        actor = TrackAPressSessionV1(build.player, policy, {i: "ELITE" for i in range(card.size)})
        bridge.configure_press_clock(500)
        while True:
            raw = bridge.advance()
            if raw["time_ms"] >= end:
                break
            actor.press(bridge, raw)
            bridge.finish_press()
        use = next((a for a in actor.accepted if a.key == key), None)
        return raw["dynamic_team_background"]["simulated_damage_applied"], use

    result = {}
    with SimulatorBridgeDynamicV4(bridge_path) as bridge:
        baseline, _ = trial(bridge, None)
        for resource, action in _resources(card.trinkets):
            if resource == SWEEP and card.size == 1:
                continue
            options = []
            for delay in ((0, 5000) if card.kind == BOSS else (0,)):
                score, accepted = trial(bridge, RESOURCE_ACTION_KEYS[resource], delay)
                if accepted is None:
                    continue
                clock = next(row for row in bridge.actions() if row.action == action)
                group = "combat_potion" if resource == POTION else resource
                use = CooldownUseV1(resource, group, clock.cooldown_duration_ms,
                                    accepted.time_ms, "ITEM" if action.item_id else "SPELL", action=action)
                options.append(CooldownPackageV1(f"{resource}-{delay}", (use,), score - baseline))
            if options:
                result[resource] = tuple(options)
    return result


@dataclass(frozen=True)
class Plan:
    # (encounter, resource) -> measured now value and displaced future value
    prices: dict[tuple[str, str], tuple[float, float]]
    nominated: dict[tuple[str, str], int]


def plan_route(bridge_path, cards, history):
    # Independent clocks factor the DP. All active trinkets remain together
    # so their shared and personal cooldowns are enforced jointly.
    groups = defaultdict(list)
    opportunities = defaultdict(list)
    start = 0
    for card in cards:
        for resource, packages in _measure_openers(bridge_path, card).items():
            group = "trinkets" if resource.startswith("trinket_slot") else resource
            groups[group].append(EncounterCooldownCellV1(card.encounter_id, card.kind, start, packages))
            opportunities[group].append((card.encounter_id, start, packages[0]))
        start += card.typical_ms + 5000
    prices, nominated = {}, {}
    for group, cells in groups.items():
        schedule = allocate_raid_cooldown_packages_v1(
            cells, boss_independent_groups=(), initial_cooldown_offsets_ms=history)
        for a in schedule.assignments:
            activation, = a.package.uses
            nominated[a.encounter_id, activation.resource_id] = activation.use_at_ms
        for encounter, start, package in opportunities[group]:
            use, = package.uses
            # Price only the optimal future uses that this action displaces.
            deadlines = {g: start + use.use_at_ms + duration for g, duration in use.clocks}
            displaced = sum(
                a.package.marginal_value for a in schedule.assignments
                if a.raid_start_ms > start and any(
                    a.raid_start_ms + other.use_at_ms < deadlines.get(g, 0)
                    for other in a.package.uses for g, _ in other.clocks))
            prices[encounter, use.resource_id] = (package.marginal_value, displaced)
    return Plan(prices, nominated)


class Controller:
    def __init__(self, resource, plan, queue, triggers, stock):
        self.resource = resource
        self.plan = plan
        self.queue = queue
        self.triggers = triggers
        self.pending = None
        self.consumed = set()
        self.stock = stock

    def begin_wave(self, encounter, frame, now):
        self.encounter, self.frame, self.start = encounter, frame, now

    def prepare_sweeping(self, s):
        if s.melee_count < 2 or s.slam_remaining_ms:
            return False
        if self.queue:
            return any(t.frame == self.frame and t.spell_id == 12292
                       and t.min_elapsed_ms <= s.now_ms - self.start for t in self.triggers
                       if t not in self.consumed)
        return self._opportunity(s)

    def _opportunity(self, s):
        """Reprice the DP reservation with visible targets, rage and phase."""
        r = self.resource
        if r == SWEEP and s.melee_count < 2:
            return False
        delay = self.plan.nominated.get((self.encounter, r), 0)
        # A live pack can supersede a nominal single-target hold.
        if s.now_ms - self.start < delay and s.melee_count < 2:
            return False
        if r == RAGE and s.rage > 25:
            return False
        if r == POTION and s.rage > 55:
            return False
        value, cost = self.plan.prices.get((self.encounter, r), (0.0, 0.0))
        # A paired opener can be negative on a short trial. Keep a physical
        # floor for a ready, otherwise unused action at the end of a route.
        gain = max(value, 1.0)
        if r in (SWEEP, SAPPER):
            gain *= max(1, min(4, s.melee_count)) / 2
        elif r in (POTION, RAGE):
            gain *= 1.5 if s.rage < 15 else 1
        elif s.target_hp_pct < 20 and not s.contra_is_boss:
            gain *= 0.25
        return gain > cost

    def __call__(self, s):
        a = s.action(RESOURCE_ACTION_KEYS[self.resource])
        decision = OnlineCooldownOpportunityV1(
            self.encounter, s.now_ms, s.now_ms - self.start, self.resource, a.action,
            True, a.legal, a.triggers_gcd, a.ready_in_ms, 0, 0, self.stock.get(self.resource),
            s.rage, s.stance, s.gcd_remaining_ms, s.attackable_target_indexes)
        approved = self.queue(decision) if self.queue else self._opportunity(s)
        if approved:
            self.pending = decision
            return True
        return False

    def on_action_accepted(self, action_ref, now_ms, receipt):
        if (self.pending is None or self.pending.action != action_ref
                or self.pending.route_time_ms != now_ms or self.pending.encounter_id != self.encounter):
            raise ValueError(f"{self.resource} acceptance lacks a matching controller proposal")
        if self.queue:
            self.queue.on_accepted(AcceptedCooldownUseAuditV1(
                self.encounter, self.resource, action_ref, now_ms, now_ms,
                receipt.cooldown_duration_ms, receipt.ready_in_ms, self.pending))
            if self.resource == SWEEP:
                self.consumed.add(next(t for t in self.triggers if t.frame == self.frame
                                       and t.spell_id == 12292 and t not in self.consumed))
        self.pending = None
        if self.resource in self.stock:
            self.stock[self.resource] -= 1


def controllers(lane, sid, scene, plan, stock):
    if "_native_" in lane:
        return {}
    me = "_me_" in lane
    triggers = compile_causal_me_triggers(sid) if me else ()
    frames = {w["encounter_id"]: w["frame"] for w in scene.waves}
    queue = CausalMEOccurrenceQueueV1(triggers, frames) if me else None
    result = {}
    for key, ref in _resources(scene.waves[0]["trinkets"]):
        # An absent expert stream leaves its timing with the native micro.
        if me and not any(t.spell_id == ref.spell_id or t.item_id and t.item_id == ref.item_id
                          for t in triggers):
            continue
        ctrl = Controller(key, None if me else plan, queue, triggers, dict(stock))
        result[key] = ctrl
    return result


class Probes:
    """Ablations read only live observations and a rolling HP prefix."""

    def __init__(self, enabled):
        self.enabled = enabled
        self.previous = None
        self.dps = 0.0
        self.pool = False

    def target(self, raw, execute_cost):
        rows = [t for t in raw["dynamic_target_semantics"]["targets"]
                if t["attackable"] and not t["dead"]]
        now = raw["time_ms"]
        hp = sum(t["current_health"] for t in rows)
        if self.previous:
            then, before = self.previous
            if now > then:
                rate = max(0, before - hp) * 1000 / (now - then)
                self.dps = 0.75 * self.dps + 0.25 * rate
        self.previous = now, hp
        self.pool = "H5" in self.enabled and 0 < hp < self.dps * 3.5
        if ("H4" in self.enabled and not raw.get("current_cast") and not raw["gcd_remaining_ms"]
                and raw["power"]["current"] >= execute_cost and raw["target_health_percent"] >= 20):
            targets = [t for t in rows if t["current_health"] < t["maximum_health"] * 0.20]
            if targets:
                return min(targets, key=lambda t: t["current_health"])["target_index"]
        return None

    def __call__(self, s, choice):
        if ("H3" in self.enabled and choice == "warrior.battle_stance" and s.stance == "berserker"
                and s.melee_count > 1 and s.rage > 45 and not s.slam_remaining_ms):
            if s.ready("warrior.whirlwind"):
                return "warrior.whirlwind"
            # Queuing Cleave spends nothing until the swing actually lands.
            if not s.queue and s.ready("warrior.cleave"):
                return "warrior.cleave"
            return None
        if s.slam_remaining_ms or choice in ACTION_RESOURCES or choice in {
            "warrior.battle_stance", "warrior.berserker_stance", "cancel_queue", "stop_cast"
        }:
            return choice
        if self.pool and not s.contra_is_boss:
            if s.queue and s.queue_active and s.rage < 35:
                return "cancel_queue"
            if s.rage < 55:
                return None
        if "H4" in self.enabled and s.target_hp_pct < 20 and s.ready("warrior.execute"):
            return "warrior.execute"
        if "H3" in self.enabled and s.melee_count > 1:
            if s.ready("warrior.whirlwind"):
                return "warrior.whirlwind"
            reserve = s.whirlwind_cost if s.cd("warrior.whirlwind") <= s.mh_swing_remaining_ms else 15
            if choice == "warrior.cleave" and s.rage < reserve + s.cleave_cost:
                return None
            if not s.queue and s.rage >= reserve + s.cleave_cost and s.ready("warrior.cleave"):
                return "warrior.cleave"
        if "H2" in self.enabled:
            # TrackAState computes (2500 - 100 * Improved Slam rank) / haste.
            fits = s.mh_swing_remaining_ms >= s.slam_cast_ms + 100
            if choice == "warrior.slam" and not fits:
                return None
            if (fits and s.target_hp_pct >= 20 and s.ready("warrior.slam")
                    and choice in (None, "warrior.hamstring")):
                return "warrior.slam"
        return choice
