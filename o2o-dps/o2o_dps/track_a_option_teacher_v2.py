"""Causal Track A options, fresh-load option teacher and sparse guard fitting.

Only the decision tape and the offline teacher see trajectory information. The
policy gets the current TrackAState, a finite memory and known route topology.
Every branch resumes the caller's policy after *one* closed-loop intervention.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
import math
from statistics import fmean, stdev
from typing import Any, Callable, Iterable, Mapping

from .track_a_macro_v2 import LONG, SweepingPrepRequest
from .track_a_native_capabilities_v1 import (
    ACTION_RESOURCES, GCD_MS, NATIVE_ACTION_REFS, SLAM_COST, TACTICAL_MASTERY_CAP,
    TrackAStateV1, effective_sweeping_cost, validate_track_a_seed,
)

WW, SLAM, EXECUTE = "warrior.whirlwind", "warrior.slam", "warrior.execute"
CLEAVE, HS = "warrior.cleave", "warrior.heroic_strike"
SS, BLOODRAGE = "warrior.sweeping_strikes", "warrior.bloodrage"
BATTLE, BERSERKER = "warrior.battle_stance", "warrior.berserker_stance"
QUEUES = (CLEAVE, HS)
MAJORS = frozenset(ACTION_RESOURCES) - {BLOODRAGE, "warrior.berserker_rage"}
POLICY_SCHEMA = "track_a_distilled_option_policy/v2"
DEFAULT_MAX_ENTRIES = 15


def _melee(s):
    return (min(s.melee_count, len(s.physical_attackable_target_indexes))
            if s.attackable_target_indexes else s.melee_count)


def queue_reserve(state: TrackAStateV1, ww_reserve_window_ms: int = 1500) -> float:
    """Reserve the largest imminent spender after a main-hand replacement."""
    reserve = max(SLAM_COST, state.execute_cost if state.target_hp_pct <= 22 else 0)
    if state.cd(WW) <= max(ww_reserve_window_ms, state.mh_swing_remaining_ms):
        reserve = max(reserve, state.whirlwind_cost)
    return reserve


def can_queue(state: TrackAStateV1, key: str, ww_reserve_window_ms: int = 1500,
              expected_swing_rage_floor: float = 0) -> bool:
    if key not in QUEUES:
        raise ValueError("expected a main-hand replacement")
    cost = state.cleave_cost if key == CLEAVE else state.heroic_strike_cost
    return (state.rage + expected_swing_rage_floor - cost
            >= queue_reserve(state, ww_reserve_window_ms))


@dataclass(frozen=True)
class OptionThresholds:
    press_ms: int = 250
    ww_reserve_window_ms: int = 1500
    expected_swing_rage_floor: float = 0
    slam_safety_ms: int = 0
    slam_execute_pct: float = 20.5
    slam_min_hp: float = 25_000
    stop_cast_gain_ms: int = 300
    sweeping_cost: int = 30
    sweeping_window_ms: int = 3000
    allow_1t_precast: bool = False
    v30_active: bool = False
    sweeping_consume_without_secondary: bool = True
    switch_delay_ms: int = 100
    execute_hp_floor: float = 600
    pool_ttk_ms: int = 5000

    def __post_init__(self):
        # Accept legacy threshold arguments but use the native session's
        # effective cost for every decision, including zero-as-default builds.
        object.__setattr__(self, "sweeping_cost",
                           effective_sweeping_cost({"sweeping_rage_cost": self.sweeping_cost}))
        if self.press_ms <= 0:
            raise ValueError("invalid press period")
        if any(not math.isfinite(x) or x < 0 for x in asdict(self).values()):
            raise ValueError("invalid option threshold")

    def can_pay(self, s, key):
        return can_queue(s, key, self.ww_reserve_window_ms, self.expected_swing_rage_floor)


@dataclass
class OptionMemory:
    wave: int = -1
    previous_ms: int | None = None
    previous_hp: dict[int, float] = field(default_factory=dict)
    dps_by_index: dict[int, float] = field(default_factory=dict)
    wave_ttk_ms: float | None = None
    active: str | None = None
    phase: str = ""
    entered_ms: int = 0
    deadline_ms: int = 0
    target: int | None = None
    return_target: int | None = None
    return_after_ms: int = 0
    last_exit_ms: int = -1

    def update(self, state: TrackAStateV1, wave: int | None = None) -> None:
        """Smooth the loss rate only on pairs of live observations of the same unit."""
        wave = state.wave_index if wave is None else wave
        if wave != self.wave:
            self.__init__(wave=wave)
        now = state.now_ms
        hp = {i: h for i in state.physical_attackable_target_indexes
              if (h := state.target_health_by_index.get(i, 0)) > 0}
        if self.previous_ms is not None:
            dt = now - self.previous_ms
            if dt < 0:
                raise ValueError("non-monotone option observations")
            if dt:
                alpha = 1 - math.exp(-dt / 1000)
                rates = {}
                for i in hp.keys() & self.previous_hp.keys():
                    rate = max(0, self.previous_hp[i] - hp[i]) * 1000 / dt
                    rates[i] = (1 - alpha) * self.dps_by_index.get(i, rate) + alpha * rate
                self.dps_by_index = rates
        # Preserve the pre-action observation through all substeps on one key.
        if self.previous_ms != now:
            self.previous_ms, self.previous_hp = now, hp
        rate = sum(self.dps_by_index.get(i, 0) for i in hp)
        self.wave_ttk_ms = 1000 * sum(hp.values()) / rate if rate > 0 else None

    def exit(self, now: int):
        self.active, self.phase, self.last_exit_ms = None, "", now
        self.target = self.return_target = None
        self.return_after_ms = 0


@dataclass(frozen=True)
class _Context:
    s: TrackAStateV1
    base: str | None
    m: OptionMemory
    p: OptionThresholds
    has_next_wave: bool
    blocked: frozenset[str]
    seen: frozenset[str]
    reconsider: Callable[[tuple[str, ...]], str | None] | None = None

    def can_queue(self, key):
        return (not self.s.queue and not self.seen.intersection((*QUEUES, "cancel_queue"))
                and self.s.ready(key) and self.p.can_pay(self.s, key))

    def allowed(self, key):
        return key not in self.blocked and ACTION_RESOURCES[key] not in self.blocked


class O1_WWWindowQueueReserve:
    """Reserve an imminent WW without disturbing the expert's single-target queue."""
    @staticmethod
    def reserve_single(c):
        # Leave expert Slam admission to O2. An idle press can still
        # reserve the next WW ahead of an optional filler.
        s = c.s
        return (s.cd(WW) <= 750 and s.rage < s.whirlwind_cost + s.heroic_strike_cost
                and c.base in (None, *QUEUES, BATTLE, "warrior.hamstring")
                and (c.base != HS or s.rage < 55))

    @classmethod
    def offers(cls, c):
        s, base, p = c.s, c.base, c.p
        count = _melee(s)
        if not count or s.slam_remaining_ms or base in ACTION_RESOURCES:
            return ()
        variants = []
        if count == 1:
            if s.cd(WW) > max(750, p.ww_reserve_window_ms):
                return ()
            if cls.reserve_single(c):
                variants.append("O1")
        elif (s.ready(WW) or c.can_queue(CLEAVE) or base in (*QUEUES, BATTLE)
              or (s.queue and s.queue_active and not p.can_pay(s, s.queue))
              or (s.cd(WW) <= p.ww_reserve_window_ms and base in (SLAM, "warrior.hamstring"))):
            variants.append("O1")
        if s.ready(WW):
            variants.append("O1_HOLD")
        if count >= 2 and c.can_queue(CLEAVE):
            variants.append("O1_CLEAVE")
        if c.can_queue(HS):
            variants.append("O1_HS")
        if base in QUEUES or s.queue and s.queue_active:
            variants.append("O1_WHITE")
        return tuple(variants)

    @classmethod
    def step(cls, c, entering):
        s, m, p, base = c.s, c.m, c.p, c.base
        if entering:
            m.deadline_ms = s.now_ms + p.press_ms
        if not _melee(s) or s.slam_remaining_ms:
            return base, True
        if m.active == "O1_WHITE":
            if entering:
                m.deadline_ms = s.now_ms + max(p.press_ms, s.mh_swing_remaining_ms)
            if s.now_ms >= m.deadline_ms or s.last_mh_swing_ms > m.entered_ms:
                return base, True
            if s.queue and s.queue_active:
                return "cancel_queue", False
            return None if base in QUEUES else base, False
        if m.active in ("O1_CLEAVE", "O1_HS"):
            return (CLEAVE if m.active == "O1_CLEAVE" else HS), True
        if m.active == "O1_HOLD" and s.now_ms < m.deadline_ms:
            if _melee(s) >= 2 and c.can_queue(CLEAVE):
                return CLEAVE, False
            return None, False
        if _melee(s) == 1:
            if not cls.reserve_single(c):
                return base, True
            return WW if s.ready(WW) else None, True
        if s.ready(WW):
            return WW, True
        if s.cd(WW) <= p.ww_reserve_window_ms:
            if s.queue and s.queue_active and not p.can_pay(s, s.queue):
                return "cancel_queue", False
            if s.stance != "berserker" and s.ready(BERSERKER):
                return BERSERKER, False
            if base in (SLAM, "warrior.hamstring", BATTLE):
                return None, True
        if c.can_queue(CLEAVE) and base in (None, HS, CLEAVE, BATTLE, "warrior.hamstring"):
            return CLEAVE, True
        return None if base in QUEUES and not p.can_pay(s, base) else base, True


