"""One press at a time, on the stock- and cooldown-filtered native observation."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from itertools import product

from .cat_warrior_evil_policy_v1 import choose_cat_warrior_evil_action
from .track_a_macro_v2 import SweepingPrepRequest
from .track_a_native_capabilities_v1 import ACTION_RESOURCES, RESOURCE_ACTION_KEYS, macro_allowed
from .track_a_option_teacher_v2 import OptionMemory, can_queue
from .track_a_phase1_control_v1 import profile_for, RAGE, SWEEP

WW = "warrior.whirlwind"
CLEAVE = "warrior.cleave"
BATTLE = "warrior.battle_stance"
BERSERKER = "warrior.berserker_stance"
BR = RESOURCE_ACTION_KEYS[RAGE]
SS = RESOURCE_ACTION_KEYS[SWEEP]
QUEUE = {CLEAVE, "warrior.heroic_strike"}
FILLERS = {"warrior.slam", "warrior.hamstring", "warrior.overpower", "warrior.battle_shout"}


@dataclass(frozen=True)
class Factors:
    h1: bool = False
    h3a: bool = False
    h3b: bool = False
    h3b_ww: bool | None = None
    h3b_cleave: bool | None = None
    ww_reserve_window_ms: int = 1500

    def enabled(self, part):
        setting = getattr(self, part.lower())
        return self.h3b if setting is None else setting


def factorial_specs():
    return tuple(Factors(*flags) for flags in product((False, True), repeat=3))


class HysteresisSwitcher:
    """Time in the observed 1T boss state, with safe points for changing experts."""

    def __init__(self, hysteresis_ms=1000):
        if hysteresis_ms < 0:
            raise ValueError("negative hysteresis")
        self.delay = hysteresis_ms
        self.since = self.wave = None
        self.cat = False
        self.pending = None
        self.transitions = 0

    def update(self, state, active_option=False):
        if self.wave != state.wave_index:
            self.wave = state.wave_index
            self.since = None
        if state.melee_count == 1 and state.contra_is_boss:
            if self.since is None:
                self.since = state.now_ms
        else:
            self.since = None
        want_cat = self.since is not None and state.now_ms - self.since >= self.delay
        # Re-evaluate on each press so a stale request cannot outlive its trigger.
        self.pending = None if want_cat == self.cat else ("cat" if want_cat else "contra")
        if self.pending and not (state.slam_remaining_ms or state.queue or active_option):
            self.cat, self.pending = want_cat, None
            self.transitions += 1
        return "cat" if self.cat else "contra"


def _mask(state, resources):
    refs = {a.action for r in resources if (a := state.action(RESOURCE_ACTION_KEYS[r]))}
    if not refs:
        return state
    return replace(state, actions=tuple(a for a in state.actions if a.action not in refs))


class Arbitration:
    """Resolve a fresh proposal per substep. Only the winning receipt can commit it."""

    def __init__(self, base, controller, options, factors, *, press_ms, phase_ms, hysteresis_ms,
                 sweeping_cost=30, diag=None, trace=False):
        self.base, self.controller, self.options = base, controller, options
        self.switcher = HysteresisSwitcher(hysteresis_ms)
        self.cat = profile_for("cat")
        self.memory = OptionMemory()
        self.factors = factors or Factors()
        # Cell 000 must keep the same native priority and M_E Bloodrage bridge.
        f = self.factors
        self.reference_base = controller is None and not diag and not (
            f.h1 or f.h3a or f.h3b or f.h3b_ww or f.h3b_cleave)
        self.press_ms, self.phase_ms = press_ms, phase_ms
        self.prep = SweepingPrepRequest(sweeping_cost=sweeping_cost)
        self.diag = diag or {}
        self.has_next = False
        self.telemetry = {k: dict.fromkeys(("eligible", "changed", "accepted", "waits_acknowledged",
                                           "accepted_native_submissions"), 0)
                          for k in ("H1", "H3a", "H3b_ww", "H3b_cleave")}
        self.modes = Counter()
        self.log = [] if trace else None
        self.seen = set()
        self.now = None
        self.substep = 0

    def _intervene(self, name, before, after):
        counts = self.telemetry[name]
        counts["eligible"] += 1
        if before != after:
            counts["changed"] += 1
            self.interventions[name] = after
        return after

    def _factors(self, s, choice, fallback, prep, allowed_br):
        if s.slam_remaining_ms or s.melee_count < 2:
            return choice
        f = self.factors
        if (f.h1 and prep and allowed_br and s.stance == "battle"
                and s.rage < s.sweeping_strikes_cost and s.ready(BR)
                and self.prep.action(s, bloodrage=True) == BR):
            choice = self._intervene("H1", choice, BR)
        if f.h3a and choice == BATTLE and s.stance == "berserker" and s.rage > 45:
            choice = self._intervene("H3a", choice, fallback())
        window = f.ww_reserve_window_ms
        if f.enabled("H3b_ww") and choice in FILLERS | QUEUE | {BATTLE, None, WW}:
            if s.ready(WW):
                choice = self._intervene("H3b_ww", choice, WW)
            elif s.cd(WW) <= window and choice in FILLERS and s.rage < s.whirlwind_cost + 15:
                choice = self._intervene("H3b_ww", choice, None)
            elif (s.cd(WW) <= window and choice in QUEUE and not f.enabled("H3b_cleave")
                  and not can_queue(s, choice, window)):
                choice = self._intervene("H3b_ww", choice, None)
        if f.enabled("H3b_cleave"):
            affordable = can_queue(s, CLEAVE, window)
            if s.queue == CLEAVE and s.queue_active and not affordable and choice != WW:
                choice = self._intervene("H3b_cleave", choice, "cancel_queue")
            elif not s.queue and s.ready(CLEAVE) and choice in QUEUE | FILLERS | {None}:
                alternative = CLEAVE if affordable else (None if choice in QUEUE else choice)
                choice = self._intervene("H3b_cleave", choice, alternative)
        return choice

    def _legacy(self, session, s, ready):
        # In the factorial the original proposal/receipt rules still own
        # M_E and M_O v1. Their forced preparation is an independent switch.
        uses, prep = {}, None
        for r, gate in session._macro.items():
            if not macro_allowed(session._binding, session._permissions, r, s):
                continue
            if self.diag.get("delay_bypass") is False and (
                    s.wave_age_ms < gate.plan.nominated.get((gate.encounter, r), 0)):
                continue
            if r in ready and gate(s):
                uses[r] = gate
            elif r == SWEEP and not s.cd(SS) and gate.prepare_sweeping(s):
                prep = self.prep
        return uses, set(session._macro) - uses.keys(), prep

    def _v2(self, session, s, ready):
        uses, held = {}, set()
        for r in self.controller.priority:
            if r not in session._macro:
                continue
            decision = self.controller.propose(s, self.memory, r)
            self.modes[r, decision.mode] += 1
            if decision.mode == "HOLD":
                held.add(r)
            elif decision.mode == "USE":
                if (r not in ready or not decision.proposal_id
                        or not macro_allowed(session._binding, session._permissions, r, s)):
                    raise ValueError(f"unauthorized USE for {r}")
                uses[r] = decision.proposal_id
            elif decision.mode != "DELEGATE":
                raise ValueError("unknown macro decision")
            if self.log is not None and decision.mode != "DELEGATE":
                self.log.append((s.now_ms, self.substep, r, decision.mode, decision.proposal_id,
                                 decision.reason))
        return uses, held, None

    def decide(self, session, s, ready):
        if self.now != s.now_ms:
            self.now, self.substep = s.now_ms, 0
            self.seen.clear()
        self.interventions = {}
        self.pending = None
        session.idle_reason = None
        self.memory.update(s, s.wave_index)
        chooser, profile = session.policy, session._binding.profile
        if self.base == "hysteresis_switcher" and self.switcher.update(
                s, self.options and self.options.active) == "cat":
            profile = self.cat
            chooser = lambda state: choose_cat_warrior_evil_action(state, self.cat)

        denied = {r for r, allowed in session._permissions.items() if not allowed}
        if s.physical_retarget:
            choice, uses, eligible, held = s.physical_retarget, {}, set(), set(session._macro)
        elif self.reference_base:
            eligible = set()
            choice = session.base_decision(s, ready, chooser, profile, eligible)
            resource = ACTION_RESOURCES.get(choice)
            uses = {resource: session._macro[resource]} if resource in session._macro else {}
            held = set(session._macro) - uses.keys()
        else:
            choice, uses, eligible, held = self._controlled(session, s, ready, profile, chooser, denied)
        blocked = held | denied
        original = choice
        if self.options:
            def reconsider(excluded):
                # Reuse this substep's approvals without advancing a macro
                # cursor or revealing any held action to the expert.
                for resource in uses:
                    if resource not in excluded:
                        return RESOURCE_ACTION_KEYS[resource]
                return chooser(_mask(s, blocked.union(excluded)))

            choice = self.options.decide(
                s, choice, wave=s.wave_index, has_next_wave=self.has_next,
                press=(s.now_ms - self.phase_ms) // self.press_ms + 1, substep=self.substep,
                accepted=session.accepted, results=session.results, blocked=blocked, seen=self.seen,
                reconsider=reconsider)
        self.substep += 1
        if choice in self.seen or (choice in QUEUE and "cancel_queue" in self.seen):
            choice = None
        resource = ACTION_RESOURCES.get(choice)
        if resource:
            if resource in blocked or resource not in ready:
                raise ValueError(f"illegal or held activation {choice}")
            if resource in uses:
                self.pending = uses[resource]
            elif resource not in eligible and resource not in (RAGE, SWEEP):
                raise ValueError(f"ineligible micro activation {choice}")
            eligible.add(resource)
        session._eligible.update(eligible)
        if choice is None:
            if self.interventions or original or (self.options and self.options.active):
                session.idle_reason = "active_hold"
            elif held and ACTION_RESOURCES.get(chooser(s)) in held:
                session.idle_reason = "macro_blocked"
            self._count_acceptance(None)
        return choice

    def _controlled(self, session, s, ready, profile, chooser, denied):
        if self.controller:
            uses, held, prep = self._v2(session, s, ready)
        else:
            uses, held, prep = self._legacy(session, s, ready)
        blocked = held | denied
        # The original expert sees all DELEGATE resources in its native order.
        masked = _mask(s, held | uses.keys())
        eligible = (profile.eligible_resources(masked) & ready) - blocked
        eligible.update(uses)
        macro_choice = next((RESOURCE_ACTION_KEYS[r] for r in uses), None)
        choice = macro_choice
        if prep and self.diag.get("ss_prep", True):
            stance = prep.action(s, bloodrage=False)
            path = (s.rage >= s.sweeping_strikes_cost and s.sweeping_strikes_cost <= 25
                    or RAGE not in blocked and s.ready(BR)
                    or not s.queue and s.mh_swing_remaining_ms <= 3000)
            if stance == BATTLE and (path or self.diag.get("ss_prep")):
                choice = stance
            elif self.diag.get("ss_prep") and not stance and SWEEP not in uses:
                # The diagnostic's forced-prep arm reproduces the v1 stall.
                session.idle_reason = "macro_blocked"
                return None, uses, eligible, held
            elif choice is None:
                # Preserve native BR and unrelated actions. If the expert
                # would pool, retry without SS, avoiding a premature reversal
                # only for the short interval before a visible rage source.
                choice = chooser(masked)
                if choice in (None, BATTLE, BERSERKER):
                    masked = _mask(masked, {SWEEP})
                    if path and s.stance == "battle":
                        masked = replace(masked, actions=tuple(
                            a for a in masked.actions if a != s.action(BERSERKER)))
                    choice = chooser(masked)
        if choice is None:
            choice = chooser(masked)
        if self.controller:
            if held or uses:
                choice = self.controller.stance_action(s) or choice
            # A separate prep request may fill an idle substep only. It never
            # changes the proposal mode or the expert's priority under DELEGATE.
            if choice is None and SWEEP not in blocked and SWEEP in session._macro:
                prep = self.controller.sweeping_prep(s, self.memory)
                if prep:
                    choice = prep.action(s, bloodrage=RAGE not in blocked)
        if "stance_first" in self.diag and s.stance != "berserker" and not s.slam_remaining_ms:
            # DW is a GCD. A locked DW cannot delay the opening switch.
            opener = BERSERKER if self.diag["stance_first"] or "death_wish" not in uses else "warrior.death_wish"
            if not self.diag["rage_after"]:
                opener = next((RESOURCE_ACTION_KEYS[k] for k in (RAGE, "mighty_rage_potion")
                               if k in uses), opener)
            if s.ready(opener):
                choice = opener
        if self.diag.get("rage_after") and choice in (BR, "item.mighty_rage_potion") and (
                s.stance != "berserker" or s.rage > (75 if choice == BR else 40)):
            choice = chooser(_mask(masked, {RAGE, "mighty_rage_potion"}))
        # H1 changes only dedicated SS preparation, never a macro HOLD on BR.
        wants_prep = prep or (SWEEP not in blocked and s.cd(SS) == 0 and SS not in s.buffs)
        choice = self._factors(s, choice, lambda: macro_choice or chooser(_mask(masked, {SWEEP})),
                               wants_prep, RAGE not in blocked)
        return choice, uses, eligible, held

    def _count_acceptance(self, key):
        for name, elected in self.interventions.items():
            if elected == key:
                if key is None:
                    self.telemetry[name]["waits_acknowledged"] += 1
                else:
                    self.telemetry[name]["accepted_native_submissions"] += 1
                    self.telemetry[name]["accepted"] += 1

    def on_accepted(self, action, bridge):
        self.seen.add(action.key)
        self._count_acceptance(action.key)
        if self.options:
            self.options.on_accepted(action.key)
        if self.pending is None:
            return
        receipt = next((a for a in bridge.actions() if a.action == action.action), None)
        if (receipt is None or receipt.cooldown_duration_ms <= 0
                or receipt.ready_in_ms != receipt.cooldown_duration_ms):
            raise ValueError("macro acceptance lacks a native cooldown start")
        if self.controller:
            self.controller.on_accepted(self.pending, action.action, action.time_ms, receipt)
        else:
            self.pending.on_action_accepted(action.action, action.time_ms, receipt)
        self.pending = None
