"""Track A port of MPEvilDPS and MPFuryTwoHandOther (WarriorEvil.lua)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from .track_a_native_capabilities_v1 import (
    ACTION_RESOURCES, SLAM_COST, TRINKET_ACTIVATION_MAP, TrackAStateV1,
)

_WW = "warrior.whirlwind"
_SWEEP = "warrior.sweeping_strikes"
_SLAM = "warrior.slam"
_EXECUTE = "warrior.execute"


@dataclass(frozen=True)
class WarriorEvilProfileV1:
    """Settings-WarriorEvil.lua reset values, with explicit v29 opt-ins."""

    slam_value: float = 0.9
    sweeping_rage_cap: int = 50
    sweeping_enabled: bool = False
    death_wish_enabled: bool = False
    recklessness_enabled: bool = False
    trinket_13_enabled: bool = True
    trinket_14_enabled: bool = True
    trinket_boss_only: bool = False
    trinket_13_boss_only: bool | None = None
    trinket_14_boss_only: bool | None = None
    death_wish_boss_only: bool = True
    execute_enabled: bool = True
    execute_nonboss_enabled: bool = True
    hamstring_enabled: bool = True
    sunder_enabled: bool = False
    sunder_boss_only: bool = False
    sunder_once: bool = False
    battle_shout_enabled: bool = True
    berserker_stance_enabled: bool = True
    whirlwind_enabled: bool = True
    nearby_enemies_enabled: bool = True
    heroic_strike_threshold: int | None = None
    racials_enabled: bool = False
    racials_boss_only: bool = True
    # Lua's BerserkerRage checkbox actually controls 血性狂暴 (Bloodrage).
    bloodrage_enabled: bool = True
    berserker_rage_enabled: bool = False
    potion_enabled: bool = False
    sapper_enabled: bool = False
    juju_flurry_enabled: bool = False
    juju_flurry_boss_only: bool = False
    sweeping_stance_mode: str = "v29_30rage_adapted"

    def trinket_boss_only_for(self, slot: int) -> bool:
        restriction = getattr(self, f"trinket_{slot}_boss_only")
        return self.trinket_boss_only if restriction is None else restriction

    def capability_permissions(self, equipped: Mapping[int, int]) -> dict[str, bool]:
        return {
            "trinket_slot_13": self.trinket_13_enabled and equipped.get(13) in TRINKET_ACTIVATION_MAP,
            "trinket_slot_14": self.trinket_14_enabled and equipped.get(14) in TRINKET_ACTIVATION_MAP,
            "death_wish": self.death_wish_enabled,
            "recklessness": self.recklessness_enabled,
            "bloodrage": self.bloodrage_enabled,
            "berserker_rage": self.berserker_rage_enabled,
            "sweeping_strikes": self.sweeping_enabled,
            "mighty_rage_potion": self.potion_enabled,
            "goblin_sapper_charge": self.sapper_enabled,
            "juju_flurry": self.juju_flurry_enabled,
        }

    def eligible_resources(self, state: TrackAStateV1) -> set[str]:
        """Apply the same policy gates as the chooser, before native readiness."""
        if state.slam_remaining_ms or not state.nearby_count:
            return set()
        keys = {ACTION_RESOURCES[k] for k in _burst(state, self) if k in ACTION_RESOURCES}
        if (_wants_sweeping(state, self) and state.stance == "battle"
                and state.rage >= state.sweeping_strikes_cost):
            keys.add("sweeping_strikes")
        if state.in_combat:
            if (self.bloodrage_enabled and self.sweeping_stance_mode == "v29_30rage_adapted"
                    and state.stance == "battle" and state.rage < state.sweeping_strikes_cost
                    and _wants_sweeping(state, self)):
                keys.add("bloodrage")
            if (state.distance_yards <= 5
                    and (state.stance == "berserker" or not self.berserker_stance_enabled)):
                if (self.bloodrage_enabled and self.whirlwind_enabled
                        and state.cd(_WW) < 1500 and state.rage < 25):
                    keys.add("bloodrage")
                if self.berserker_rage_enabled:
                    keys.add("berserker_rage")
        return keys

    def __post_init__(self) -> None:
        if self.sweeping_stance_mode not in ("source_faithful", "v29_30rage_adapted"):
            raise ValueError("invalid Sweeping stance mode")
        if not 0 <= self.slam_value <= 2 or not 0 <= self.sweeping_rage_cap <= 100:
            raise ValueError("invalid Slam timing or Sweeping rage cap")


def _burst(s: TrackAStateV1, p: WarriorEvilProfileV1) -> Iterator[str]:
    if not s.in_combat:
        return
    if s.distance_yards <= 5:
        if s.combat_age_ms > 3000:
            for slot in (13, 14):
                if (getattr(p, f"trinket_{slot}_enabled") and s.equipped.get(slot) in TRINKET_ACTIVATION_MAP
                        and (not p.trinket_boss_only_for(slot) or s.cat_is_boss)):
                    yield f"trinket.{slot}"
        if p.juju_flurry_enabled and (not p.juju_flurry_boss_only or s.cat_is_boss):
            yield "item.juju_flurry"
        if p.racials_enabled and (not p.racials_boss_only or s.cat_is_boss):
            yield from ("racial.perception", "racial.blood_fury", "racial.berserking")
        if p.potion_enabled:
            yield "item.mighty_rage_potion"
        if p.sapper_enabled:
            yield "item.goblin_sapper_charge"
        if (p.death_wish_enabled and (not p.death_wish_boss_only or s.cat_is_boss)
                and (s.rage >= 10 or s.dreadnaught_piece_count >= 2)):
            yield "warrior.death_wish"
    if p.recklessness_enabled:
        yield "warrior.recklessness"


def _wants_sweeping(s: TrackAStateV1, p: WarriorEvilProfileV1) -> bool:
    if (s.nearby_count < 2 or not p.sweeping_enabled
            or s.cd(_SWEEP) != 0 or _SWEEP in s.buffs):
        return False
    if p.sweeping_stance_mode == "source_faithful":
        # CatEvent-Warrior.lua:597-612 changes only the attempt threshold.
        threshold = 10 if s.dreadnaught_piece_count >= 2 else 20
        return s.rage >= threshold and (s.stance == "battle" or s.rage < p.sweeping_rage_cap)
    return s.stance == "battle" or not s.in_combat or s.sweeping_strikes_cost <= s.rage < p.sweeping_rage_cap


def choose_cat_warrior_evil_action(
    state: TrackAStateV1, profile: WarriorEvilProfileV1 = WarriorEvilProfileV1(),
    *, once: bool = False,
) -> str | None:
    """Choose one native key or control. None means abstain on this press."""
    if state.physical_retarget:
        return state.physical_retarget
    s, p = state, profile
    aoe = not once and s.nearby_count > 1
    battle = s.stance == "battle"
    berserker = s.stance == "berserker"
    close = s.distance_yards <= 5
    execute = p.execute_enabled and s.target_hp_pct < 20
    early_execute = execute and not s.cat_is_boss and p.execute_nonboss_enabled
    # MPSpellReadyOffset uses a strict comparison. It can reserve a GCD
    # before WW is usable, but it never authorizes an illegal native cast.
    ww_soon = p.whirlwind_enabled and s.cd(_WW) < 1500
    ww = ww_soon and close and berserker and not once and s.rage >= s.whirlwind_cost
    sweep = not once and _wants_sweeping(s, p)
    if s.slam_remaining_ms:
        # WarriorEvil.lua:248-252,383-394. Ordinary Execute waits for Slam.
        if (sweep and not battle) or (aoe and ww) or early_execute:
            return "stop_cast"
        return None

    burst = next((key for key in _burst(s, p) if s.ready(key)), None)
    if burst:
        return burst
    if battle and s.rage > 4 and s.ready("warrior.overpower"):
        return "warrior.overpower"
    if sweep:
        if not battle:
            return "warrior.battle_stance" if s.ready("warrior.battle_stance") else None
        if s.rage >= s.sweeping_strikes_cost:
            return _SWEEP if s.ready(_SWEEP) else None
        # waitHS: a stance change retains at most 25 rage. Keep Battle
        # through the next rage gain instead of bouncing out at 25.
        if (p.sweeping_stance_mode == "v29_30rage_adapted" and s.in_combat
                and p.bloodrage_enabled and s.ready("warrior.bloodrage")):
            return "warrior.bloodrage"
        return None

    if (p.battle_shout_enabled and "warrior.battle_shout" not in s.buffs
            and s.rage > 9 and s.ready("warrior.battle_shout")):
        return "warrior.battle_shout"
    if p.berserker_stance_enabled and not berserker and s.in_combat:
        return "warrior.berserker_stance" if s.ready("warrior.berserker_stance") else None
    if s.in_combat and close and (berserker or not p.berserker_stance_enabled):
        if p.bloodrage_enabled and ww_soon and s.rage < 25 and s.ready("warrior.bloodrage"):
            return "warrior.bloodrage"
        if p.berserker_rage_enabled and s.ready("warrior.berserker_rage"):
            return "warrior.berserker_rage"

    cleave = aoe and p.nearby_enemies_enabled
    strike = "warrior.cleave" if cleave else "warrior.heroic_strike"
    if (p.sunder_enabled and not s.manual_sunder_masked and (not p.sunder_boss_only or s.cat_is_boss)
            and s.sunder_stacks < (1 if p.sunder_once else 5) and s.ready("warrior.sunder_armor")):
        if s.rage >= 60 and not s.queue and s.ready(strike):
            return strike
        return "warrior.sunder_armor"
    threshold = p.heroic_strike_threshold
    if threshold is None:
        threshold = 15 + (s.cleave_cost if cleave else s.heroic_strike_cost)
        if ww_soon:
            threshold += s.whirlwind_cost
    # Lua leaves cancel commented out (WarriorEvil.lua:365-369). The roadmap
    # allows low-rage protection only: preserve one Slam after the queued hit.
    # Respect a lower explicit queue threshold to prevent cancel/requeue loops.
    if s.queue and s.queue_active:
        queued_cost = s.cleave_cost if s.queue == "warrior.cleave" else s.heroic_strike_cost
        if s.rage < SLAM_COST + queued_cost and s.rage <= threshold:
            return "cancel_queue"
    if not s.queue and s.target_hp_pct >= 20 and s.rage > threshold and s.ready(strike):
        return strike

    if aoe and ww:
        return _WW if s.ready(_WW) else None
    if early_execute:
        return _EXECUTE if s.ready(_EXECUTE) else None

    flurry = "warrior.flurry" in s.buffs
    remaining = s.mh_swing_remaining_ms
    slam = (close and (berserker or not p.berserker_stance_enabled)
            and s.rage >= SLAM_COST and s.ready(_SLAM))
    if flurry and remaining >= 2000:
        return _SLAM if slam else None
    if ww:
        return _WW if s.ready(_WW) else None
    if execute and s.rage >= s.execute_cost:
        return _EXECUTE if s.ready(_EXECUTE) else None
    if flurry:
        return _SLAM if slam and remaining >= p.slam_value * 1000 else None
    if (p.hamstring_enabled and s.rage > 9 and (not p.whirlwind_enabled or s.cd(_WW) >= 1400)
            and s.ready("warrior.hamstring")):
        return "warrior.hamstring"
    return _SLAM if slam and remaining > 1800 else None