class O2_SlamAdmissionCommit:
    """Turtle Slam preserves the main-hand timer. Project only the Execute window."""
    @staticmethod
    def emergency(s, p):
        gain = s.slam_remaining_ms - s.gcd_remaining_ms
        return (s.target_hp_pct <= 2
                or s.target_hp_pct <= 20 and s.ready(EXECUTE) and gain > p.stop_cast_gain_ms
                or _melee(s) >= 2 and s.ready(WW))

    @classmethod
    def offers(cls, c):
        s = c.s
        if s.slam_remaining_ms:
            return ("O2",) if c.base == "stop_cast" or cls.emergency(s, c.p) else ()
        if _melee(s) != 1 or not s.ready(SLAM):
            return ()
        if c.base == SLAM:
            return ("O2", "O2_SKIP")
        if (c.base in (None, "warrior.hamstring") and s.rage >= SLAM_COST and s.cd(WW) > 500
                and s.target_hp_pct > c.p.slam_execute_pct
                and (s.cat_is_boss or s.target_max_hp >= c.p.slam_min_hp)):
            return ("O2",)
        return ()

    @classmethod
    def step(cls, c, entering):
        s, m, p = c.s, c.m, c.p
        if s.slam_remaining_ms:
            if cls.emergency(s, p):
                return "stop_cast", True
            return None, False
        if m.active == "O2_SKIP":
            return None, True
        projected_hp = (s.target_hp_pct - m.dps_by_index.get(s.target_index, 0)
                        * (s.slam_cast_ms + p.slam_safety_ms) / (10 * max(1, s.target_max_hp)))
        if c.base == SLAM:
            if s.target_hp_pct <= 20 and s.ready(EXECUTE):
                return EXECUTE, True
            if s.ready(WW):
                return WW, True
            if projected_hp <= 20:
                return None, True
        elif projected_hp <= p.slam_execute_pct:
            return c.base, True
        return SLAM, False


