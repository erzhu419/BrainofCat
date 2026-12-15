"""Contra_new 260817 邪修狂暴 for the Track A 2H external-press controller.

Each call selects the first usable Lua attempt. Refresh the visible state after
each action, including queue and inventory actions. Only the bridge's completed
cast history feeds LastCastName and LastSlamTime.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from .track_a_native_capabilities_v1 import (
    ACTION_RESOURCES, RESOURCE_ACTION_KEYS, TRINKET_ACTIVATION_MAP, TrackAStateV1,
)

_WW = "warrior.whirlwind"
_SLAM = "warrior.slam"
_EXECUTE = "warrior.execute"
_HS = "warrior.heroic_strike"
_CLEAVE = "warrior.cleave"
_SWEEP = "warrior.sweeping_strikes"
_RACIALS = ("racial.perception", "racial.blood_fury", "racial.berserking")
_TRIGGERS = {
    "强效怒气药水": "item.mighty_rage_potion",
    "强效怒气": "item.mighty_rage_potion",
    "鲁莽": "warrior.recklessness",
    "死亡之愿": "warrior.death_wish",
    "横扫攻击": _SWEEP,
    "屠龙者的纹章": "item.slayers_crest",
    "蜘蛛之吻": "item.kiss_of_the_spider",
    "种族天赋": "racial",
}


@dataclass(frozen=True)
class ContraBurstStageV1:
    """Optional manual buff and auto boss gates are conjunctive in ZS_BAOF1/2.

    An empty stage is disabled. Set always explicitly to run an ungated
    benchmark stage on trash as well as bosses.
    """

    trigger_buff: str | None = None
    boss_hp_threshold_pct: float | None = None
    always: bool = False
    recklessness_enabled: bool = True
    death_wish_enabled: bool = True
    racials_enabled: bool = True
    trinket_13_enabled: bool = True
    trinket_14_enabled: bool = True
    potion_enabled: bool = True
    sapper_enabled: bool = True
    juju_flurry_enabled: bool = False

    def __post_init__(self) -> None:
        if self.trigger_buff is not None and not self.trigger_buff.strip():
            raise ValueError("an enabled manual stage requires a trigger buff")
        if self.always and (
            self.trigger_buff is not None or self.boss_hp_threshold_pct is not None
        ):
            raise ValueError("an unconditional stage cannot also specify a trigger")
        if self.boss_hp_threshold_pct is not None and not 0 <= self.boss_hp_threshold_pct <= 100:
            raise ValueError("boss_hp_threshold_pct must be a percentage")

    @property
    def enabled(self) -> bool:
        return self.always or self.trigger_buff is not None or self.boss_hp_threshold_pct is not None

    @property
    def trigger_key(self) -> str | None:
        if self.trigger_buff is None:
            return None
        key = _TRIGGERS.get(self.trigger_buff, self.trigger_buff)
        if key not in _TRIGGERS.values():
            raise ValueError(f"unknown Contra trigger buff: {self.trigger_buff}")
        return key

    def capability_permissions(self, equipped: Mapping[int, int]) -> dict[str, bool]:
        """Describe each slot independently. Gate 1 also checks trigger reachability."""
        return {
            "trinket_slot_13": self.trinket_13_enabled and equipped.get(13) in TRINKET_ACTIVATION_MAP,
            "trinket_slot_14": self.trinket_14_enabled and equipped.get(14) in TRINKET_ACTIVATION_MAP,
            "death_wish": self.death_wish_enabled,
            "recklessness": self.recklessness_enabled,
            "mighty_rage_potion": self.potion_enabled,
            "goblin_sapper_charge": self.sapper_enabled,
            "juju_flurry": self.juju_flurry_enabled,
        }

    def triggered(self, state: TrackAStateV1) -> bool:
        if self.always:
            return True
        if self.boss_hp_threshold_pct is not None:
            if not state.contra_is_boss or state.target_hp_pct > self.boss_hp_threshold_pct:
                return False
        buff = self.trigger_key
        if buff is None:
            return self.boss_hp_threshold_pct is not None
        if buff == "racial":
            return any(racial in state.buffs for racial in _RACIALS)
        return buff in state.buffs


@dataclass(frozen=True)
class ContraXXKBZProfileV1:
    """Explicit Track A controls. Burst starts off as in Contra_Onlogin.lua.

    Enabling it selects Track A stages for Sweeping and boss pulls. Both
    stages can be replaced independently to describe a saved configuration.
    """

    burst_enabled: bool = False
    stage1: ContraBurstStageV1 = ContraBurstStageV1(trigger_buff=_SWEEP)
    stage2: ContraBurstStageV1 = ContraBurstStageV1(boss_hp_threshold_pct=100)
    sweeping_enabled: bool = True
    sweeping_hp_threshold: int = 18_000
    sweeping_rage_threshold: int = 60
    sweeping_precombat: bool = True
    sweeping_battle_stance: bool = True
    sweeping_in_combat_rage: bool = True
    # Explicit fair-burst opt-in for mixed boss/add benchmarks.
    sweeping_on_boss: bool = False
    set_bonus_count: int = 0  # Only used for synthetic states without a native loadout.
    whirlwind_enabled: bool = True
    battle_shout_enabled: bool = True
    bloodrage_enabled: bool = True
    overpower_enabled: bool = False
    sunder_enabled: bool = False
    sunder_mode: str = "startone"
    sweeping_stance_mode: str = "v29_30rage_adapted"

    def __post_init__(self) -> None:
        if self.sweeping_stance_mode not in ("source_faithful", "v29_30rage_adapted"):
            raise ValueError("invalid Sweeping stance mode")
        if self.sunder_mode not in ("startone", "keepfive"):
            raise ValueError("sunder_mode must be startone or keepfive")
        if min(self.set_bonus_count, self.sweeping_hp_threshold, self.sweeping_rage_threshold) < 0:
            raise ValueError("counts and Sweeping thresholds must be nonnegative")

    def capability_permissions(self, equipped: Mapping[int, int]) -> dict[str, bool]:
        """Gate 1 permissions across enabled stages, independent of current CD."""
        permissions = dict.fromkeys(RESOURCE_ACTION_KEYS, False)
        if self.burst_enabled:
            for stage in (self.stage1, self.stage2):
                if stage.enabled:
                    for key, enabled in stage.capability_permissions(equipped).items():
                        permissions[key] = permissions[key] or enabled
        permissions["sweeping_strikes"] = self.sweeping_enabled and (
            self.sweeping_precombat or self.sweeping_battle_stance
            or (self.sweeping_in_combat_rage and self.sweeping_rage_threshold > 10)
        )
        permissions["bloodrage"] = self.bloodrage_enabled
        return permissions

    def eligible_resources(self, state: TrackAStateV1) -> set[str]:
        """Count only triggered stages, regardless of which legal button wins."""
        if state.slam_remaining_ms or not state.nearby_count:
            return set()
        keys = set()
        if self.burst_enabled:
            keys.update(ACTION_RESOURCES[k] for k in _burst(state, self) if k in ACTION_RESOURCES)
        if (state.melee_count > 1 and _wants_sweeping(state, self)
                and state.stance == "battle" and state.rage >= state.sweeping_strikes_cost):
            keys.add("sweeping_strikes")
        if (self.bloodrage_enabled and state.in_combat and state.distance_yards <= 5
                and "warrior.enrage" not in state.buffs):
            keys.add("bloodrage")
        return keys


def contra_xxkbz_mode(state: TrackAStateV1) -> str:
    """Contra_Macro.lua /contra c counts attackable units within five yards."""
    return "XXKBZ_B" if state.melee_count > 1 else "XXKBZ_A"


def _boss_or_dummy(s: TrackAStateV1) -> bool:
    return s.contra_is_boss or s.target_name in ("学徒训练假人", "Apprentice Training Dummy")


def _ww_in_range(s: TrackAStateV1, p: ContraXXKBZProfileV1) -> bool:
    tauren = s.race.lower() in ("牛头人", "tauren", "racetauren")
    return p.whirlwind_enabled and s.distance_yards < (5.5 if tauren else 8)


def _new_swing(s: TrackAStateV1) -> bool:
    swing, slam = s.last_mh_swing_ms, s.last_slam_completed_ms
    return swing >= 0 and slam < swing


def _burst(s: TrackAStateV1, p: ContraXXKBZProfileV1) -> Iterator[str]:
    # Contra_Scrip_Warrior.lua:332-408. Stage two adds melee gates only to
    # specific buttons. Racials and Mighty Rage Potion can still fire outside.
    for i, stage in enumerate((p.stage1, p.stage2), start=1):
        if not stage.triggered(s):
            continue
        close = i == 1 or s.distance_yards <= 5
        if close and stage.recklessness_enabled:
            yield "warrior.recklessness"
        if close and stage.death_wish_enabled:
            yield "warrior.death_wish"
        if stage.racials_enabled:
            yield from _RACIALS
        if close and stage.trinket_13_enabled:
            yield "trinket.13"
        if close and stage.trinket_14_enabled:
            yield "trinket.14"
        if stage.potion_enabled:
            yield "item.mighty_rage_potion"
        if close and stage.juju_flurry_enabled:
            yield "item.juju_flurry"
        if close and stage.sapper_enabled:
            yield "item.goblin_sapper_charge"


def _wants_sweeping(s: TrackAStateV1, p: ContraXXKBZProfileV1) -> bool:
    # Lines 1140-1158 check spell CD before stance or rage legality.
    if (
        not p.sweeping_enabled or s.target_max_hp < p.sweeping_hp_threshold
        or s.rage <= 9 or s.cd(_SWEEP) != 0 or _SWEEP in s.buffs
    ):
        return False
    if p.sweeping_precombat and not s.in_combat:
        return True
    if s.contra_is_boss and not p.sweeping_on_boss:
        return False
    return (p.sweeping_battle_stance and s.stance == "battle") or (
        p.sweeping_in_combat_rage and s.in_combat and 10 < s.rage < p.sweeping_rage_threshold
        and s.target_hp_pct > 20
    )


def _stop_slam(s: TrackAStateV1, aoe: bool) -> bool:
    hp = s.target_hp_pct
    if aoe:
        low_hp = hp < (2 if s.contra_is_boss else 20)
        if s.cd(_WW) == 0 and s.slam_remaining_ms > 500 and s.rage > 24:
            return True
    else:
        low_hp = (_boss_or_dummy(s) and hp <= 2) or (
            (not _boss_or_dummy(s) or s.target_max_hp < 51_000) and hp < 20
        )
    return low_hp and s.slam_remaining_ms > 200


def _single_target(s: TrackAStateV1, p: ContraXXKBZProfileV1) -> Iterator[str]:
    """XXKBZ_A, lines 987-1131. Timings use milliseconds throughout."""
    hp, rage = s.target_hp_pct, s.rage
    st, cast, cd = s.mh_swing_remaining_ms, s.slam_cast_ms, s.cd(_WW)
    swing = s.last_mh_swing_ms
    elapsed = s.now_ms - swing if 0 <= swing <= s.now_ms else None
    early = elapsed is not None and elapsed < 300
    ww = _ww_in_range(s, p)
    if _boss_or_dummy(s):
        if "warrior.flurry" not in s.buffs and hp > 70:
            if ww:
                yield _WW
            elif not p.whirlwind_enabled:
                yield "warrior.hamstring"

        if hp > 20:
            pieces = s.set_bonus_count if s.set_bonus_count is not None else p.set_bonus_count
            threshold = 57 if pieces >= 3 else 68
            if rage > (threshold if cd < 5000 else threshold - 20):
                yield _HS
            if ww and (s.last_cast_name == _SLAM or early):
                yield _WW
            if _new_swing(s) and st > 700:
                yield _SLAM
        elif hp > 2:
            if (st < cast + 300 and (cd != 0 or rage > 30)) or rage > 94:
                yield _EXECUTE
            if st > cast + 300:
                yield _SLAM
            if ww and st < cast + 200 and cd == 0 and rage <= 30:
                yield _WW
        else:
            yield _EXECUTE
        # The source excludes bosses and dummies only from its >=51k block.
        if s.target_max_hp >= 51_000:
            return

    if s.target_max_hp >= 25_000:
        if hp > 21 and (
            rage > 67
            or (cd < st and ((early and rage > 51) or (st < 300 and rage > 29)))
            or (cd > st and ((early and rage > 61) or (st < 300 and rage > 31)))
        ):
            yield _HS
        if hp < 20:
            yield _EXECUTE
        large = s.target_max_hp >= 51_000
        if ww and hp > 21 and (large or st < 1800 or (elapsed is not None and elapsed < 200)):
            yield _WW
        if hp > (20 if large else 21) and _new_swing(s) and st > (500 if large else 800):
            yield _SLAM
    else:
        speed = s.mh_swing_speed_ms
        if (hp > 21 and cd > speed and rage > 36) or (hp > 20 and cd < speed and rage > 46):
            yield _HS
        if hp < 20:
            yield _EXECUTE
        if ww and hp > 21:
            yield _WW
        if hp > 21 and st > cast and cd > 1500:
            yield _SLAM


def _multi_target(s: TrackAStateV1, p: ContraXXKBZProfileV1) -> Iterator[str]:
    """XXKBZ_B, lines 1168-1252. Bosses try WW first, trash queues first."""
    hp, rage = s.target_hp_pct, s.rage
    st, cast, cd = s.mh_swing_remaining_ms, s.slam_cast_ms, s.cd(_WW)
    boss, ww = s.contra_is_boss, _ww_in_range(s, p)
    if hp < 20 and (
        (not boss and (rage >= 62 or cd > st))
        or (boss and st < cast + 300 and (cd != 0 or rage > 30))
    ):
        yield _EXECUTE

    if _boss_or_dummy(s) and hp > 20:
        if ww:
            yield _WW
        if rage >= 47 and (cd > cast or rage >= 67):
            yield _CLEAVE
        if _new_swing(s) and st > 500 and cd > 300:
            yield _SLAM
    if boss and 2 < hp <= 20:
        if st > cast + 300:
            yield _SLAM
        if (st < cast + 100 and rage > 30) or rage > 94:
            yield _EXECUTE
        if p.whirlwind_enabled and st < cast + 300 and cd == 0 and rage <= 30:
            yield _WW
    if boss and hp <= 2:
        yield _EXECUTE

    if s.distance_yards > 5 or (boss and s.target_max_hp >= 38_000):
        return
    if s.target_max_hp >= 15_000:
        if rage >= 32 and (cd > cast or rage >= 52):
            yield _CLEAVE
        if ww:
            yield _WW
        if s.target_max_hp >= 38_000:
            if hp > 20 and _new_swing(s) and st > 600 and cd > 300:
                yield _SLAM
        elif hp > 30 and st > cast and cd > 300:
            yield _SLAM
    else:
        if rage > 44 or (cd > s.mh_swing_speed_ms and rage > 19):
            yield _CLEAVE
        if ww:
            yield _WW
        if hp > 25 and st > cast and cd > 2000:
            yield _SLAM


def _attempts(s: TrackAStateV1, p: ContraXXKBZProfileV1, aoe: bool) -> Iterator[str]:
    if p.burst_enabled:
        yield from _burst(s, p)
    if p.battle_shout_enabled and "warrior.battle_shout" not in s.buffs:
        yield "warrior.battle_shout"
    if s.distance_yards <= 5:
        if p.overpower_enabled and s.target_hp_pct > 21 and 4 < s.rage < 29:
            yield "warrior.overpower"
        if p.bloodrage_enabled and s.in_combat and "warrior.enrage" not in s.buffs:
            yield "warrior.bloodrage"

    if aoe and _wants_sweeping(s, p):
        if p.sweeping_stance_mode == "source_faithful":
            # XXKBZ_B attempts Sweep, then Berserker even if Sweep failed.
            if s.stance == "battle" and s.rage >= s.sweeping_strikes_cost:
                yield _SWEEP
        else:
            # Tactical Mastery keeps at most 25. Pool only below the live cost.
            if s.stance != "battle":
                yield "warrior.battle_stance"
            elif s.rage >= s.sweeping_strikes_cost:
                yield _SWEEP
            return
    if s.stance != "berserker":
        yield "warrior.berserker_stance"

    if p.sunder_enabled and not s.manual_sunder_masked and s.distance_yards <= 5 and s.rage >= 10:
        if s.sunder_stacks < (5 if p.sunder_mode == "keepfive" else 1):
            yield "warrior.sunder_armor"
            return
    if aoe:
        yield from _multi_target(s, p)
    else:
        yield from _single_target(s, p)


def choose_contra_xxkbz_action(
    state: TrackAStateV1, profile: ContraXXKBZProfileV1 = ContraXXKBZProfileV1(),
) -> str | None:
    """Return one ready canonical action, stop_cast, or None to wait."""
    if state.physical_retarget:
        return state.physical_retarget
    aoe = contra_xxkbz_mode(state) == "XXKBZ_B"
    if state.slam_remaining_ms > 0:
        return "stop_cast" if _stop_slam(state, aoe) else None
    return next((key for key in _attempts(state, profile, aoe) if state.ready(key)), None)
