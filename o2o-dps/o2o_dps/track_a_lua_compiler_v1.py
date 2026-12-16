"""Freeze a causal Track A card and emit a standalone Lua 5.0 controller.

Run python -m o2o_dps.track_a_lua_compiler_v1 [input.json] [output.lua].
Snapshots use the addon field names. Cooldowns, GCD and swing remainder are
seconds, *Ms are milliseconds. actionReady is a native-key legality map.
permissions accepts resource/key vetoes and an optional declaredRoute table
with hasNextWave and routeMode ("save_long_for_boss" enables the declared arm).
No call mutates its arguments. Adopt nextMemory on submission or an option wait.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from types import SimpleNamespace

from .cat_warrior_evil_policy_v1 import choose_cat_warrior_evil_action
from .track_a_macro_v2 import LONG, NATIVE, ROUTE_BURST, UNIVERSAL_TRACK_A_V2, MacroControllerV2
from .track_a_native_capabilities_v1 import (
    ACTION_RESOURCES, NATIVE_ACTION_LANES, RESOURCE_ACTION_KEYS, effective_sweeping_cost,
)
from .track_a_phase1_control_v1 import profile_for
from .trinket_cooldowns_v1 import TRINKET_CLOCKS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POLICY = ROOT / "policies" / "track_a_phase3_v1.json"
SCHEMA = "track_a_compiled_policy/v1"
WW, SS, BR = "warrior.whirlwind", "warrior.sweeping_strikes", "warrior.bloodrage"
SLAM, EXECUTE, HAM = "warrior.slam", "warrior.execute", "warrior.hamstring"
BATTLE, BERSERKER = "warrior.battle_stance", "warrior.berserker_stance"
CLEAVE, HS = "warrior.cleave", "warrior.heroic_strike"
QUEUES = {CLEAVE: "CLEAVE", HS: "HEROIC_STRIKE", "cancel_queue": "KEEP"}
STANCES = {BATTLE: 2457, BERSERKER: 2458}
BUFFS = {SS: "sweepingActive", "warrior.battle_shout": "battleShoutActive"}
MELEE = (SLAM, EXECUTE, HAM, CLEAVE, HS, "warrior.overpower", "warrior.sunder", "warrior.sunder_armor")
CLOCKS = {WW: "whirlwindCooldown", SS: "sweepingStrikesCooldown", BR: "bloodrageCooldown",
          "warrior.berserker_rage": "berserkerRageCooldown",
          "warrior.death_wish": "deathWishCooldown", "warrior.recklessness": "recklessnessCooldown"}
REQUIRED = ("rage", "stance", "gcd", "targetPercentHealth", "queuedSwing",
            "slamRemainingMs", "whirlwindCooldown")
FEATURES = {"rage", "melee_count", "target_hp_pct", "target_max_hp", "is_boss",
            "berserker", "ww_cd_ms", "gcd_remaining_ms", "wave_age_ms", "queued",
            "base_slam", "base_queue", "base_wait", "base_major", "flurry", "mh_swing_remaining_ms"}
FLAGS = ("allow_1t_precast", "allow_o4", "o3_ww_first_tiebreak", "s5_opener_stance_first")
OPTIONS = {"O1", "O2", "O3", "O3_WW_FIRST", "O4", "O5", "WAIT"}
MACRO_WINDOWS_MS = {"battle_opener": 1500, "late_trash": 5000, "boss_pack": 5000, "s5_opener": 10000}
# Native pack burst can nominate Sweeping even during a late trash reservation.
PACK_BURST = frozenset((*ROUTE_BURST, "sweeping_strikes")) - {"recklessness"}


def freeze_policy(spec: dict) -> dict:
    """Validate the closed rule vocabulary and hash the normalized JSON payload."""
    p = deepcopy(spec)
    if p.get("schema") != SCHEMA or p.get("base_expert") != "cat":
        raise ValueError("expected track_a_compiled_policy/v1 with Cat base")
    if not re.fullmatch("[a-z][a-z0-9_]*", p.get("policy_id", "")):
        raise ValueError("invalid policy_id")
    if set(p) - {"schema", "policy_id", "policy_hash", "base_expert", "sweeping_cost_default",
                 "macro_template", "declared_route_template", "macro_windows_ms",
                 "macro_rules", "option_rules", "macro_stock", *FLAGS}:
        raise ValueError("unknown policy input")
    if p.setdefault("macro_template", NATIVE) not in (NATIVE, UNIVERSAL_TRACK_A_V2):
        raise ValueError("invalid macro template")
    if p.setdefault("declared_route_template", NATIVE) not in (NATIVE, "SAVE_LONG_FOR_BOSS"):
        raise ValueError("invalid declared route template")
    windows = p.setdefault("macro_windows_ms", MACRO_WINDOWS_MS.copy())
    if (not isinstance(windows, dict) or windows.keys() != MACRO_WINDOWS_MS.keys()
            or any(type(ms) is not int or ms < 0 for ms in windows.values())):
        raise ValueError("invalid macro windows")
    for k in FLAGS:
        if type(p.setdefault(k, False)) is not bool:
            raise ValueError(k)
    p["sweeping_cost_default"] = effective_sweeping_cost(
        {"sweeping_rage_cost": p.get("sweeping_cost_default", 30)})
    for group in ("macro_rules", "option_rules"):
        if not isinstance(p.setdefault(group, []), list) or not all(isinstance(r, dict) for r in p[group]):
            raise ValueError(group)
    for r in p["macro_rules"]:
        if (set(r) - {"resource", "mode", "delay_ms", "expires_ms", "occurrence", "trigger_min_targets", "route"}
                or r.get("resource") not in RESOURCE_ACTION_KEYS
                or r.get("mode") not in ("USE", "HOLD", "DELEGATE")):
            raise ValueError("invalid macro rule")
        if "route" in r and not re.fullmatch("[A-Za-z0-9_-]+", r["route"]):
            raise ValueError("invalid declared route")
        for key in ("delay_ms", "expires_ms", "occurrence", "trigger_min_targets"):
            if key in r and (type(r[key]) is not int or r[key] < 0):
                raise ValueError(key)
    for rule in p["option_rules"]:
        if set(rule) - {"option_id", "predicates"} or rule.get("option_id") not in OPTIONS:
            raise ValueError("invalid option")
        for key, op, value in rule.setdefault("predicates", []):
            if (key not in FEATURES or op not in ("<=", ">=")
                    or type(value) not in (float, int) or not math.isfinite(value)):
                raise ValueError("unobservable or invalid option predicate")
    for resource, n in p.setdefault("macro_stock", {}).items():
        if resource not in RESOURCE_ACTION_KEYS or type(n) is not int or n < 0:
            raise ValueError("invalid macro stock")
    expected = p.pop("policy_hash", None)
    digest = sha256(json.dumps(p, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if expected is not None and expected != digest:
        raise ValueError("policy_hash does not match normalized policy")
    p["policy_hash"] = digest
    return p


def _lua(value, depth=0):
    if isinstance(value, (dict, list, tuple)):
        pad = "    " * depth
        items = ([f"[{_lua(k)}] = {_lua(v, depth + 1)}" for k, v in sorted(value.items())]
                 if isinstance(value, dict) else [_lua(v, depth + 1) for v in value])
        if not items:
            return "{}"
        return "{\n" + "".join(f"{pad}    {v},\n" for v in items) + pad + "}"
    return "nil" if value is None else json.dumps(value, allow_nan=False, ensure_ascii=False)


def compile_policy(spec: dict) -> str:
    policy = freeze_policy(spec)
    actions = set(ACTION_RESOURCES) | {WW, HS, CLEAVE, BATTLE, BERSERKER, HAM, SLAM, EXECUTE,
                                      "warrior.overpower", "warrior.battle_shout"}
    lanes = {k: NATIVE_ACTION_LANES.get(k, "off_gcd") for k in actions}
    lanes.update(cancel_queue="off_gcd", stop_cast="control")
    tables = dict(policy=policy, channels=lanes, resources=ACTION_RESOURCES,
                  actionKeys=RESOURCE_ACTION_KEYS, clocks=CLOCKS, queues=QUEUES,
                  buffs=BUFFS, melee=dict.fromkeys(MELEE, True),
                  stances=STANCES, required=REQUIRED, longResources=dict.fromkeys(LONG, True),
                  macroPriority=MacroControllerV2.priority, packBurst=dict.fromkeys(PACK_BURST, True),
                  routeBurst=dict.fromkeys(ROUTE_BURST, True),
                  trinkets={str(i): t.shared_lock_ms for i, t in TRINKET_CLOCKS.items()})
    body = Path(__file__).with_name("track_a_policy_v1.lua").read_text(encoding="utf-8")
    return ("-- Generated by o2o_dps.track_a_lua_compiler_v1. Edit the JSON or controller source.\n"
            + "".join(f"local {k} = {_lua(v)}\n" for k, v in tables.items()) + body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", default=DEFAULT_POLICY)
    parser.add_argument("output", type=Path, nargs="?", default=ROOT.parent / "addon" / "GeneratedTrackAPolicyV1.lua")
    args = parser.parse_args()
    args.output.write_text(compile_policy(json.loads(args.input.read_text(encoding="utf-8"))),
                           encoding="utf-8", newline="\n")


_CAT_PROFILE = profile_for("cat")


def _allowed(grants, key):
    return grants.get(key) is not False


def _target(key):
    return isinstance(key, str) and re.fullmatch("target:[a-zA-Z0-9]+", key) is not None


def _target_age(s):
    # Legacy snapshots carried a single clock. Once the separate field is
    # present an unknown target age must never inherit the encounter's age.
    key = "targetCombatAgeMs" if "targetCombatAgeMsKnown" in s or "targetCombatAgeMs" in s else "combatAgeMs"
    return s[key] if s.get(key + "Known") is True else -1


def _cat(s, ready, cost, blocked, grants=None) -> str | None:
    """Adapt the observed units to the pinned chooser, sharing the legal action filter."""
    if s.get("physicalRetargetKnown") is True and s.get("physicalRetarget"):
        return s["physicalRetarget"]
    close = s.get("targetMeleeRangeKnown") is True and s.get("targetMeleeRange") is True
    single = s["meleeCountLower"] == s.get("meleeCountUpper") == 1
    # The adapter already checks equipped identities and shared cooldowns.
    # Resolve those slots before burst without fabricating native item IDs.
    if s.get("inCombat") and close and not s["slamRemainingMs"] and _target_age(s) > 3000:
        for key in ("trinket.13", "trinket.14"):
            if ready(key):
                return key

    def eligible(key):
        if key == "warrior.heroic_strike" and not single:
            return False
        if key == "warrior.battle_shout" and not (
                s.get("battleShoutActiveKnown") is True and s.get("battleShoutActive") is False):
            return False
        if key in ("warrior.hamstring", "warrior.slam") and s.get("flurryActiveKnown") is not True:
            return False
        if key == "warrior.slam" and s.get("mainHandSwingRemainingKnown") is not True:
            return False
        return ready(key)

    def cooldown_ms(key):
        if key == "warrior.whirlwind":
            return s["whirlwindCooldown"] * 1000
        if (key == "warrior.sweeping_strikes" and not blocked("sweeping_strikes")
                and s.get("sweepingStrikesCooldownKnown") is True
                and s.get("sweepingActiveKnown") is True and s.get("sweepingActive") is False):
            return s["sweepingStrikesCooldown"] * 1000
        return float("inf")

    # Only observed swings authorize Slam. Missing swing time cannot displace WW.
    remaining = (s["mainHandSwingRemaining"] * 1000
                 if s.get("mainHandSwingRemainingKnown") is True else -1)
    flurry = s.get("flurryActiveKnown") is True and s.get("flurryActive") is True
    observation = SimpleNamespace(
        physical_retarget=None, ready=eligible, cd=cooldown_ms, equipped={},
        nearby_count=s["meleeCountLower"], distance_yards=5 if close else float("inf"),
        combat_age_ms=_target_age(s),
        in_combat=s.get("inCombat"), rage=s["rage"], target_hp_pct=s["targetPercentHealth"],
        cat_is_boss=s.get("targetIsCatBossLike") is not False,
        stance={2457: "battle", 2458: "berserker"}.get(s["stance"], "defensive"),
        mh_swing_remaining_ms=remaining, slam_remaining_ms=s["slamRemainingMs"],
        buffs={"warrior.flurry"} if flurry else set(),
        queue={"CLEAVE": "warrior.cleave", "HEROIC_STRIKE": "warrior.heroic_strike"}.get(s["queuedSwing"]),
        queue_active=s.get("queueActive") is not False, sweeping_strikes_cost=cost,
        dreadnaught_piece_count=s.get("dreadnaughtPieceCount", 0),
        whirlwind_cost=s.get("whirlwindCost", 25), execute_cost=s.get("executeCost", 13),
        heroic_strike_cost=s.get("heroicStrikeCost", 12), cleave_cost=s.get("cleaveCost", 20),
    )
    choice = choose_cat_warrior_evil_action(observation, _CAT_PROFILE)
    # The native chooser returns controls directly, without calling ready.
    return choice if _allowed(grants or {}, choice) else None


def _channel(key):
    if not key:
        return False
    if key.startswith("target:"):
        return "target"
    return "control" if key == "stop_cast" else NATIVE_ACTION_LANES.get(key, "off_gcd")


def _known(s, key, after_ms=None):
    if s.get("nowMsKnown") is False or s.get(key + "Known") is not True or s.get(key) is None:
        return False
    if key == "targetMaxHealth" and (s[key] <= 100 or s.get("targetHealthUnits") == "percent"
                                     or s.get("targetMaxHealthEstimated")):
        return False
    meta = s.get("fieldMeta", {}).get(key)
    if meta is not None and meta.get("known") is not True:
        return False
    # Standalone observations are sampled at nowMs. Never replace a cached
    # field's own timestamp with the clock of the press reading it.
    source = s if meta is None else meta
    stamp = source.get("observedAtMs")
    if stamp is None and type(source.get("observedAt")) in (int, float):
        stamp = math.floor(source["observedAt"] * 1000 + 0.5)
    if stamp is None and meta is None and s.get("observedAt") is None:
        stamp = s["nowMs"]
    return (type(stamp) in (int, float) and 0 <= s["nowMs"] - stamp <= 500
            and (after_ms is None or stamp > after_ms))


def _seen(m, action):
    seen = m["seenActions"]
    return action in seen or (action in QUEUES and any(key in seen for key in QUEUES))


def _wave_age(s):
    for key in ("waveAgeMs", "encounterAgeMs", "combatAgeMs"):
        if _known(s, key) and s[key] >= 0:
            return s[key]
    return None


def _exit(m, now, finished_slam=False):
    m.update(activeOption=False, optionPhase="", lastExitMs=now, optionDeadlineMs=0, optionEnteredMs=0,
             finishedSlam=finished_slam)


def _advance_option(m, variant, phase, at_ms, deadline):
    if phase == "exit":
        _exit(m, at_ms)
    else:
        if not m["activeOption"]:
            m.update(optionEnteredMs=at_ms, optionDeadlineMs=deadline)
        m.update(activeOption=variant, optionPhase=phase)


class TrackAStatefulControllerV1:
    """Python oracle. The decision boundary is one substep, including a no-op."""

    def __init__(self, spec=None):
        self.policy = freeze_policy(json.loads(DEFAULT_POLICY.read_text()) if spec is None else spec)

    def NewMemory(self):
        return dict(macroCursor={}, macroStock=self.policy["macro_stock"].copy(),
                    activeOption=False, optionEnteredMs=0, optionDeadlineMs=0, optionPhase="",
                    lastExitMs=-1, finishedSlam=False, pendingProposal=False, waveId=False, waveStartMs=0,
                    encounterEpoch=False, waveClockKnown=False, openerDone=False,
                    hasNextWave=False, serial=0, targetEpoch=False, equipmentEpoch=False,
                    trinketLockUntilMs=0, pressId=False, seenActions={})

    def Commit(self, memory, proposalId, receipt):
        m = deepcopy(memory)
        p = m["pendingProposal"]
        if (not p or not receipt or p["proposalId"] != proposalId or receipt.get("proposalId", proposalId) != proposalId
                or receipt.get("action", p["action"]) != p["action"]):
            return m
        if receipt.get("accepted") is False:
            m["pendingProposal"] = False
            return m
        if receipt.get("accepted") is not True:
            return m
        m["pendingProposal"] = False
        if _seen(m, p["action"]):
            return m
        m["seenActions"][p["action"]] = True
        if p["action"] == BERSERKER:
            m["openerDone"] = True
        r = p["resource"]
        if r:
            m["macroCursor"][r] = m["macroCursor"].get(r, 0) + 1
            if r in m["macroStock"]:
                m["macroStock"][r] -= 1
        if p["lockMs"]:
            m["trinketLockUntilMs"] = p["submittedAtMs"] + p["lockMs"]
        if p["variant"]:
            _advance_option(m, p["variant"], p["phase"], p["atMs"], p["deadline"])
        return m

    def Reconcile(self, memory, observation):
        m, s = deepcopy(memory), observation
        now = s["nowMs"]
        wave = next((s[k] for k in ("waveId", "waveIndex", "checkpointPullId") if s.get(k) is not None), 1)
        encounter = s.get("encounterEpoch", m["encounterEpoch"])
        equipment_changed = m["equipmentEpoch"] is not False and s.get(
            "equipmentEpoch", m["equipmentEpoch"]) != m["equipmentEpoch"]
        changed = equipment_changed or (m["targetEpoch"] is not False
                                        and s.get("targetEpoch", m["targetEpoch"]) != m["targetEpoch"])
        age = _wave_age(s)
        if m["waveId"] is False or wave != m["waveId"] or encounter != m["encounterEpoch"]:
            changed = m["waveId"] is not False or changed
            _exit(m, -1)
            m.update(waveId=wave, encounterEpoch=encounter, waveStartMs=now, waveClockKnown=False,
                     openerDone=False, macroCursor={}, hasNextWave=False)
        if age is not None and (not m["waveClockKnown"] or now - age < m["waveStartMs"]):
            m.update(waveStartMs=now-age, waveClockKnown=True)
        if m["waveClockKnown"] and (now - m["waveStartMs"] >= self.policy["macro_windows_ms"]["s5_opener"]
                                   or s.get("inCombat") and _known(s, "stance") and s["stance"] == 2458):
            m["openerDone"] = True
        for k in ("targetEpoch", "equipmentEpoch"):
            m[k] = s.get(k, m[k])
        # A target change invalidates outstanding cast evidence. Already
        # committed queue, stance and Slam options recheck the new observation.
        if m["activeOption"] and (equipment_changed or changed and (m["pendingProposal"] or m["activeOption"] == "O4")):
            _exit(m, now)
        # Invalidate unrelated observations first. The timeout is only
        # for submissions without a matching receipt or fresh evidence.
        if m["pendingProposal"]:
            if changed or now < m["pendingProposal"]["submittedAtMs"]:
                m["pendingProposal"] = False
            elif s.get("receipt"):
                m = self.Commit(m, s["receipt"].get("proposalId"), s["receipt"])
        p = m["pendingProposal"]
        if p:
            action = p["action"]
            submitted = p["submittedAtMs"]
            advanced = (p["slamGeneration"] is not False
                        and s.get("slamEventGeneration", -1) > p["slamGeneration"])
            # A newer cast event can occur within the same millisecond.
            after_cast = submitted - 1 if advanced else submitted
            slam_event = (action == SLAM and _known(s, "slamCastState", after_cast)
                          and (p["slamGeneration"] is False or advanced))
            if ((action in STANCES and _known(s, "stance", submitted) and s["stance"] == STANCES[action])
                  or (action in QUEUES and _known(s, "queuedSwing", submitted) and s["queuedSwing"] == QUEUES[action])
                  or (slam_event and s.get("slamCastState") in ("started", "delayed", "completed"))
                  or (action == "stop_cast" and s.get("slamCastState") in ("canceled", "idle")
                      and s.get("slamRemainingMs") == 0
                      and _known(s, "slamCastState", after_cast)
                      and _known(s, "slamRemainingMs", after_cast))
                  or (action in BUFFS and _known(s, BUFFS[action], submitted) and s[BUFFS[action]] is True)
                  or (action in CLOCKS and _known(s, CLOCKS[action], submitted) and s[CLOCKS[action]] > 1.5)):
                m = self.Commit(m, p["proposalId"], {"accepted": True})
            elif slam_event and s.get("slamCastState") in ("failed", "canceled"):
                m["pendingProposal"] = False
            elif now - submitted >= 1500:
                m["pendingProposal"] = False
        # Keep the one immediate Phase 2 re-entry across an explicit Reconcile.
        if m["activeOption"] == "O2" and _known(s, "slamRemainingMs"):
            if s["slamRemainingMs"] == 0:
                _exit(m, now, finished_slam=True)
        elif m["activeOption"] and now > m["optionDeadlineMs"] + 1500:
            _exit(m, now)
        return m

    def Resolve(self, snapshot, memory, permissions=None):
        s, grants = dict(snapshot), permissions or {}
        now = s.get("nowMs")
        mask = {}
        d = dict(outcome="DELEGATE", proposalId=False, action=False, channel=False, macroMode="DELEGATE",
                 optionVariant=False, resourceMask=mask, delegateReason=False, baseAction=False)
        if now is None or s.get("nowMsKnown") is False or s.get("track", "track_a") != "track_a":
            return dict(d, delegateReason="missing_clock_or_track", nextMemory=deepcopy(memory))
        m = self.Reconcile(memory, s)
        d["nextMemory"] = m
        if m["pendingProposal"]:
            return dict(d, outcome="PENDING", proposalId=m["pendingProposal"]["proposalId"])
        # Phase 2 replay groups substeps by time when no external ID exists.
        press = next((s[k] for k in ("pressId", "decisionId")
                      if s.get(k) is not None and s[k] is not False), now)
        if m["pressId"] is False or press != m["pressId"]:
            m.update(pressId=press, seenActions={})
        route = grants.get("declaredRoute") or {}
        m["hasNextWave"] = route.get("hasNextWave", grants.get("hasNextWave")) is True
        for key in REQUIRED:
            if not _known(s, key):
                return dict(d, delegateReason="unknown_" + key)
        for key in ("meleeCountLower", "sweepingCost", "inCombat", "slamCastState"):
            if key + "Known" in s and not _known(s, key):
                return dict(d, delegateReason="unknown_" + key)
        if "meleeCountUpperKnown" in s and not _known(s, "meleeCountUpper"):
            s.pop("meleeCountUpper", None)
        if not _known(s, "targetIsCatBossLike"):
            s.pop("targetIsCatBossLike", None)
        n = s.get("meleeCountLower", 0)
        single = n == 1 and s.get("meleeCountUpper") == 1
        if (s.get("targetExists") is not True or s.get("targetCanAttack") is not True
                or s.get("targetIsDead") is not False or s["queuedSwing"] not in QUEUES.values()
                or not (single or n >= 2) or s.get("meleeCountUpper", n) < n
                or s.get("slamCastState") in ("pending", "unknown")):
            return dict(d, delegateReason="uncertain_target_or_cast")
        for key in ("sweepingActive", "battleShoutActive", "flurryActive", "combatAgeMs",
                    "sweepingStrikesCooldown", "targetMeleeRange", "mainHandSwingRemaining", "physicalRetarget"):
            s[key + "Known"] = _known(s, key)
        if "targetCombatAgeMs" in s or "targetCombatAgeMsKnown" in s:
            s["targetCombatAgeMsKnown"] = _known(s, "targetCombatAgeMs")
        if s["physicalRetargetKnown"] and not _target(s["physicalRetarget"]):
            return dict(d, delegateReason="invalid_target")
        if s.get("targetPhysicalImmune") and not s["physicalRetargetKnown"]:
            return dict(d, delegateReason="physical_immunity")
        cost = s.get("sweepingCost", self.policy["sweeping_cost_default"])
        if cost not in (0, 20, 30) or s.get("sweepingCostKnown") is False:
            return dict(d, delegateReason="unknown_sweepingCost")
        cost = cost or 30
        rage, stance, hp = s["rage"], s["stance"], s["targetPercentHealth"]
        ww_cost = s.get("whirlwindCost", 25)
        ready_map = s.get("actionReady", {})
        lock = max(m["trinketLockUntilMs"], s.get("trinketLockUntilMs", 0))
        locks = {}
        for key in ("trinket.13", "trinket.14"):
            clock = TRINKET_CLOCKS.get(s.get("equipped", {}).get(key[-2:]))
            if clock:
                locks[key] = clock.shared_lock_ms

        def blocked(r):
            return (r in mask or grants.get(r) is False or grants.get(RESOURCE_ACTION_KEYS[r]) is False
                    or m["macroStock"].get(r, 1) <= 0)

        def ready(key):
            r = ACTION_RESOURCES.get(key)
            if (r and blocked(r)) or not _allowed(grants, key) or ready_map.get(key) is False:
                return False
            if key in MELEE and not (s["targetMeleeRangeKnown"] and s["targetMeleeRange"] is True):
                return False
            if _channel(key) == "gcd" and s["gcd"] > 0:
                return False
            if key in CLOCKS:
                if not _known(s, CLOCKS[key]) or s[CLOCKS[key]] != 0:
                    return False
            elif ready_map.get(key) is not True:
                return False
            if key.startswith("trinket."):
                return key in locks and (not locks[key] or now >= lock)
            if key == SS:
                return (n >= 1 and stance == 2457 and rage >= cost and s["sweepingActiveKnown"]
                        and not s["sweepingActive"])
            if key == WW:
                return n >= 1 and stance == 2458 and rage >= ww_cost
            if key == "warrior.death_wish":
                return rage >= 10 or s.get("dreadnaughtPieceCount", 0) >= 2
            if key in ("warrior.recklessness", "warrior.berserker_rage"):
                return stance == 2458
            if key in STANCES:
                return stance != STANCES[key]
            if key in (HS, CLEAVE):
                return s["queuedSwing"] == "KEEP" and rage >= (s.get("cleaveCost", 20) if key == CLEAVE
                                                               else s.get("heroicStrikeCost", 12))
            if key == SLAM:
                return rage >= 15
            return key != EXECUTE or (hp <= 20 and rage >= s.get("executeCost", 13))

        base = _cat(s, ready, cost, blocked, grants)
        d["baseAction"] = base or False

        def finish(action, variant=False, phase="exit", deadline=0):
            d["optionVariant"] = variant
            if action and (not _allowed(grants, action) or _seen(m, action)):
                return dict(d, outcome="WAIT")
            d["action"], d["channel"] = action or False, _channel(action)
            if variant:
                d["outcome"] = "ACTION" if action else "WAIT"
            elif d["macroMode"] == "USE":
                d["outcome"] = "ACTION"
            elif mask:
                d["outcome"] = "HOLD"
            else:
                d["delegateReason"] = "cat"
            if action:
                m["serial"] += 1
                identity = s.get("decisionId")
                if identity is None or identity is False:
                    identity = press
                d["proposalId"] = f'{self.policy["policy_id"]}/{identity}/{m["serial"]}'
                m["pendingProposal"] = dict(proposalId=d["proposalId"], action=action, atMs=now,
                                            submittedAtMs=now,
                                            slamGeneration=s.get("slamEventGeneration", False),
                                            variant=variant, phase=phase, deadline=deadline,
                                            resource=ACTION_RESOURCES.get(action, False), lockMs=locks.get(action, 0))
            elif variant:
                _advance_option(m, variant, phase, now, deadline)
            return d

        if s["physicalRetargetKnown"] and s["physicalRetarget"]:
            return finish(base)
        age = now - m["waveStartMs"]
        casting = s["slamRemainingMs"] > 0
        windows = self.policy["macro_windows_ms"]
        universal = self.policy["macro_template"] == UNIVERSAL_TRACK_A_V2
        save = (self.policy["declared_route_template"] == "SAVE_LONG_FOR_BOSS"
                and (route.get("routeMode") or grants.get("routeMode")) == "save_long_for_boss")
        confirmed = _known(s, "targetIsConfirmedBoss") and s["targetIsConfirmedBoss"] is True
        visible_boss = confirmed or (_known(s, "activeBossPresent") and s["activeBossPresent"] is True)
        boss = visible_boss or s.get("targetIsCatBossLike") is True
        verified_single = single and s.get("meleeCountUpperKnown") is True
        battle = (universal and verified_single and stance == 2457 and not m["openerDone"]
                  and m["waveClockKnown"] and 0 <= age <= windows["battle_opener"])
        s5 = (self.policy["s5_opener_stance_first"] and confirmed and verified_single and s["inCombat"]
              and m["waveClockKnown"] and 0 <= age < windows["s5_opener"] and not m["openerDone"])
        if battle or s5:
            mask.update(bloodrage=True, mighty_rage_potion=True)
        if s5:
            mask["death_wish"] = True
        late = (universal and m["hasNextWave"] and not boss and _known(s, "waveTtkMs")
                and 0 < s["waveTtkMs"] <= windows["late_trash"])
        pack = (universal and n >= 3 and (not boss or m["waveClockKnown"] and 0 <= age <= windows["boss_pack"]))
        uses = []
        for r in MacroControllerV2.priority:
            if (save and r in LONG and not visible_boss) or (late and r in ROUTE_BURST):
                mask[r] = True
            elif not casting and ((save and r in LONG and visible_boss) or (pack and r in PACK_BURST)):
                uses.append(RESOURCE_ACTION_KEYS[r])
        for rule in self.policy["macro_rules"]:
            r = rule["resource"]
            if (blocked(r) or ("route" in rule and rule["route"] != route.get("id"))
                    or ("occurrence" in rule and rule["occurrence"] != m["macroCursor"].get(r, 0))
                    or ("expires_ms" in rule and age >= rule["expires_ms"])):
                continue
            delayed = age < rule.get("delay_ms", 0) and n < rule.get("trigger_min_targets", math.inf)
            if delayed or rule["mode"] == "HOLD":
                mask[r] = True
            elif rule["mode"] == "USE" and not casting and (r != "sweeping_strikes" or n >= 2):
                uses.append(RESOURCE_ACTION_KEYS[r])
        use = (BERSERKER if (battle or s5) and not casting and ready(BERSERKER)
               else next((key for key in uses if ready(key)), None))
        if use:
            d["macroMode"], base = "USE", use
        elif mask:
            d["macroMode"] = "HOLD"
            base = _cat(s, ready, cost, blocked, grants)
        if (not base and pack and not casting and not blocked("sweeping_strikes")
                and s["sweepingStrikesCooldownKnown"] and s["sweepingStrikesCooldown"] == 0
                and s["sweepingActiveKnown"] and not s["sweepingActive"]):
            if ready(BATTLE):
                base = BATTLE
            elif stance == 2457 and s["inCombat"] and rage < cost and ready(BR):
                base = BR

        swing = s["mainHandSwingRemaining"] * 1000 if s["mainHandSwingRemainingKnown"] else None
        ww = s["whirlwindCooldown"] * 1000
        queued = s["queuedSwing"] != "KEEP"
        features = dict(rage=rage, melee_count=n, target_hp_pct=hp, berserker=int(stance == 2458),
                        ww_cd_ms=ww, gcd_remaining_ms=s["gcd"]*1000, wave_age_ms=age, queued=int(queued),
                        base_slam=int(base == SLAM), base_queue=int(base in (HS, CLEAVE)),
                        base_wait=int(not base), base_major=int(base in ACTION_RESOURCES and base != BR),
                        mh_swing_remaining_ms=swing)
        if _known(s, "targetMaxHealth"):
            features["target_max_hp"] = s["targetMaxHealth"]
        if _known(s, "targetIsConfirmedBoss"):
            features["is_boss"] = int(s["targetIsConfirmedBoss"])
        if s["flurryActiveKnown"]:
            features["flurry"] = int(s["flurryActive"])

        def matches(rule):
            for k, op, threshold in rule["predicates"]:
                value = s.get("meleeCountUpper") if k == "melee_count" and op == "<=" else features.get(k)
                if value is None or (value > threshold if op == "<=" else value < threshold):
                    return False
            return True

        active = m["activeOption"]
        variants = [active] if active else [rule["option_id"] for rule in self.policy["option_rules"]
                                             if matches(rule)]
        finished_slam, m["finishedSlam"] = m["finishedSlam"], False
        if not active and not finished_slam and m["lastExitMs"] == now:
            return finish(base)
        if self.policy["o3_ww_first_tiebreak"] and "O3" in variants and "O3_WW_FIRST" in variants:
            variants.remove("O3_WW_FIRST")
            variants.insert(variants.index("O3"), "O3_WW_FIRST")
        for v in variants:
            if v == "WAIT":
                return finish(None, v)
            if (v == "O5" and m["hasNextWave"] and _known(s, "waveTtkMs") and 0 < s["waveTtkMs"] <= 5000
                    and not casting and ACTION_RESOURCES.get(base) in LONG):
                mask.update(dict.fromkeys(LONG, True))
                d["macroMode"] = "HOLD"
                alternative = next((key for key in uses if ready(key)), None) or _cat(s, ready, cost, blocked, grants)
                return dict(finish(None if alternative == "cancel_queue" else alternative, v), outcome="HOLD")
            if v == "O2":
                emergency = hp <= 2 or (ready(EXECUTE) and s["slamRemainingMs"]-s["gcd"]*1000 > 300)
                if casting and (active or emergency or base == "stop_cast" or (n >= 2 and ready(WW))):
                    stop = _allowed(grants, "stop_cast") and (emergency or (n >= 2 and ready(WW)))
                    return finish("stop_cast", v) if stop else finish(None, v, "", now+4000)
                if not casting and single and ready(SLAM):
                    if base == SLAM and (ready(EXECUTE) or ready(WW)):
                        return finish(EXECUTE if ready(EXECUTE) else WW, v)
                    durable = s.get("targetIsCatBossLike") or features.get("target_max_hp", 0) >= 25000
                    if base == SLAM or (base in (None, HAM) and ww > 500 and hp > 20.5 and durable):
                        projected = s["projectedSlamHpPct"] if _known(s, "projectedSlamHpPct") else hp
                        if base == SLAM and projected <= 20:
                            return finish(None, v)
                        if base != SLAM and projected <= 20.5:
                            return finish(base, v)
                        return finish(SLAM, v, "", now+4000)
            if casting:
                continue

            reserve = max(15, s.get("executeCost", 13) if hp <= 22 else 0,
                          ww_cost if ww <= max(1500, swing or 0) else 0)
            can_cleave = (n >= 2 and not _seen(m, CLEAVE) and ready(CLEAVE) and swing is not None
                          and rage >= reserve + s.get("cleaveCost", 20))
            if v in ("O3", "O3_WW_FIRST"):
                deadline = m["optionDeadlineMs"] if active else now + 3000
                bridge = s["inCombat"] and ready(BR)
                path = (rage if stance == 2457 else min(rage, 25)) >= cost or bridge or (
                    not queued and swing is not None and swing <= deadline - now)
                precast = (self.policy["allow_1t_precast"] and route.get("precast") is True
                           and s.get("v30Active") and s.get("sweepingConsumeWithoutSecondary") is False and rage <= 35)
                allowed = (not blocked("sweeping_strikes") and s["sweepingStrikesCooldownKnown"]
                           and s["sweepingStrikesCooldown"] == 0 and s["sweepingActiveKnown"]
                           and not s["sweepingActive"] and (n >= 2 or precast) and now <= deadline)
                if (active and m["optionPhase"] == "cleave" and not blocked("sweeping_strikes")
                        and now <= deadline and s["queuedSwing"] == "CLEAVE" and s.get("queueActive") is not False
                        and (not _known(s, "lastMhSwingMs") or s["lastMhSwingMs"] <= m["optionEnteredMs"])):
                    return finish(None if base in (BATTLE, "cancel_queue", HS) else base, v, "cleave", deadline)
                if active and (not allowed or not path or m["optionPhase"] == "return"):
                    if stance != 2457:
                        return finish(base, v)
                    if ready(BERSERKER):
                        return finish(BERSERKER, v)
                    return finish(base, v, "return", deadline)
                if not allowed or not path or (not active and v == "O3_WW_FIRST" and not ready(WW)):
                    continue
                if not active and ready(WW) and (v == "O3_WW_FIRST" or (n >= 2 and rage >= 40)):
                    return finish(WW, v, "", deadline)
                if can_cleave and stance != 2457 and rage > 50 and ww > 0 and swing <= 600:
                    return finish(CLEAVE, v, "cleave", deadline)
                if ready(SS):
                    return finish(SS, v, "return", deadline)
                if ready(BATTLE):
                    return finish(BATTLE, v, m["optionPhase"], deadline)
                if stance == 2457 and rage < cost and bridge:
                    return finish(BR, v, m["optionPhase"], deadline)
                return finish(None if base in (HS, CLEAVE, BERSERKER) else base, v, m["optionPhase"], deadline)
            if v == "O1" and (active or base not in ACTION_RESOURCES):
                cleave, heroic = s.get("cleaveCost", 20), s.get("heroicStrikeCost", 12)
                if single:
                    if (ww <= 750 and rage < ww_cost + heroic and base in (None, HS, CLEAVE, BATTLE, HAM)
                            and (base != HS or rage < 55)):
                        return finish(WW if ready(WW) else None, v)
                    if active:
                        return finish(base, v)
                    continue
                cancel = (queued and s.get("queueActive") is not False and swing is not None
                          and rage < reserve + (cleave if s["queuedSwing"] == "CLEAVE" else heroic))
                if ready(WW):
                    return finish(WW, v)
                if not (active or can_cleave or cancel or base in (BATTLE, CLEAVE, HS)
                        or ww <= 1500 and base in (SLAM, HAM)):
                    continue
                if ww <= 1500:
                    if cancel:
                        if _allowed(grants, "cancel_queue"):
                            return finish("cancel_queue", v, "", now+250)
                        return finish(None, v)
                    if ready(BERSERKER):
                        return finish(BERSERKER, v, "", now+250)
                    if base in (BATTLE, SLAM, HAM):
                        return finish(None, v)
                if can_cleave and base in (None, HS, CLEAVE, BATTLE, HAM):
                    return finish(CLEAVE, v)
                if base in (CLEAVE, HS) and rage < reserve + (cleave if base == CLEAVE else heroic):
                    return finish(None, v)
                return finish(base, v)
            if (v == "O4" and self.policy["allow_o4"] and n >= 2 and hp > 20 and not ready(WW)
                    and base not in ACTION_RESOURCES and _known(s, "o4Target") and _target(s["o4Target"])
                    and s.get("o4ReturnVisible")
                    and s.get("o4InRange") and _known(s, "o4ProjectedHealth") and s["o4ProjectedHealth"] > 600
                    and s.get("o4ExecuteEligible") and s.get("targetGUID")):
                return finish(s["o4Target"], v)
        return finish(base)

    new_memory = NewMemory
    resolve = Resolve
    commit = Commit
    reconcile = Reconcile


if __name__ == "__main__":
    main()