class O3_SweepingPrepCharge:
    """Bound the preparation window, rechecking the rage bridge on each step."""
    @staticmethod
    def precast(c):
        return (c.p.allow_1t_precast and c.s.v30_active
                and not c.p.sweeping_consume_without_secondary and _melee(c.s) == 1
                and c.s.rage <= 35)

    @staticmethod
    def has_path(c, remaining):
        s = c.s
        retained = min(s.rage, TACTICAL_MASTERY_CAP) if s.stance != "battle" else s.rage
        return (retained >= s.sweeping_strikes_cost
                or c.allowed(BLOODRAGE) and s.in_combat and s.ready(BLOODRAGE)
                or not s.queue and 0 <= s.mh_swing_remaining_ms <= remaining)

    @classmethod
    def offers(cls, c):
        s = c.s
        if (s.slam_remaining_ms or not c.allowed(SS) or s.cd(SS)
                or s.sweeping_strikes_stacks or SS in s.buffs
                or _melee(s) < 2 and not cls.precast(c)
                or not cls.has_path(c, c.p.sweeping_window_ms)):
            return ()
        return ("O3", "O3_WW_FIRST") if s.ready(WW) else ("O3",)

    @classmethod
    def step(cls, c, entering):
        s, m, p = c.s, c.m, c.p
        if entering:
            m.deadline_ms = s.now_ms + p.sweeping_window_ms
            if m.active == "O3_WW_FIRST" or (
                    _melee(s) >= 2 and s.stance != "battle" and s.ready(WW) and s.rage >= 40):
                return WW, False
        remaining = m.deadline_ms - s.now_ms
        # Queue acceptance is off-GCD. Defer the stance change until the
        # replacement actually spends rage on the imminent main-hand swing.
        if (m.phase == "cleave" and s.queue == CLEAVE and s.queue_active and remaining >= 0
                and c.allowed(SS) and s.last_mh_swing_ms <= m.entered_ms):
            return None if c.base in (BATTLE, "cancel_queue", HS) else c.base, False
        if (remaining < 0 or not c.allowed(SS) or s.cd(SS) or SS in s.buffs
                or s.sweeping_strikes_stacks or _melee(s) < 2 and not cls.precast(c)
                or not cls.has_path(c, remaining)):
            m.phase = "return"
        if m.phase == "return":
            if s.stance == "battle" and s.ready(BERSERKER):
                return BERSERKER, True
            return c.base, s.stance != "battle" or remaining < -GCD_MS
        if (_melee(s) >= 2 and s.stance != "battle" and s.rage > 50 and s.cd(WW) > 0
                and s.mh_swing_remaining_ms <= 600 and c.can_queue(CLEAVE)):
            m.phase = "cleave"
            return CLEAVE, False
        if s.ready(SS) and s.rage >= s.sweeping_strikes_cost:
            m.phase = "return"
            return SS, False
        prep = SweepingPrepRequest(sweeping_cost=s.sweeping_strikes_cost,
                                   allow_1t_precast=cls.precast(c))
        action = prep.action(s, bloodrage=c.allowed(BLOODRAGE))
        if action:
            return action, False
        # A temporary stance lock or a pending swing must leave other GCDs usable.
        return None if c.base in (*QUEUES, BERSERKER) else c.base, False


class O4_ExecuteRetargetReturn:
    """Switch to a surviving Execute target or a durable Cleave primary, then return."""
    @staticmethod
    def needs_anchor(c):
        s = c.s
        hp = s.target_health_by_index.get(s.target_index, s.target_max_hp * s.target_hp_pct / 100)
        return (s.target_hp_pct < 12
                and hp * 1000 < c.m.dps_by_index.get(s.target_index, 0) * s.mh_swing_remaining_ms)

    @staticmethod
    def targets(c, execute):
        s, p = c.s, c.p
        if _melee(s) < 2 or s.slam_remaining_ms or c.base in ACTION_RESOURCES:
            return []
        if execute:
            if (s.gcd_remaining_ms or s.rage < s.execute_cost or s.cd(EXECUTE)
                    or s.target_hp_pct <= 20 or s.ready(WW)):
                return []
        elif (s.queue != CLEAVE and not c.can_queue(CLEAVE)) or s.target_hp_pct > 25:
            return []
        cost_ms = max(p.press_ms, p.switch_delay_ms)
        if s.target_index in s.boss_indexes:
            cost_ms += p.switch_delay_ms
        if not execute:
            cost_ms += s.mh_swing_remaining_ms
        result = []
        for i in s.physical_attackable_target_indexes:
            if i == s.target_index:
                continue
            hp, pct = s.target_health_by_index[i], s.target_health_pct_by_index[i]
            if (pct <= 20) != execute:
                continue
            margin = hp - c.m.dps_by_index.get(i, 0) * cost_ms / 1000
            if margin > p.execute_hp_floor:
                result.append((margin, i))
        return result

    @classmethod
    def offers(cls, c):
        return tuple(k for k, execute in (("O4", True), ("O4_ANCHOR", False))
                     if cls.targets(c, execute))

    @classmethod
    def step(cls, c, entering):
        s, m, p = c.s, c.m, c.p
        execute = m.active == "O4"
        if entering:
            m.target = max(cls.targets(c, execute))[1]
            m.return_target = next((i for i in (*s.boss_indexes, s.target_index)
                                    if i != m.target and i in s.physical_attackable_target_indexes), None)
            m.deadline_ms = s.now_ms + p.switch_delay_ms + (
                GCD_MS if execute else s.mh_swing_remaining_ms + p.press_ms)
            return f"target:{m.target}", False
        if m.phase == "switch_back":
            if s.now_ms < m.return_after_ms:
                return None, False
            return c.base, True
        if (s.now_ms >= m.deadline_ms or s.target_index != m.target
                or execute and s.target_hp_pct > 20
                or not execute and s.last_mh_swing_ms > m.entered_ms):
            m.phase = "return"
        if m.phase == "return":
            if (m.return_target != s.target_index
                    and m.return_target in s.physical_attackable_target_indexes):
                if s.slam_remaining_ms:
                    return None, False
                m.phase, m.return_after_ms = "switch_back", s.now_ms + p.switch_delay_ms
                return f"target:{m.return_target}", False
            return c.base, True
        if s.now_ms < m.entered_ms + p.switch_delay_ms:
            return None, False
        if execute:
            if s.ready(EXECUTE):
                m.phase = "return"
                return EXECUTE, False
            return None, False
        return CLEAVE if c.can_queue(CLEAVE) else c.base, False


