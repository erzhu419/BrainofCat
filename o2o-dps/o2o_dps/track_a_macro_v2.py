"""Causal cooldown proposals and paired, full-encounter schedule fitting.

Only the trainer consumes terminal scores. The live controller receives the
current encounter name, actual unlock time, visible actions and a small table
of training estimates. A nomination has no side effects on clocks or stock.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean, median, stdev
from typing import Literal, Mapping

from .raid_cooldown_schedule_v1 import (
    BOSS, TRASH, CooldownPackageV1, CooldownUseV1, EncounterCooldownCellV1,
    allocate_raid_cooldown_packages_v1,
)
from .track_a_capability_parity_receipt_v1 import verify_track_a_capability_parity
from .track_a_native_capabilities_v1 import RESOURCE_ACTION_KEYS, TrackAStateV1, validate_track_a_seed
from .track_a_phase1_control_v1 import POTION, RAGE, SAPPER, SWEEP
from .track_a_phase1_environment_v1 import STOCK

DW, RECK = "death_wish", "recklessness"
TRINKETS = ("trinket_slot_13", "trinket_slot_14")
LONG = (*TRINKETS, SAPPER, DW, RECK, POTION)
ROUTE_BURST = (*LONG, "juju_flurry")
SS, BR = RESOURCE_ACTION_KEYS[SWEEP], RESOURCE_ACTION_KEYS[RAGE]
BATTLE, BERSERKER = "warrior.battle_stance", "warrior.berserker_stance"
NATIVE = "DELEGATE_ALL"
ROUTE = "ROUTE_OPPORTUNITY_COST"
UNIVERSAL_TRACK_A_V2 = "UNIVERSAL_TRACK_A_V2"
CANDIDATES = {
    "S4": ("S4_ALL_IN", "S4_WW_CLEAVE_THEN_SS", UNIVERSAL_TRACK_A_V2),
    "S5": ("S5_OPENER_STANCE_FIRST", "S5_OPENER_DW_THEN_STANCE",
           "S5_OPENER_RECK_SUNDER5_OR_EXEC", "S5_OPENER_RECK_STACK_DW", UNIVERSAL_TRACK_A_V2),
    "S6": ("S6_DELEGATE_NATIVE", "S6_SS_ADD_WINDOW_ONLY", "S6_HOLD_BURST_FOR_CLEAVE_OR_SUNDER",
           UNIVERSAL_TRACK_A_V2),
    "R1-A": ("SAVE_LONG_FOR_BOSS", ROUTE, UNIVERSAL_TRACK_A_V2),
    "R1-B": ("SAVE_LONG_FOR_BOSS", ROUTE, UNIVERSAL_TRACK_A_V2),
    "R1-C": ("S4_ALL_IN", "S4_HOLD_SS_FOR_S6", "S4_EARLY_SS_DOUBLE_USE", ROUTE, UNIVERSAL_TRACK_A_V2),
}
TEMPLATES = {NATIVE} | {name for names in CANDIDATES.values() for name in names}
ADD_TRIGGERS = {
    "S6_SS_ADD_WINDOW_ONLY": {SWEEP: 2},
    "S6_HOLD_BURST_FOR_CLEAVE_OR_SUNDER": dict.fromkeys((*TRINKETS, SAPPER, DW, RECK), 2),
}


@dataclass(frozen=True)
class MacroDecision:
    mode: Literal["USE", "HOLD", "DELEGATE"]
    resource: str
    occurrence: int
    until_ms: int | None
    proposal_id: str | None
    reason: str


@dataclass(frozen=True)
class SweepingPrepRequest:
    """Suggest one legal preparation. No suggestion always means fall through.

    The caller owns the v30 charge-preservation experiment and the Bloodrage
    grant. This helper never claims a Sweeping Strikes acceptance.
    """
    sweeping_cost: int = 30
    allow_1t_precast: bool = False

    def action(self, state: TrackAStateV1, *, bloodrage: bool = True) -> str | None:
        minimum = 1 if self.allow_1t_precast and state.v30_active else 2
        if (state.melee_count < minimum or state.slam_remaining_ms or state.cd(SS)
                or SS in state.buffs or state.sweeping_strikes_stacks):
            return None
        if state.stance != "battle":
            return BATTLE if state.ready(BATTLE) else None
        if bloodrage and state.rage < state.sweeping_strikes_cost and state.in_combat and state.ready(BR):
            return BR
        return None


@dataclass(frozen=True)
class PlanEntry:
    """One chosen package occurrence, in wave-relative milliseconds.

    An optional target trigger authorizes an early release for this entry
    alone. Expiry and price checks take precedence over every trigger.
    """
    encounter_id: str
    window_id: str
    resource: str
    occurrence: int
    package_id: str
    gain_now: float
    cost: float = 0.0
    delay_ms: int = 0
    expires_ms: int | None = None
    trigger_min_targets: int | None = None
    supported: bool = True

    @property
    def key(self):
        return self.encounter_id, self.window_id, self.resource, self.occurrence, self.package_id


@dataclass(frozen=True)
class RoutePrior:
    """An observed local package. A single gain covers all of its uses."""
    encounter_id: str
    kind: str
    typical_ms: int
    group: str
    window_id: str
    package_id: str
    uses: tuple[tuple[str, int], ...]
    gain: float
    support: int


def _live_use(state, resource, release):
    action = state.action(RESOURCE_ACTION_KEYS[resource])
    if action is None or not action.cooldown_duration_ms:
        return None
    ref = action.action
    group = "combat_potion" if resource == POTION else resource
    # CooldownUseV1 resolves equipped items by activation identity, including
    # the asymmetric shared lock, even for spell-activated trinkets.
    return CooldownUseV1(resource, group, action.cooldown_duration_ms, release,
                         "ITEM" if ref.item_id else "SPELL", action=ref)


def _replan(priors, encounter, state, elapsed, stock):
    """Re-run the small suffix allocator once per actual unlock.

    The route order and typical spans come from training. Only *current*
    cooldown observations constrain the suffix, including prior shared locks.
    Each call prices the chosen package against the value of skipping this
    cell, in effective damage. Terminal DPS never enters this sum.
    """
    spans = {p.encounter_id: p.typical_ms for p in priors}
    if encounter not in spans:
        return (), {}
    starts = {}
    t = 0
    for name, span in spans.items():
        if name == encounter or starts:
            starts[name] = t
            t += span
    actions = {r: use for r in (*ROUTE_BURST, SWEEP) if (use := _live_use(state, r, 0))}
    groups = defaultdict(lambda: defaultdict(list))
    by_id = {}
    for p in priors:
        if p.encounter_id not in starts or p.support < 2 or not p.uses:
            continue
        start = starts[p.encounter_id]
        uses, clocks, quantities = [], {}, Counter()
        for resource, nominal in p.uses:
            use = actions.get(resource)
            quantities[resource] += 1
            if use is None or (resource in stock and quantities[resource] > stock[resource]):
                break
            # If an unlock slips, propagate the observed lock through every
            # later occurrence and the other trinket in this same package.
            release = max(nominal, elapsed + state.cd(RESOURCE_ACTION_KEYS[resource]) - start,
                          *(clocks.get(group, 0) for group, _ in use.clocks))
            if release >= p.typical_ms:
                break
            uses.append(replace(use, use_at_ms=release))
            for group, duration in use.clocks:
                clocks[group] = release + duration
        else:
            package = CooldownPackageV1(p.package_id, tuple(uses), p.gain)
            groups[p.group][p.encounter_id].append(package)
            by_id[p.encounter_id, p.package_id] = p
    entries, reservations = [], {}
    for alternatives in groups.values():
        cells = [
            EncounterCooldownCellV1(name, by_id[name, packages[0].package_id].kind,
                                    starts[name], tuple(packages))
            for name, packages in alternatives.items()
        ]
        schedule = allocate_raid_cooldown_packages_v1(cells)
        future = [a for a in schedule.assignments if a.encounter_id != encounter]
        for assignment in future:
            for use in assignment.package.uses:
                until = assignment.raid_start_ms + use.use_at_ms
                for r, candidate in actions.items():
                    # Re-evaluate conflicts as time passes within this wave.
                    # A slot with a different item can still block a reserved
                    # activation via the offensive trinket group.
                    deadline = min((until - lock for group, lock in candidate.clocks
                                    if group in dict(use.clocks)), default=None)
                    if stock.get(r) == 1 and r == use.resource_id:
                        deadline = -1
                    if deadline is not None and deadline < reservations.get(r, (math.inf,))[0]:
                        reservations[r] = (deadline, until)
        current = next((a.package for a in schedule.assignments if a.encounter_id == encounter), None)
        if current is None:
            continue
        skip = allocate_raid_cooldown_packages_v1(c for c in cells if c.encounter_id != encounter)
        cost = skip.total_marginal_value - sum(a.package.marginal_value for a in future)
        prior = by_id[encounter, current.package_id]
        cursor = Counter()
        for use in current.uses:
            r = use.resource_id
            entries.append(PlanEntry(
                encounter, prior.window_id, r, cursor[r], current.package_id,
                current.marginal_value, cost, use.use_at_ms, prior.typical_ms,
            ))
            cursor[r] += 1
    return entries, reservations


class MacroControllerV2:
    """One instance per native session. Cursors are zero-based per wave."""
    priority = (SWEEP, *TRINKETS, SAPPER, "juju_flurry", DW, RECK, RAGE, POTION)

    def __init__(self, template=NATIVE, *, stock=None, entries=(), route_priors=(),
                 margin=0.0, sweeping_cost=30, trigger_min_targets=None, train_seeds=()):
        if template not in TEMPLATES:
            raise ValueError(f"unknown schedule template {template}")
        if not math.isfinite(margin) or margin < 0:
            raise ValueError("margin must be nonnegative and finite")
        self.template = template
        self.train_seeds = tuple(map(validate_track_a_seed, train_seeds))
        self.stock = dict(STOCK if stock is None else stock)
        if any(type(n) is not int or n < 0 for n in self.stock.values()):
            raise ValueError("stock must contain nonnegative integer quantities")
        self.trigger_min_targets = dict(ADD_TRIGGERS.get(template, {}) if trigger_min_targets is None
                                        else trigger_min_targets)
        self.margin = margin
        self.sweeping_cost = sweeping_cost
        self.route_priors = tuple(route_priors)
        self.entries = {}
        self._index(entries)
        self.cursor = Counter()
        self._serial = 0
        self._pending = {}
        self._proposal_state = None
        self.encounter = ""
        self.start = 0
        self.has_next_wave = False
        self._replan_due = False
        self._reserved = {}
        self._probe = None

    def _index(self, entries):
        for entry in entries:
            if entry.key in self.entries:
                raise ValueError("duplicate macro nomination")
            self.entries[entry.key] = entry

    def begin_wave(self, encounter, frame, now, *, has_next_wave=None):
        self.encounter, self.frame, self.start = encounter, frame, now
        self._pending.clear()
        self._proposal_state = None
        self._reserved = {}
        self._replan_due = bool(self.route_priors and self.template in (ROUTE, UNIVERSAL_TRACK_A_V2))
        if has_next_wave is None:
            order = tuple(dict.fromkeys(p.encounter_id for p in self.route_priors))
            has_next_wave = encounter in order[:-1]
        self.has_next_wave = has_next_wave

    def _battle_opener(self, state):
        return (self.template == UNIVERSAL_TRACK_A_V2 and state.melee_count == 1
                and state.stance == "battle" and state.wave_age_ms <= 1500)

    def stance_action(self, state):
        if self._battle_opener(state):
            return BERSERKER if not state.slam_remaining_ms and state.ready(BERSERKER) else None
        if (self.template not in {"S5_OPENER_STANCE_FIRST", "S5_OPENER_DW_THEN_STANCE"}
                or state.stance == "berserker" or state.slam_remaining_ms
                or state.now_ms - self.start >= 10_000 or not state.ready(BERSERKER)):
            return None
        if self.template == "S5_OPENER_DW_THEN_STANCE" and state.ready(RESOURCE_ACTION_KEYS[DW]):
            return None
        return BERSERKER

    def _intent(self, s, memory, r):
        """Return a timing intent before checking physical availability."""
        age = s.now_ms - self.start
        t, n = self.template, self.cursor[self.encounter, r]
        native = ("DELEGATE", None, "native")
        use = ("USE", None, t)

        def hold(until=None):
            return "HOLD", self.start + until if until is not None else None, t

        if self._probe:
            group, wave, delay = self._probe
            if r in group:
                if self.encounter != wave:
                    return hold()
                return hold(delay) if age < delay else use
            return native
        if self._replan_due:
            entries, self._reserved = _replan(self.route_priors, self.encounter, s, age, self.stock)
            self._index(entries)
            self._replan_due = False

        if r in self._reserved:
            deadline, until = self._reserved[r]
            if deadline < age < until:
                return hold(until)
            # A slow trash wave can outlast the training estimate. Only the
            # observed unlock starts the next wave and reprices its package.
            if t == UNIVERSAL_TRACK_A_V2 and self.has_next_wave and age >= until:
                return hold()

        # Don't spend a planned potion before Tactical Mastery clips the rage.
        if r in (RAGE, POTION) and self._battle_opener(s):
            return hold()

        # An occurrence can have mutually exclusive windows. An expired
        # window never consumes the occurrence or prevents a later re-price.
        applicable = [e for e in self.entries.values()
                      if (e.encounter_id, e.resource, e.occurrence) == (self.encounter, r, n)]
        for e in sorted(applicable, key=lambda x: x.delay_ms):
            if (not e.supported or not math.isfinite(e.gain_now - e.cost)
                    or e.gain_now <= 0 or e.gain_now - e.cost <= self.margin
                    or (e.expires_ms is not None and age >= e.expires_ms)):
                continue
            triggered = e.trigger_min_targets is not None and s.melee_count >= e.trigger_min_targets
            if age < e.delay_ms and not triggered:
                return "HOLD", self.start + e.delay_ms, e.package_id
            return "USE", None, e.package_id
        if applicable:
            return "DELEGATE", None, "expired or unsupported price"
        if t == UNIVERSAL_TRACK_A_V2:
            # Reservations and priced packages always outrank the pack opener.
            # Without a price, preserve long cooldowns near a visible trash kill.
            boss = bool(s.boss_indexes) or s.cat_is_boss
            ttk = getattr(memory, "wave_ttk_ms", None)
            if (self.has_next_wave and not boss and r in ROUTE_BURST
                    and ttk is not None and 0 < ttk <= 5000):
                return hold()
            if (s.melee_count >= 3 and (not boss or s.wave_age_ms <= 5000)
                    and r in (SWEEP, *TRINKETS, SAPPER, DW, POTION, "juju_flurry")):
                return use
            return native
        if t == ROUTE:
            # The next known pull on this route card is a boss. The TTK
            # estimate itself only uses visible HP deltas.
            order = list(dict.fromkeys(p.encounter_id for p in self.route_priors))
            ttk = getattr(memory, "wave_ttk_ms", None)
            if (r in LONG and len(order) > 1 and self.encounter == order[-2]
                    and ttk is not None and 0 <= ttk <= 4500):
                return hold(age + 4500)
        if t == "SAVE_LONG_FOR_BOSS" and r in LONG:
            return use if s.boss_indexes else hold()
        if t.startswith("S5_OPENER_"):
            if t in {"S5_OPENER_STANCE_FIRST", "S5_OPENER_DW_THEN_STANCE"} and age < 10_000:
                if r == DW and t == "S5_OPENER_DW_THEN_STANCE":
                    return use
                if r in (RAGE, POTION) and (s.stance != "berserker" or s.rage > (55 if r == POTION else 80)):
                    return hold(10_000)
                if r == DW and s.stance != "berserker":
                    return hold(10_000)
            if t == "S5_OPENER_RECK_SUNDER5_OR_EXEC" and r == RECK:
                return use if s.armor_sunder_equivalent_met or s.target_hp_pct <= 22 or age >= 30_000 else hold(30_000)
            if t == "S5_OPENER_RECK_STACK_DW":
                if r == DW:
                    return use
                if r == RECK:
                    return use if RESOURCE_ACTION_KEYS[DW] in s.buffs or age >= 10_000 else hold(10_000)
        minimum = self.trigger_min_targets.get(r)
        adds = minimum is not None and s.melee_count >= minimum
        if t == "S6_SS_ADD_WINDOW_ONLY" and r == SWEEP:
            return use if adds else hold()
        if t == "S6_HOLD_BURST_FOR_CLEAVE_OR_SUNDER" and r in (*TRINKETS, SAPPER, DW, RECK):
            if adds or s.armor_sunder_equivalent_met or s.target_hp_pct <= 22 or age >= 20_000:
                return use
            return hold(20_000)
        if t == "S4_ALL_IN" and s.wave_index == 0 and r in (SWEEP, *LONG):
            return use
        if t == "S4_WW_CLEAVE_THEN_SS" and r == SWEEP:
            opened = s.has("warrior.whirlwind") and s.cd("warrior.whirlwind") > 0
            return use if opened or s.queue == "warrior.cleave" or age >= 5000 else hold(5000)
        if t in {"S4_HOLD_SS_FOR_S6", "S4_EARLY_SS_DOUBLE_USE"}:
            if r == SWEEP:
                if s.wave_index == 0 and (t == "S4_HOLD_SS_FOR_S6" or age >= 4500):
                    return hold()
                return use if s.melee_count >= 2 else hold()
        return native

    def sweeping_prep(self, state, memory=None):
        if (state.melee_count >= 2 and not state.cd(SS) and not state.ready(SS)
                and self._intent(state, memory, SWEEP)[0] == "USE"):
            return SweepingPrepRequest(state.sweeping_strikes_cost)
        return None

    def propose(self, state: TrackAStateV1, memory, resource: str) -> MacroDecision:
        key = RESOURCE_ACTION_KEYS[resource]
        occurrence = self.cursor[self.encounter, resource]
        now = state.now_ms
        if state is not self._proposal_state:
            self._pending.clear()
            self._proposal_state = state
        self._pending.pop(resource, None)
        mode, until, reason = self._intent(state, memory, resource)
        proposal_id = None
        if mode == "USE":
            if (not self.stock.get(resource, 1) or state.slam_remaining_ms or not state.nearby_count
                    or resource == SWEEP and state.melee_count < 2):
                mode, reason = "DELEGATE", "unavailable"
            elif not state.ready(key) or resource == SWEEP and state.rage < state.sweeping_strikes_cost:
                mode, reason = "DELEGATE", "unavailable"
            else:
                self._serial += 1
                proposal_id = f"{self.encounter}/{resource}/{occurrence}/{self._serial}"
                action = state.action(key)
                self._pending[resource] = (proposal_id, action.action, now, action.cooldown_duration_ms)
        return MacroDecision(mode, resource, occurrence, until, proposal_id, reason)

    def on_accepted(self, proposal_id, action_ref, now_ms, receipt) -> None:
        match = next((r for r, p in self._pending.items() if p[:3] == (proposal_id, action_ref, now_ms)), None)
        if (match is None or receipt is None or receipt.action != action_ref
                or receipt.cooldown_duration_ms <= 0
                or receipt.ready_in_ms != receipt.cooldown_duration_ms
                or self._pending[match][3] not in (0, receipt.cooldown_duration_ms)):
            raise ValueError("macro acceptance requires a matching proposal and native cooldown start")
        self.cursor[self.encounter, match] += 1
        if match in self.stock:
            self.stock[match] -= 1
        # Every competing proposal was made against pre-acceptance state.
        self._pending.clear()


@dataclass(frozen=True)
class MacroV2PolicyTable:
    """Portable fit. Each worker instantiates fresh, unconsumed controllers."""
    base_expert: str = "contra"
    train_seeds: tuple[int, ...] = ()
    selected: dict[str, str] = field(default_factory=dict)
    route_priors: dict[str, tuple[RoutePrior, ...]] = field(default_factory=dict)
    scores: dict = field(default_factory=dict)
    bridge_sha256: str = ""
    config: dict = field(default_factory=dict)
    schema: str = "track_a_macro_policy/v2"
    trigger_min_targets: dict[str, dict[str, int]] = field(
        default_factory=lambda: {k: v.copy() for k, v in ADD_TRIGGERS.items()})

    def __post_init__(self):
        seeds = tuple(map(validate_track_a_seed, self.train_seeds))
        if len(set(seeds)) != len(seeds):
            raise ValueError("duplicate macro training seed")
        if self.config.get("option_policy") is not None:
            from .track_a_option_teacher_v2 import DistilledOptionPolicyV2

            guards = DistilledOptionPolicyV2.from_dict(self.config["option_policy"])
            if not set(guards.train_seeds).issubset(seeds):
                raise ValueError("macro training seeds omit joint option training seeds")
        object.__setattr__(self, "train_seeds", seeds)

    def controller(self, sid, **kwargs):
        template = self.selected.get(sid, NATIVE)
        if template == "M_E":
            raise ValueError("M_E requires the bound expert occurrence queue")
        return MacroControllerV2(template, train_seeds=self.train_seeds,
                                 route_priors=self.route_priors.get(sid, ()),
                                 trigger_min_targets=self.trigger_min_targets.get(template, {}), **kwargs)

    def to_dict(self):
        return json.loads(json.dumps(asdict(self), allow_nan=False))

    @classmethod
    def from_dict(cls, data: Mapping):
        if data.get("schema") != cls.schema:
            raise ValueError("invalid macro policy schema")
        priors = {
            sid: tuple(RoutePrior(**{**row, "uses": tuple(map(tuple, row["uses"]))}) for row in rows)
            for sid, rows in data.get("route_priors", {}).items()
        }
        return cls(**{**data, "train_seeds": tuple(data["train_seeds"]), "route_priors": priors})


def _measure_route(waves, seeds, rollout):
    """Paired wave-local interventions inside complete native route runs.

    For each independent clock family, hold it on every wave and compare
    against releasing it on exactly one wave. This gives identical prefixes
    up to that wave and measures each joint package once. Full-route score
    differences are reserved for the final ranking.
    """
    priors = defaultdict(list)
    for group, resources, delays in (("burst", ROUTE_BURST, (0,)), ("sweep", (SWEEP,), (0, 5000))):
        def trial(seed, name=None, delay=0):
            controller = MacroControllerV2()
            controller._probe = resources, name, delay
            return rollout(seed, controller=controller)

        held = {seed: trial(seed) for seed in seeds}
        for i, wave in enumerate(waves):
            name = wave["encounter_id"]
            kind = BOSS if wave["boss_guid"] else TRASH
            if group == "burst":
                # A coarse training estimate, never a logged future pull.
                spans = [(r["pulls_ms"] + [r["duration_ms"]])[i+1] - r["pulls_ms"][i]
                         for r in held.values()]
                typical = max(1000, round(median(spans) / 1000) * 1000)
                priors[name].append(RoutePrior(name, kind, typical, "", "", "", (), 0, 0))
            typical = priors[name][0].typical_ms
            for delay in delays:
                observations = defaultdict(list)
                for seed in seeds:
                    row = trial(seed, name, delay)
                    start = row["pulls_ms"][i]
                    if row["pulls_ms"][:i+1] != held[seed]["pulls_ms"][:i+1]:
                        raise ValueError("route valuation prefix changed before intervention")
                    end = (row["pulls_ms"] + [row["duration_ms"]])[i+1]
                    activations = sorted((at - start, r) for r in resources
                                         for at in row["activation_ms"].get(r, ()) if start <= at < end)
                    if activations:
                        label = row["wave_damage"][i] - held[seed]["wave_damage"][i]
                        signature = tuple(r for _, r in activations)
                        observations[signature].append((label, [ms for ms, _ in activations]))
                for index, (signature, pairs) in enumerate(sorted(observations.items())):
                    uses = tuple((r, round(median(times[j] for _, times in pairs)))
                                 for j, r in enumerate(signature))
                    priors[name].append(RoutePrior(
                        name, kind, typical, group, f"delay-{delay}", f"{group}-{delay}-{index}",
                        uses, fmean(gain for gain, _ in pairs), len(pairs),
                    ))
    return tuple(p for rows in priors.values() for p in rows)


def _paired_score(rows, native, selection_z=1.28):
    deltas = [r["dps"] - b["dps"] for r, b in zip(rows, native, strict=True)]
    n = len(deltas)
    # Conservative two-sided 95% Student t critical values, rounded up.
    critical = (12.707, 4.303, 3.183, 2.777, 2.571, 2.447, 2.365, 2.307,
                2.263, 2.229, 2.202, 2.179, 2.161, 2.145, 2.132, 2.120)
    mean = fmean(deltas)
    lower = selection_lower = None
    if n >= 2:
        se = stdev(deltas) / math.sqrt(n)
        lower = mean - critical[min(n-2, len(critical)-1)] * se
        selection_lower = lower if selection_z is None else mean - selection_z * se
    return {
        "mean_dps": fmean(r["dps"] for r in rows),
        "mean_delta_dps": mean, "lower95_delta_dps": lower,
        "selection_lower_delta_dps": selection_lower,
        **{f"mean_delta_{key}": fmean(r[key] - b[key] for r, b in zip(rows, native))
           for key in ("total_damage", "duration_ms")},
    }


def fit_macro_v2_policy(bridge_path, scenarios, train_seeds, base_expert, *,
                        eval_seeds=(), margin=0.0, prior_seeds: int = 4,
                        selection_z: float | None = 1.28, options_enabled: bool = False,
                        option_policy=None, factors=None, **config):
    """Rank whole-fight policies against paired Native with the same micro.

    Only route valuation uses the first prior_seeds training seeds. Selection
    always compares all pairs, with a margin in DPS. Set selection_z=None
    for the conservative Student t 95% bound. One pair can never pass.
    """
    seeds = tuple(map(validate_track_a_seed, train_seeds))
    held_out = tuple(map(validate_track_a_seed, eval_seeds))
    if not seeds or len(set(seeds)) != len(seeds) or set(seeds).intersection(held_out):
        raise ValueError("training seeds must be unique and disjoint from evaluation seeds")
    if base_expert not in ("cat", "contra", "hysteresis_switcher"):
        raise ValueError("unknown Track A base expert")
    if not math.isfinite(margin) or margin < 0:
        raise ValueError("margin must be nonnegative and finite")
    if type(prior_seeds) is not int or prior_seeds < 1:
        raise ValueError("prior_seeds must be a positive integer")
    if selection_z is not None and (not math.isfinite(selection_z) or selection_z < 0):
        raise ValueError("selection_z must be nonnegative and finite or None")

    from .track_a_option_teacher_v2 import DistilledOptionPolicyV2
    from .track_a_phase2_control_v1 import Factors
    from .track_a_phase2_environment_v1 import get_scenario
    from .track_a_phase2_runner_v1 import run_lane

    # Earlier callers could pass run_lane's options flag through **config.
    options_enabled = config.pop("options", options_enabled)
    if type(options_enabled) is not bool:
        raise ValueError("options_enabled must be boolean")
    if isinstance(factors, Mapping):
        factors = Factors(**factors)
    if isinstance(option_policy, Mapping):
        option_policy = DistilledOptionPolicyV2.from_dict(option_policy)
    # Even a standalone table depends on the guards used to select it.
    guard_seeds = option_policy.train_seeds if option_policy is not None else ()
    if set(guard_seeds).intersection((*seeds, *held_out)):
        raise ValueError("option training seeds must be disjoint from macro fitting and evaluation")
    fit_config = dict(config, margin=margin, prior_seeds=prior_seeds, selection_z=selection_z,
                      options_enabled=options_enabled or option_policy is not None,
                      factors=asdict(factors) if factors is not None else None)
    if option_policy is not None:
        fit_config["option_policy"] = option_policy.to_dict()

    selected, priors, scores = {}, {}, {}
    for scene in scenarios:
        sid = scene if isinstance(scene, str) else scene["scenario_id"]
        if sid in selected or sid not in CANDIDATES:
            raise ValueError(f"unknown or repeated scenario {sid}")

        references = {}

        def rollout(seed, *, macro="M_O_v2", controller=None):
            receipt, row = run_lane(sid, seed, bridge_path, base=base_expert, macro=macro,
                                    controller=controller, options=options_enabled,
                                    option_policy=option_policy, factors=factors, **config)
            if macro == "Native":
                references[seed] = receipt
            else:
                verify_track_a_capability_parity((references[seed], receipt))
            return row

        native = [rollout(seed, macro="Native") for seed in seeds]
        scores[sid] = {NATIVE: _paired_score(native, native, selection_z)}
        selected[sid] = NATIVE
        if ROUTE in CANDIDATES[sid]:
            priors[sid] = _measure_route(get_scenario(sid)["waves"], seeds[:prior_seeds], rollout)
        for name in ("M_E", *CANDIDATES[sid]):
            if name == "M_E":
                rows = [rollout(seed, macro=name) for seed in seeds]
            else:
                rows = [rollout(seed, controller=MacroControllerV2(
                    name, route_priors=priors.get(sid, ()),
                )) for seed in seeds]
            result = scores[sid][name] = _paired_score(rows, native, selection_z)
            if (result["selection_lower_delta_dps"] is not None
                    and result["selection_lower_delta_dps"] > margin
                    and result["mean_delta_dps"] > scores[sid][selected[sid]]["mean_delta_dps"]):
                selected[sid] = name
    if not selected:
        raise ValueError("no scenarios to fit")
    return MacroV2PolicyTable(base_expert, seeds + guard_seeds, selected, priors, scores,
                              sha256(Path(bridge_path).read_bytes()).hexdigest(), fit_config)