class O5_EndWavePoolBurstPrep:
    """Preserve only long cooldowns at a visible, nearly complete death gate."""
    @staticmethod
    def pooling(c):
        return (c.has_next_wave and c.m.wave_ttk_ms is not None
                and 0 < c.m.wave_ttk_ms <= c.p.pool_ttk_ms)

    @classmethod
    def offers(cls, c):
        if cls.pooling(c) and not c.s.slam_remaining_ms and ACTION_RESOURCES.get(c.base) in LONG:
            return ("O5",)
        return ()

    @classmethod
    def step(cls, c, entering):
        if not cls.offers(c):
            return c.base, True
        # Returning WAIT alone would repeatedly block the expert behind the
        # same ready major. Keep the rest of its priority list on this press.
        alternative = c.reconsider(LONG) if c.reconsider else None
        return None if alternative == "cancel_queue" else alternative, True


_OPTIONS = {"O1": O1_WWWindowQueueReserve, "O2": O2_SlamAdmissionCommit,
            "O3": O3_SweepingPrepCharge, "O4": O4_ExecuteRetargetReturn,
            "O5": O5_EndWavePoolBurstPrep}


def _features(c: _Context) -> dict:
    s, m = c.s, c.m
    return {
        "rage": s.rage, "melee_count": _melee(s), "target_hp_pct": s.target_hp_pct,
        "target_max_hp": s.target_max_hp, "is_boss": int(s.contra_is_boss),
        "berserker": int(s.stance == "berserker"), "sunder_stacks": s.sunder_stacks,
        "flurry": int("warrior.flurry" in s.buffs), "gcd_remaining_ms": s.gcd_remaining_ms,
        "ww_cd_ms": min(60_000, s.cd(WW)), "queued": int(bool(s.queue)),
        "mh_swing_remaining_ms": s.mh_swing_remaining_ms, "slam_cast_ms": s.slam_cast_ms,
        "slam_remaining_ms": s.slam_remaining_ms, "sweeping_stacks": s.sweeping_strikes_stacks,
        "sweeping_remaining_ms": s.sweeping_strikes_remaining_ms, "wave_age_ms": s.wave_age_ms,
        "wave_ttk_ms": -1 if m.wave_ttk_ms is None else min(round(m.wave_ttk_ms), 600_000),
        "has_next_wave": int(c.has_next_wave), "base_queue": int(c.base in QUEUES),
        "base_slam": int(c.base == SLAM), "base_wait": int(c.base is None),
        "base_major": int(c.base in MAJORS),
    }


def _matches(predicates, features):
    return all(k in features and (features[k] <= t if op == "<=" else features[k] >= t)
               for k, op, t in predicates)


@dataclass(frozen=True)
class DistilledOptionPolicyV2:
    """First matching eligible rule wins. An empty list is exact delegation."""
    guards: tuple[dict, ...] = ()
    training_groups: tuple[tuple[str, int], ...] = ()

    def __post_init__(self):
        if not isinstance(self.training_groups, (tuple, list)):
            raise ValueError("expected option training groups")
        object.__setattr__(self, "guards", tuple(self.guards))
        if self.guards and not self.training_groups:
            raise ValueError("option guards require training groups")
        groups = []
        for group in self.training_groups:
            if (not isinstance(group, (tuple, list)) or len(group) != 2
                    or not isinstance(group[0], str) or not group[0].strip()):
                raise ValueError("invalid option training group")
            groups.append((group[0], validate_track_a_seed(group[1])))
        if len(set(groups)) != len(groups):
            raise ValueError("duplicate option training group")
        object.__setattr__(self, "training_groups", tuple(groups))

    @property
    def train_seeds(self):
        return tuple(sorted({seed for _, seed in self.training_groups}))

    @property
    def n_unique_seeds(self):
        return len(self.train_seeds)

    def choose(self, features, offers):
        for guard in self.guards:
            kind = guard["option_id"]
            if (kind == "WAIT" or kind in offers) and _matches(guard["predicates"], features):
                return kind
        return None

    def to_dict(self):
        return {"schema": POLICY_SCHEMA, "guards": list(self.guards),
                "training_groups": [list(k) for k in self.training_groups],
                "train_seeds": list(self.train_seeds), "n_unique_seeds": self.n_unique_seeds}

    @classmethod
    def from_dict(cls, data):
        if data.get("schema") != POLICY_SCHEMA or "training_groups" not in data:
            raise ValueError("expected a Track A option policy")
        for guard in data["guards"]:
            if (not 1 <= len(guard["predicates"]) <= 2
                    or any(op not in ("<=", ">=") or not math.isfinite(t)
                           for _, op, t in guard["predicates"])):
                raise ValueError("invalid option guard")
        policy = cls(tuple(data["guards"]), data["training_groups"])
        for key in ("train_seeds", "training_seeds"):
            if key in data and (not isinstance(data[key], (tuple, list))
                                or sorted(map(validate_track_a_seed, data[key])) != list(policy.train_seeds)):
                raise ValueError("option training seeds disagree with training groups")
        if data.get("n_unique_seeds", policy.n_unique_seeds) != policy.n_unique_seeds:
            raise ValueError("option training seed count disagrees with training groups")
        return policy


class OptionController:
    """Online option arbitration. No intervention is enabled by default."""

    def __init__(self, *, enabled=False, policy=None, tape=None, **thresholds):
        self.params = OptionThresholds(**thresholds)
        self.memory = OptionMemory()
        if isinstance(policy, Mapping):
            policy = DistilledOptionPolicyV2.from_dict(policy)
        if policy is not None and not isinstance(policy, DistilledOptionPolicyV2):
            raise ValueError("expected a distilled option policy")
        self.policy = policy
        self.tape = tape
        if isinstance(enabled, str):
            enabled = (enabled,)
        self.enabled = set(_OPTIONS if enabled is True else enabled or ())
        counters = ("eligible", "entries", "changed", "accepted",
                    "waits_acknowledged", "accepted_native_submissions")
        self.telemetry = {k: dict.fromkeys(counters, 0) for k in (*_OPTIONS, "WAIT")}
        self.pending = None
        self.last_press = None
        self.ordinal = 0

    @property
    def active(self):
        return self.memory.active

    def _select(self, c, offers):
        if self.policy is not None:
            return self.policy.choose(_features(c), offers) if offers else None
        order = ("O5", "O4", "O4_ANCHOR", "O3", "O1", "O2")
        for variant in order:
            if variant not in offers or variant.split("_")[0] not in self.enabled:
                continue
            if variant == "O4_ANCHOR" and not O4_ExecuteRetargetReturn.needs_anchor(c):
                continue
            return variant
        return next((k for k in offers if k not in _OPTIONS and k in self.enabled), None)

    def decide(self, state: TrackAStateV1, base_action: str | None, *, wave=None,
               has_next_wave=False, press=None, substep=None, accepted=(), results=(),
               blocked=(), seen=(), reconsider=None) -> str | None:
        self.pending = None
        retarget = state.physical_retarget
        if retarget:
            base_action = retarget
        if base_action in seen or base_action in QUEUES and "cancel_queue" in seen:
            base_action = None
        if not self.enabled and self.policy is None and self.tape is None:
            return base_action
        m, s = self.memory, state
        m.update(s, wave)
        if retarget:
            # A mandatory physical retarget takes priority even mid-option.
            m.exit(s.now_ms)
        c = _Context(s, base_action, m, self.params, has_next_wave, frozenset(blocked), frozenset(seen),
                     reconsider)
        if press is None:
            press = s.now_ms // self.params.press_ms + 1
        self.ordinal = self.ordinal + 1 if self.last_press == press else 0
        self.last_press = press
        substep = self.ordinal if substep is None else substep
        # A completed Slam ends its commitment before the next physical key,
        # which can immediately admit another cast or select a different option.
        finished_slam = m.active == "O2" and not s.slam_remaining_ms
        if finished_slam:
            m.exit(s.now_ms)
        entering = m.active is None
        offers = ()
        if entering and (finished_slam or m.last_exit_ms != s.now_ms):
            offers = tuple(k for option in _OPTIONS.values() for k in option.offers(c))
        kind = self._select(c, offers) if entering else m.active
        if self.tape is not None:
            # Keep passive end-wave observations in the teacher's stratified
            # sample without changing the reference policy's offers.
            if offers and c.base is None and not s.slam_remaining_ms and O5_EndWavePoolBurstPrep.pooling(c):
                offers += ("O5",)
            intervention = self.tape.observe(c, press, substep, offers, accepted, results)
            if intervention == "EXPERT_DELEGATE":
                kind = None
            elif intervention and intervention != "REFERENCE_POLICY":
                kind = intervention
        if kind is not None:
            group = kind.split("_")[0]
            counts = self.telemetry[group]
            counts["eligible"] += 1
            if entering:
                counts["entries"] += 1
                m.active, m.entered_ms = kind, s.now_ms
            action, done = (None, True) if kind == "WAIT" else _OPTIONS[group].step(c, entering)
            if done:
                m.exit(s.now_ms)
        else:
            action = base_action
        if action in c.seen or action in QUEUES and "cancel_queue" in c.seen:
            action = None
        if kind is not None and action != base_action:
            counts["changed"] += 1
            if action is None:
                counts["waits_acknowledged"] += 1
            else:
                self.pending = (action, group)
        if self.tape is not None:
            self.tape.decided(kind, action)
        return action

    def on_accepted(self, key):
        if self.pending is not None:
            expected, group = self.pending
            if expected != key:
                raise ValueError("accepted option action differs from the chosen action")
            self.telemetry[group]["accepted"] += 1
            self.telemetry[group]["accepted_native_submissions"] += 1
            self.pending = None
        if self.tape is not None:
            self.tape.accepted(key)


@dataclass
class _Point:
    press: int
    substep: int
    wave: int
    time_ms: int
    visible_digest: str
    offers: tuple[str, ...]
    features: dict
    legal: tuple[str, ...]
    prior_actions: int
    base_action: str | None
    action: str | None = None
    kind: str | None = None
    accepted: bool = False

    @property
    def key(self):
        return self.press, self.substep, self.visible_digest


def _json_default(value):
    return sorted(value) if isinstance(value, (set, frozenset)) else vars(value)


class OptionReplayTape:
    """Verify observations, choices and native receipts from load to the exact fork."""

    def __init__(self, reference=None, index=-1, variant=None):
        self.reference, self.index = reference, index
        self.variant = "EXPERT_DELEGATE" if variant == "DELEGATE" else variant
        self.points: list[_Point] = []
        self.digest = sha256()
        self.actions_cursor = self.results_cursor = 0
        self.forked = False

    def observe(self, c, press, substep, offers, accepted, results):
        s = c.s
        state = {k: v for k, v in vars(s).items() if not k.startswith("_")}
        data = (press, substep, state, c.m, c.base, c.has_next_wave, c.blocked, c.seen,
                accepted[self.actions_cursor:], results[self.results_cursor:])
        self.digest.update(json.dumps(data, sort_keys=True, default=_json_default,
                                      separators=(",", ":"), allow_nan=False).encode())
        self.actions_cursor, self.results_cursor = len(accepted), len(results)
        legal = tuple(k for k in (*NATIVE_ACTION_REFS, "trinket.13", "trinket.14")
                      if s.ready(k) and ACTION_RESOURCES.get(k) not in c.blocked
                      and k not in c.seen and not (k in QUEUES and "cancel_queue" in c.seen))
        if s.slam_remaining_ms:
            legal += ("stop_cast",)
        if s.queue and s.queue_active:
            legal += ("cancel_queue",)
        legal += tuple(f"target:{i}" for i in s.physical_attackable_target_indexes if i != s.target_index)
        point = _Point(press, substep, c.m.wave, s.now_ms, self.digest.hexdigest(),
                       offers, _features(c), legal, len(accepted), c.base)
        i = len(self.points)
        if i and (press, substep) <= (self.points[-1].press, self.points[-1].substep):
            raise ValueError("repeated or non-monotone option decision")
        self.points.append(point)
        if self.reference is not None and i <= self.index:
            expected = self.reference.points[i]
            if expected.key != point.key or expected.offers != point.offers:
                raise ValueError(f"option replay prefix mismatch at {press}/{substep}")
            if i == self.index:
                if self.variant not in ("WAIT", "EXPERT_DELEGATE", "REFERENCE_POLICY", *offers):
                    raise ValueError("option was not eligible at entry")
                self.forked = True
                return self.variant
        return None

    def decided(self, kind, action):
        point = self.points[-1]
        point.action, point.kind = action, kind
        self.digest.update(json.dumps([kind, action]).encode())

    def accepted(self, key):
        point = self.points[-1]
        if point.action != key or point.accepted:
            raise ValueError("unexpected native option acceptance")
        point.accepted = True

    def validate(self, score):
        if not (score["duration_ms"] > 0 and score.get("completed", True)
                and score.get("clear", True) and not score.get("technical_invalids")):
            raise ValueError("incomplete option rollout")
        if self.reference is not None and not self.forked:
            raise ValueError("option rollout terminated before its intervention")
        for i, point in enumerate(self.points):
            next_action = (score["_accepted"][point.prior_actions]
                           if len(score["_accepted"]) > point.prior_actions else None)
            if point.action is None:
                # Wait can have no cast receipt. Confirm it closed the physical
                # key and that no native action was submitted on the suffix.
                if ((i + 1 < len(self.points) and self.points[i+1].press == point.press)
                        or next_action and next_action.time_ms == point.time_ms):
                    raise ValueError("option wait did not close its press")
                point.accepted = True
            elif not next_action or (next_action.key, next_action.time_ms) != (point.action, point.time_ms):
                raise ValueError("option decision differs from the native action ledger")
            if not point.accepted:
                raise ValueError("unacknowledged option decision")
        if self.variant == "REFERENCE_POLICY" and self.points != self.reference.points:
            raise ValueError("reference replay changed the decision trajectory")
        if (self.variant == "EXPERT_DELEGATE"
                and self.points[self.index].action != self.reference.points[self.index].base_action):
            raise ValueError("delegation did not apply the underlying expert action")
        if self.variant == "WAIT" and self.points[self.index].action is not None:
            raise ValueError("requested wait was not applied")


def _short(score, point):
    """Damage through two native GCD intervals and two distinct later swings."""
    actions = score["_accepted"][point.prior_actions:]
    gcds = [a for a in actions if a.consumed_gcd]
    end = score["duration_ms"]
    gcd_end = gcds[1].time_ms + gcds[1].gcd_after_ms if len(gcds) >= 2 else end + 1
    hits = [h for h in score["_hits"] if h.time_ms >= point.time_ms]
    swings = sorted({h.time_ms for h in hits if h.time_ms > point.time_ms and (
        h.action.other_id == 7 and h.action.tag == 1 or
        h.action.spell_id in (25286, 11567, 20569) and h.action.tag == 0)})
    swing_end = swings[1] if len(swings) >= 2 else end
    return (sum(h.applied_damage for h in hits if h.time_ms < gcd_end),
            sum(h.applied_damage for h in hits if h.time_ms <= swing_end))


def _stratified_entries(points, budget):
    """Balance family coverage first, then wave phase and underlying action.

    Each entry evaluates *all* its offers. Count a family once per entry even
    if several variants are offered. Phase uses only the observed wave clock.
    """
    remaining = {i: {k.split("_")[0] for k in p.offers}
                 for i, p in enumerate(points) if p.offers}
    if budget is None or len(remaining) <= budget:
        return list(remaining)
    totals, phases, actions = Counter(), Counter(), Counter()

    def phase(point):
        return point.wave, point.features["wave_age_ms"] // 10_000

    def priority(i):
        p = points[i]
        return min((totals[f], phases[f, phase(p)], actions[f, p.base_action], i)
                   for f in remaining[i])

    chosen = []
    for _ in range(budget):
        index = min(remaining, key=priority)
        chosen.append(index)
        point = points[index]
        for family in remaining.pop(index):
            totals[family] += 1
            phases[family, phase(point)] += 1
            actions[family, point.base_action] += 1
    return chosen


def family_coverage_counts(rows):
    """Number of distinct collected entries offering each family."""
    entries = {family: set() for family in _OPTIONS}
    for r in rows:
        family = r["option_id"].split("_")[0]
        if family in entries:
            entries[family].add((r["scenario_id"], r["seed"], r["press"], r["substep"]))
    return {k: len(v) for k, v in entries.items()}


def collect_option_advantages(scenario_id: str, seed: int,
                              rollout: Callable[[OptionReplayTape], Mapping[str, Any]], *,
                              max_entries: int | None = DEFAULT_MAX_ENTRIES) -> list[dict]:
    """Run a complete reference then reload the same scenario/seed for every fork.

    The runner supplies a fresh controller bound to the tape on each call. Never
    rank entries using outcomes. None enumerates every eligible substep.
    """
    validate_track_a_seed(seed)
    if max_entries is not None and (type(max_entries) is not int or max_entries < 1):
        raise ValueError("expected a positive option entry budget")
    reference = OptionReplayTape()
    baseline = rollout(reference)
    reference.validate(baseline)
    rows = []
    for index in _stratified_entries(reference.points, max_entries):
        point = reference.points[index]
        before_gcd, before_swing = _short(baseline, point)
        for variant in ("REFERENCE_POLICY", "EXPERT_DELEGATE", "WAIT", *point.offers):
            tape = OptionReplayTape(reference, index, variant)
            score = rollout(tape)
            tape.validate(score)
            candidate = tape.points[index]
            after_gcd, after_swing = _short(score, candidate)
            delta = {name: score[name] - baseline[name]
                     for name in ("total_damage", "duration_ms", "dps", "boss_damage")}
            if variant == "REFERENCE_POLICY" and any(delta.values()):
                raise ValueError("reference replay did not reproduce terminal scores")
            # Multi-step options can agree at entry and diverge at a later key.
            def trajectory(points):
                return [(r.press, r.substep, r.action) for r in points[index:]]
            changed = trajectory(reference.points) != trajectory(tape.points)
            rows.append({
                "event": "OPTION_ENTRY", "seed": seed, "scenario_id": scenario_id,
                "wave": point.wave, "press": point.press, "substep": point.substep,
                "time_ms": point.time_ms, "visible_digest": point.visible_digest,
                "visible_features": point.features, "legal_actions": list(point.legal),
                "branch_id": f"branch_{len(rows) + 1}", "offered_options": list(point.offers),
                "base_action": point.base_action, "reference_action": point.action,
                "option_id": "DELEGATE" if variant == "EXPERT_DELEGATE" else variant,
                "intervention": variant, "proposal": candidate.action,
                "changed": changed, "accepted": candidate.accepted, "prefix_verified": True,
                "delta_damage": delta["total_damage"], "delta_duration_ms": delta["duration_ms"],
                "delta_dps": delta["dps"], "delta_boss_damage": delta["boss_damage"],
                "delta_damage_2gcd": after_gcd - before_gcd,
                "delta_damage_2swing": after_swing - before_swing,
            })
    return rows


def _statistics(rows, groups):
    """One conditional effect and one trigger frequency per independent seed."""
    matched = defaultdict(list)
    for group, _, delta in rows:
        matched[group].append(delta)
    n = len(matched)
    if not n:
        return None
    means = [fmean(values) for values in matched.values()]
    average = fmean(means)
    frequency = sum(len(v) / groups[g] for g, v in matched.items()) / len(groups)
    se = stdev(means) / math.sqrt(n) if n >= 2 else None
    lower = average - 1.96 * se if se is not None else None
    return {"support": n, "trigger_frequency": frequency, "mean_delta_dps": average,
            "se_delta_dps": se, "lower95_delta_dps": lower, "expected_delta_dps": frequency * average}


def _learn(rows, groups, minimum, max_depth):
    """Coarse threshold search, followed by local coordinate refinement."""
    if len({r[0] for r in rows}) < minimum:
        return None
    values = {k: sorted({f[k] for _, f, _ in rows if k in f})
              for k in sorted({k for _, f, _ in rows for k in f})}
    # A first condition that matches every example gives a legal depth-one
    # unconditional choice when the option's own admission gate suffices.
    splits = [(key, ">=", levels[0]) for key, levels in list(values.items())[:1]]
    for key, levels in values.items():
        if len(levels) < 2:
            continue
        cuts = sorted({round((len(levels)-1) * q / 4) for q in (0, 1, 2, 3, 4)})
        for i in cuts:
            if i > 0:
                splits.append((key, ">=", levels[i]))
            if i < len(levels)-1:
                splits.append((key, "<=", levels[i]))

    def rank(guard):
        matches = [r for r in rows if _matches(guard, r[1])]
        stats = _statistics(matches, groups)
        if not stats or stats["support"] < minimum:
            return -math.inf, -math.inf, -len(guard)
        bound = stats["lower95_delta_dps"]
        if bound is None:
            bound = stats["mean_delta_dps"]
        return (bound * stats["trigger_frequency"], stats["expected_delta_dps"], -len(guard))

    if not splits:
        return None
    singles = sorted(((s,) for s in splits), key=rank, reverse=True)
    best = singles[0]
    if max_depth == 2:
        pairs = [first + (other,) for first in singles[:6] for other in splits
                 if first[0][:2] != other[:2]]
        best = max([best, *pairs], key=rank)
    for axis in range(len(best)):
        key, op, cutoff = best[axis]
        levels = values[key]
        position = levels.index(cutoff)
        radius = max(1, len(levels) // 8)
        neighbors = {position + offset for offset in (-radius, -1, 1, radius)}
        local = [best[:axis] + ((key, op, levels[i]),) + best[axis+1:]
                 for i in sorted(neighbors) if 0 <= i < len(levels)]
        best = max([best, *local], key=rank)
    return best


def distill_sparse_option_guards(advantage_rows: Iterable[Mapping[str, Any]],
                                 min_support: int = 6, min_mean_delta_dps: float = 0.0,
                                 *, max_guards: int = 8,
                                 eval_seeds: Iterable[int] = (), changed_only: bool = True,
                                 max_depth: int = 1, cv_lower_z: float = 0.0,
                                 final_z: float = 1.28) -> DistilledOptionPolicyV2:
    """Cross-fit by seed, evaluate held-out choices, then refit on all seeds.

    Repeated entries and scenarios contribute to the seed's conditional mean.
    Unchanged branches count toward entry frequency but by default do not
    train guards. Rows predating the changed flag keep their original effect.
    The confidence gates use seed-level standard errors. The reported 95%
    lower bound always uses 1.96, independent of the selection thresholds.
    With one seed there is no out-of-fold estimate and the policy delegates.
    """
    if (min_support < 1 or max_guards < 1 or not math.isfinite(min_mean_delta_dps)
            or type(changed_only) is not bool or type(max_depth) is not int or max_depth not in (1, 2)
            or any(not math.isfinite(z) or z < 0 for z in (cv_lower_z, final_z))):
        raise ValueError("invalid sparse option thresholds")
    evaluation = {validate_track_a_seed(seed) for seed in eval_seeds}
    samples, entries = defaultdict(list), defaultdict(set)
    seen = set()
    for ordinal, row in enumerate(advantage_rows):
        if row.get("event", "OPTION_ENTRY") != "OPTION_ENTRY":
            continue
        seed = validate_track_a_seed(row["seed"])
        if seed in evaluation:
            raise ValueError("option training and evaluation seeds must be disjoint")
        if not row.get("prefix_verified", True) or not row.get("accepted", True):
            continue
        group = row["scenario_id"], seed
        kind, features, delta = row["option_id"], row["visible_features"], row["delta_dps"]
        if not math.isfinite(delta) or not all(math.isfinite(v) for v in features.values()):
            raise ValueError("option features and advantages must be finite")
        k = row.get("press", ordinal), row.get("substep", 0), row.get("visible_digest")
        if (group, kind, k) in seen:
            raise ValueError("duplicate option label for one entry")
        seen.add((group, kind, k))
        entries[group].add(k)
        if kind not in ("DELEGATE", "EXPERT_DELEGATE", "REFERENCE_POLICY"):
            if kind != "WAIT" and kind.split("_")[0] not in _OPTIONS:
                raise ValueError("unknown option variant")
            if not changed_only or row.get("changed") is not False:
                samples[kind].append((seed, features, float(delta)))

    groups = Counter()
    for (_, seed), points in entries.items():
        groups[seed] += len(points)
    ids = sorted(groups)
    folds = min(3, len(ids))
    required_support = max(2, min_support)
    guards = []
    for kind, rows in sorted(samples.items()):
        # Assign folds once so every scenario and variant follows its seed.
        if len({r[0] for r in rows}) < required_support:
            continue
        tested = []
        for fold in range(folds):
            held = set(ids[fold::folds])
            train = [r for r in rows if r[0] not in held]
            minimum = max(1, min_support * (folds-1) // folds)
            predicates = _learn(train, {k: n for k, n in groups.items() if k not in held},
                                minimum, max_depth)
            if predicates:
                tested.extend(r for r in rows if r[0] in held and _matches(predicates, r[1]))
        out = _statistics(tested, groups)
        if (not out or out["support"] < required_support
                or out["mean_delta_dps"] <= min_mean_delta_dps
                or out["mean_delta_dps"] - cv_lower_z * out["se_delta_dps"] <= 0):
            continue
        best = _learn(rows, groups, required_support, max_depth)
        if not best:
            continue
        final = _statistics((r for r in rows if _matches(best, r[1])), groups)
        if (not final or final["support"] < required_support
                or final["mean_delta_dps"] < min_mean_delta_dps
                or final["mean_delta_dps"] - final_z * final["se_delta_dps"] <= 0):
            continue
        guards.append({"option_id": kind, "predicates": [list(v) for v in best],
                       "cross_fit": out, "fold_count": folds, **final})
    guards.sort(key=lambda g: (-g["cross_fit"]["expected_delta_dps"], len(g["predicates"]),
                               g["option_id"]))
    return DistilledOptionPolicyV2(tuple(guards[:max_guards]), tuple(sorted(entries)))
