#!/usr/bin/env python3
"""Score the shipped Lua 5.0.3 controller and native references on paired B2 seeds.

From o2o-dps run python3 scripts/verify_phase3_lua_b2_replay.py --seeds 16
Requires the adjacent addon, workflow archive, Conf-1 freeze and pinned v30 bridge.
No archived scores are used as observations or substituted for a rollout.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from o2o_dps.sim_bridge_dynamic_v6 import SimulatorBridgeDynamicV6
from o2o_dps.track_a_capability_parity_receipt_v1 import verify_track_a_capability_parity
from o2o_dps.track_a_lua_compiler_v1 import CLOCKS, DEFAULT_POLICY, _lua, compile_policy
from o2o_dps.track_a_macro_v2 import MacroControllerV2, UNIVERSAL_TRACK_A_V2
from o2o_dps.track_a_native_capabilities_v1 import (
    ACTION_RESOURCES, RESOURCE_ACTION_KEYS, TrackAPressSessionV1, macro_allowed,
)
from o2o_dps.track_a_option_teacher_v2 import OptionController, OptionMemory
from o2o_dps.track_a_phase1_control_v1 import profile_for, _resources
from o2o_dps.track_a_phase2_bridge_v1 import resolve_bridge, verify_bridge
from o2o_dps.track_a_phase2_control_v1 import Arbitration
from o2o_dps.track_a_phase2_environment_v1 import STOCK, advance_environment_and_policy, build_scene
from o2o_dps.track_a_phase2_runner_v1 import run_lane

WORKFLOW = ROOT.parent / "workflow/03_diagnosis/batch_003_phase3-synthesis-lua-and-shadow"
ARCHIVE = WORKFLOW / "stage31b_dev32/stage31b_dev32_raw.json"
CONF_POLICY = ROOT.parent / "docs/results_phase2_64seed/frozen_policies/policy_v30_B_heuristic_d596004.json"
CONF_SHA = "2c94b02649ee5b873c16fb95d48772c8ad6c2babc7c15d17968f4abc6a2f31e6"
ARTIFACT = ROOT.parent / "addon/GeneratedTrackAPolicyV1.lua"
SCENARIOS = ("S4", "S5", "R1-B")
B2 = 3046120033
PRESS, TICK = 250, 50
CAT, CONF = "L1_native_cat", "Conf1_frozen_cat"
PY = "P3_causal_universal_noO4"
LUA = "GeneratedTrackAPolicyV1.lua"
PY_ONE, LUA_ONE = PY + "_one", LUA + "_one"
LANES = (CAT, CONF, PY, PY_ONE, LUA, LUA_ONE)
PAIRS = {
    "policy_native_pace": (PY, LUA), "policy_one_per_press": (PY_ONE, LUA_ONE),
    "python_pacing": (PY, PY_ONE), "lua_pacing": (LUA, LUA_ONE),
}
REFERENCES = {CAT: "Y00_native_cat", CONF: "Y11_conf1_full", PY: "Y11_universal_wwfirst_noO4"}

# The controller owns its memory. Only an actual v30 acceptance can authorize Commit.
# The input lines are serialized by _lua from fixed keys, native primitives and flags.
DRIVER = r"""
assert(_VERSION == "Lua 5.0.3")
local A = BrainOfCat.TrackAPolicyBrain
assert(not A.Policy.allow_o4 and not A.Policy.allow_1t_precast)
local m = A.NewMemory()
local function memory()
    return (m.activeOption or "-") .. "/" .. m.optionPhase .. "/" .. m.lastExitMs
end
for line in io.lines() do
    if line == "accepted" then
        local p = assert(m.pendingProposal)
        m = A.Commit(m, p.proposalId, {accepted=true, action=p.action})
        assert(not m.pendingProposal)
        print(memory(), m.macroStock.mighty_rage_potion, m.macroStock.goblin_sapper_charge,
            m.macroStock.juju_flurry)
    else
        local read = assert(loadstring("return " .. line))
        setfenv(read, {})
        local s, grants = read()
        local before = memory()
        m = A.Reconcile(m, s)
        local d = A.Resolve(s, m, grants)
        assert(not d.delegateReason or d.delegateReason == "cat", tostring(d.delegateReason))
        if d.action or d.optionVariant then m = d.nextMemory end
        local held = {}
        for name, masked in pairs(d.resourceMask) do
            if masked then table.insert(held, name) end
        end
        table.sort(held)
        print(d.action or "-", before, memory(), d.optionVariant or "-", d.macroMode, table.concat(held, ","))
    end
    io.flush()
end
"""


@contextmanager
def lua_driver(lua):
    script = "dofile(" + _lua(str(ARTIFACT)) + ")\n" + DRIVER
    with subprocess.Popen([lua, "-e", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, bufsize=1) as process:
        def exchange(line):
            process.stdin.write(line + "\n")
            response = process.stdout.readline()
            if not response:
                raise RuntimeError("Lua controller exited without a decision")
            return response.rstrip("\n").split("\t")

        try:
            yield exchange
        finally:
            process.stdin.close()
            if process.wait(timeout=10):
                raise RuntimeError("Lua replay failed")


ACTIONS = (*RESOURCE_ACTION_KEYS.values(), "warrior.whirlwind", "warrior.execute",
           "warrior.slam", "warrior.hamstring", "warrior.overpower", "warrior.battle_shout",
           "warrior.berserker_stance", "warrior.battle_stance", "warrior.cleave", "warrior.heroic_strike")


def snapshot(s, estimates):
    """Map a stock-filtered, pre-action native observation to the shipping schema."""
    estimates.update(s)
    projected = (s.target_hp_pct - estimates.dps_by_index.get(s.target_index, 0)
                 * s.slam_cast_ms / (10 * max(1, s.target_max_hp)))
    state = dict(
        nowMs=s.now_ms, pressId=s.now_ms, stance={"battle": 2457, "berserker": 2458}[s.stance],
        inCombat=s.in_combat, rage=s.rage, gcd=s.gcd_remaining_ms / 1000,
        waveIndex=s.wave_index, waveAgeMs=s.wave_age_ms, encounterAgeMs=s.fight_age_ms,
        targetCombatAgeMs=s.target_age_ms, combatAgeMs=s.fight_age_ms,
        targetEpoch=s.target_index, equipmentEpoch=1, targetPercentHealth=s.target_hp_pct,
        targetMaxHealth=s.target_max_hp, targetExists=True, targetCanAttack=True, targetIsDead=False,
        targetIsConfirmedBoss=s.contra_is_boss, targetIsCatBossLike=s.cat_is_boss,
        activeBossPresent=bool(s.boss_indexes),
        targetPhysicalImmune=s.target_index in s.physical_immune_indexes,
        targetMeleeRange=s.distance_yards <= 5, meleeCountLower=s.melee_count, meleeCountUpper=s.melee_count,
        sweepingCost=s.sweeping_strikes_cost, whirlwindCost=s.whirlwind_cost, cleaveCost=s.cleave_cost,
        heroicStrikeCost=s.heroic_strike_cost, executeCost=s.execute_cost,
        dreadnaughtPieceCount=s.dreadnaught_piece_count, brotherhoodPieceCount=s.set_bonus_count,
        sweepingActive="warrior.sweeping_strikes" in s.buffs or s.sweeping_strikes_stacks > 0,
        flurryActive="warrior.flurry" in s.buffs, battleShoutActive="warrior.battle_shout" in s.buffs,
        queuedSwing=s.queue.split(".")[1].upper() if s.queue else "KEEP", queueActive=s.queue_active,
        mainHandSwingRemaining=s.mh_swing_remaining_ms / 1000, lastMhSwingMs=s.last_mh_swing_ms,
        slamCastState="started" if s.slam_remaining_ms else "idle", slamRemainingMs=s.slam_remaining_ms,
        projectedSlamHpPct=projected, waveTtkMs=estimates.wave_ttk_ms, v30Active=s.v30_active,
        equipped={str(k): v for k, v in s.equipped.items()},
        actionReady={key: s.ready(key) for key in ACTIONS},
    )
    if s.physical_retarget:
        state["physicalRetarget"] = s.physical_retarget
    state.update({clock: s.cd(key) / 1000 for key, clock in CLOCKS.items() if s.has(key)})
    state.update({key + "Known": value is not None for key, value in state.items()})
    return state


class P3Options(OptionController):
    """The selected Stage 3.1B arm adds a WW-first tie break to Phase 2."""

    def _select(self, c, offers):
        kind = super()._select(c, offers)
        if kind == "O3" and "O3_WW_FIRST" in offers and c.s.target_max_hp >= 115200:
            return "O3_WW_FIRST"
        return kind


class LateSweepDiagnostic(MacroControllerV2):
    """Isolate the extra late-trash SS hold without changing the frozen P3 comparator."""

    def _intent(self, s, memory, r):
        if (r == "sweeping_strikes" and self.has_next_wave and not (s.contra_is_boss or s.cat_is_boss)
                and memory.wave_ttk_ms is not None and 0 < memory.wave_ttk_ms <= 5000):
            return "HOLD", None, "late_trash_sweeping"
        return super()._intent(s, memory, r)


def _memory(m):
    return f"{m.active or '-'}/{m.phase}/{m.last_exit_ms}"


class PairedController:
    """Keep the native press loop, changing only its chooser and submission cap."""

    def __init__(self, lane, exchange, macro=MacroControllerV2):
        self.one = lane in (LUA_ONE, PY_ONE)
        self.exchange = exchange
        self.trace = {}
        self.estimates = OptionMemory()
        if not exchange:
            self.native = Arbitration(
                "cat", macro(UNIVERSAL_TRACK_A_V2, stock=STOCK),
                P3Options(enabled=("O1", "O2", "O3", "O5"), press_ms=PRESS, v30_active=True,
                          sweeping_consume_without_secondary=False, allow_1t_precast=False),
                None, press_ms=PRESS, phase_ms=0, hysteresis_ms=1000)

    def begin(self, index, start, has_next):
        self.has_next = has_next
        if not self.exchange:
            self.native.has_next = has_next
            self.native.controller.begin_wave(str(index), index, start, has_next_wave=has_next)

    def decide(self, session, s, ready):
        if self.one and session.accepted and session.accepted[-1].time_ms == s.now_ms:
            return None
        state = snapshot(s, self.estimates)
        grants = dict(session._permissions, declaredRoute={"hasNextWave": self.has_next})
        if self.exchange:
            line = (_lua(state) + "," + _lua(grants)).replace("\n", "")
            action, before, after, variant, mode, held = self.exchange(line)
            key = None if action == "-" else action
            resource = ACTION_RESOURCES.get(key)
            if resource:
                if resource not in ready or not macro_allowed(session._binding, session._permissions, resource, s):
                    raise ValueError(f"unavailable Lua action {key} at {s.now_ms}")
                session._eligible.update([resource])
            if key and key.startswith("target:") and key != s.physical_retarget:
                raise ValueError("O4 retarget in Lua lane")
        else:
            before = _memory(self.native.options.memory)
            key = self.native.decide(session, s, ready)
            after = _memory(self.native.options.memory)
            variant, mode, held = self.native.options.active, None, ""
        substep = self.substep + 1 if getattr(self, "now", None) == s.now_ms else 0
        self.now, self.substep = s.now_ms, substep
        self.last = dict(action=key, before=before, after=after, option=variant, mode=mode, held=held, state=state)
        self.trace[s.wave_index, s.now_ms, substep] = self.last
        self.remaining = session._remaining
        return key

    def on_accepted(self, action, bridge):
        if self.exchange:
            if action.key in ACTION_RESOURCES:
                clock = next(a for a in bridge.actions() if a.action == action.action)
                if clock.cooldown_duration_ms <= 0 or clock.cooldown_duration_ms != clock.ready_in_ms:
                    raise ValueError("Lua acceptance missing native cooldown start")
            after, potion, sapper, juju = self.exchange("accepted")
            self.last["after"] = after
            if dict(mighty_rage_potion=int(potion), goblin_sapper_charge=int(sapper),
                    juju_flurry=int(juju)) != self.remaining:
                raise ValueError("Lua and native stock disagree")
        else:
            self.native.on_accepted(action, bridge)


def candidate(scene, seed, live, lane, exchange, *, diagnostic=False):
    arb = PairedController(lane, exchange, LateSweepDiagnostic if diagnostic else MacroControllerV2)
    name = lane + "_late_sweeping_diagnostic" if diagnostic else lane
    # Resource ownership is bound by the same Gate 1 capability registry as run_lane.
    session = TrackAPressSessionV1.load(
        live, scene.build, seed, profile_for("cat"), lane_id=name,
        resource_quantities=STOCK, initial_cooldown_offsets_ms=scene.history,
        macro_controllers={r: arb.decide for r, _ in _resources(scene.waves[0]["trinkets"])},
        allow_explicit_retarget=True, arbitrator=arb, sweeping_bloodrage_bridge=False)
    receipt, row = advance_environment_and_policy(
        live, scene, session, press_ms=PRESS, env_tick_ms=TICK,
        on_wave=lambda i, start, raw: arb.begin(i, start, i + 1 < len(scene.waves)))
    if scene.build.dynamic.effective_armor_events:
        batch = live.dynamic_armor_receipts()
        if not batch.schedule_complete or len(batch.receipts) != len(scene.build.dynamic.effective_armor_events):
            raise ValueError("missing terminal armor receipts")
    row["action_trace"] = [(a.time_ms, a.key, a.target_index) for a in session.accepted]
    return receipt, row, arb.trace


def compact(d):
    if not d:
        return None
    s = d["state"]
    return dict(action=d["action"], before=d["before"], after=d["after"],
                option=d["option"], macro_mode=d["mode"], lua_mask=d["held"].split(",") if d["held"] else [],
                state={k: s[k] for k in ("waveAgeMs", "targetEpoch", "targetPercentHealth",
                       "meleeCountLower", "stance", "rage", "gcd", "whirlwindCooldown", "queuedSwing",
                       "targetIsConfirmedBoss", "targetIsCatBossLike", "activeBossPresent", "sweepingStrikesCooldown",
                       "slamRemainingMs", "waveTtkMs", "projectedSlamHpPct")},
                ready=sorted(k for k, v in s["actionReady"].items() if v))


def compare(left, right):
    """Align by wave, absolute press time and substep. Do not shift after skipped actions."""
    waves = defaultdict(dict)
    mismatches = 0
    for wave, now, substep in sorted(left.keys() | right.keys()):
        a = left.get((wave, now, substep))
        b = right.get((wave, now, substep))
        delta = waves[wave]
        spot = dict(time_ms=now, substep=substep)
        if (a or {}).get("action") != (b or {}).get("action"):
            mismatches += 1
            if "action" not in delta:
                delta["action"] = dict(**spot, left=compact(a), right=compact(b))
        if a and b and a["state"] != b["state"] and "input" not in delta:
            fields = {k: [a["state"].get(k), b["state"].get(k)]
                      for k in sorted(a["state"].keys() | b["state"].keys())
                      if a["state"].get(k) != b["state"].get(k)}
            delta["input"] = dict(**spot, fields=fields)
        if a and b and a["after"] != b["after"] and "memory" not in delta:
            delta["memory"] = dict(**spot, left=a["after"], right=b["after"])
    return dict(action_mismatches=mismatches, first_per_wave=dict(waves))


def companion_hashes():
    """Identify the matching addon checkout separately from executed inputs."""
    return {name: digest((ARTIFACT.parent / name).read_bytes())
            for name in ("Runtime.lua", "TrackAPolicyBrainV1.lua")}


def digest(data):
    return sha256(data).hexdigest()


def replay_pair(scenario, seed, bridge, lua):
    """Fresh-load each of the six arms with a common native scene and RNG seed."""
    if scenario not in SCENARIOS or not B2 <= seed < B2 + 32:
        raise ValueError("expected S4, S5 or R1-B and a B2 seed")
    bridge = resolve_bridge(bridge, require_v30=True)
    frozen = CONF_POLICY.read_bytes()
    if digest(frozen) != CONF_SHA:
        raise ValueError("unrecognized Conf-1 artifact")
    scene = build_scene(scenario, v30_profile="v30_B", entry_mode="fresh", starting_rage=35.0)
    receipts, lanes, traces = [], {}, {}
    with SimulatorBridgeDynamicV6(bridge) as live:
        for lane in LANES:
            if lane in (CAT, CONF):
                spec = (dict(macro="Native") if lane == CAT else
                        dict(macro_table=json.loads(frozen)["macro"]["cat"], options=True))
                receipt, row = run_lane(scenario, seed, bridge, scene=scene, native=live,
                                        base="cat", lane_id=lane, trace=True, **spec)
            else:
                with lua_driver(lua) if lane in (LUA, LUA_ONE) else nullcontext() as exchange:
                    receipt, row, traces[lane] = candidate(scene, seed, live, lane, exchange)
            receipts.append(receipt)
            actions = row["action_trace"]
            maximum = max(Counter(t for t, _, _ in actions).values())
            if lane in (LUA_ONE, PY_ONE) and maximum != 1:
                raise ValueError("violated one-submission cap")
            if not row["track_a_v30_active"] or row["technical_invalids"] or not row["clear"]:
                raise ValueError("invalid replay")
            lanes[lane] = dict(dps=row["dps"], total_damage=row["total_damage"], duration_ms=row["duration_ms"],
                               pulls_ms=row["pulls_ms"], technical_invalids=row["technical_invalids"],
                               submissions=len(actions), max_submissions_per_press=maximum,
                               action_sha256=digest(json.dumps(actions).encode()))
        diagnostics = {}
        for py_lane, lua_lane in ((PY, LUA), (PY_ONE, LUA_ONE)):
            if lanes[py_lane]["action_sha256"] == lanes[lua_lane]["action_sha256"]:
                continue
            # A fresh native world, with exactly one timing rule changed. Never
            # replace the reference run or include this diagnostic in means.
            receipt, row, _ = candidate(scene, seed, live, py_lane, None, diagnostic=True)
            if (row["technical_invalids"] or not row["clear"] or not row["track_a_v30_active"]
                    or not verify_track_a_capability_parity([receipts[0], receipt])):
                raise ValueError("invalid late-trash diagnostic")
            action_sha = digest(json.dumps(row["action_trace"]).encode())
            diagnostics[lua_lane] = dict(
                gate1="PASS", dps=row["dps"], technical_invalids=row["technical_invalids"],
                action_sha256=action_sha, matches_lua=action_sha == lanes[lua_lane]["action_sha256"]
                and row["dps"] == lanes[lua_lane]["dps"])
    if not verify_track_a_capability_parity(receipts):
        raise ValueError("Gate 1 failed")
    comparisons = {k: compare(traces[l], traces[r]) for k, (l, r) in PAIRS.items()}
    return dict(scenario=scenario, seed=seed, gate1="PASS", build_sha256=receipts[0].build_hash,
                dynamic_digest=receipts[0].dynamic_config_digest, lanes=lanes, comparisons=comparisons,
                late_sweeping_diagnostic=diagnostics)


def identities(bridge, lua):
    spec = json.loads(DEFAULT_POLICY.read_bytes())
    if compile_policy(spec).encode() != ARTIFACT.read_bytes() or spec["macro_stock"] != STOCK:
        raise ValueError("shipping Lua or its stock differs from the compiled policy")
    modules = ["track_a_lua_compiler_v1", "track_a_native_capabilities_v1", "track_a_macro_v2",
               "track_a_option_teacher_v2", "track_a_phase2_control_v1", "track_a_phase2_environment_v1",
               "track_a_phase2_runner_v1", "cat_warrior_evil_policy_v1", "track_a_phase1_control_v1"]
    paths = [DEFAULT_POLICY, ARTIFACT, ROOT / "o2o_dps/track_a_policy_v1.lua",
             CONF_POLICY, ARCHIVE, Path(__file__).resolve(),
             *(ROOT / "o2o_dps" / (m + ".py") for m in modules)]
    return dict(policy_hash=spec["policy_hash"], lua_version="Lua 5.0.3", lua_sha256=digest(lua.read_bytes()),
                bridge_sha256=verify_bridge(bridge, require_v30=True),
                source_sha256={p.name: digest(p.read_bytes()) for p in paths})


def summarize(pairs):
    results = {}
    for scenario in SCENARIOS:
        group = [p for p in pairs if p["scenario"] == scenario]

        def delta(lane, ref):
            return fmean(p["lanes"][lane]["dps"] - p["lanes"][ref]["dps"] for p in group)

        rows, comparisons = {}, {}
        for lane in LANES:
            rows[lane] = dict(
                mean_dps=fmean(p["lanes"][lane]["dps"] for p in group),
                vs_cat=delta(lane, CAT), vs_conf1=delta(lane, CONF), vs_native_p3=delta(lane, PY),
                vs_pace_matched_p3=delta(lane, PY_ONE if lane in (PY_ONE, LUA_ONE) else PY))
        for name, (left, right) in PAIRS.items():
            first = None
            for p in group:
                for wave, diff in p["comparisons"][name]["first_per_wave"].items():
                    if "action" in diff and first is None:
                        first = dict(seed=p["seed"], wave=wave, **diff["action"])
            same = sum(p["lanes"][left]["action_sha256"] == p["lanes"][right]["action_sha256"]
                       for p in group)
            comparisons[name] = dict(left=left, right=right, delta_dps=delta(right, left),
                                     identical_action_traces=same, first_action_divergence=first)
        results[scenario] = dict(lanes=rows, comparisons=comparisons)
    return results


def validate_archive(pairs):
    """Check the independently simulated reference arms after scoring is complete."""
    raw = {row["seed"]: row["exp_6scene"] for row in json.loads(ARCHIVE.read_bytes())}
    for pair in pairs:
        seed, sid = pair["seed"], pair["scenario"]
        for lane, reference in REFERENCES.items():
            saved = raw[seed][sid][reference]
            current = pair["lanes"][lane]
            for key in ("total_damage", "duration_ms", "dps"):
                if saved[key] != current[key]:
                    raise ValueError(f"Stage 3.1B drift: {seed} {sid} {lane} {key} "
                                     f"{saved[key]} != {current[key]}")


def report(data):
    seeds, ident, summary = data["seeds"], data["identity"], data["summary"]
    n = len(seeds)
    lines = [
        "# Stage 3.4 paired Lua B2 replay", "",
        f"Fresh v30_B loads for {n} paired B2 seeds ({seeds[0]}–{seeds[-1]}), "
        f"{len(data['pairs'])} scenario/seed pairs and {len(data['pairs']) * len(LANES)} scored runs. "
        "Every pair passed Gate 1 and all runs cleared with zero technical invalids. "
        "Cat, frozen Conf-1 and native P3 reproduced every archived Stage 3.1B damage, duration and DPS value "
        "in this sample. B2 is a development split. Split D was left untouched.", "",
        "## Mean DPS and paired differences", "",
        "All differences are row minus reference, averaged over common seeds. P3 uses native pacing in the "
        "penultimate column. The last column compares to Python P3 at the same pacing as the row. "
        "The JSON stores unrounded values and per-seed action hashes.", "",
        "| Scenario | Arm | Mean DPS | Δ Cat | Δ Conf-1 | Δ P3 | Δ P3 same pace |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for sid in SCENARIOS:
        for lane in LANES:
            row = summary[sid]["lanes"][lane]
            lines.append(f"| {sid} | `{lane}` | {row['mean_dps']:.6f} | {row['vs_cat']:+.6f} | "
                         f"{row['vs_conf1']:+.6f} | {row['vs_native_p3']:+.6f} | "
                         f"{row['vs_pace_matched_p3']:+.6f} |")
    lines += ["", "## First different action and pacing effect", "",
              "Policy comparisons subtract Python from Lua. Pacing comparisons subtract native pacing "
              "from one submission per press. The first example follows seed order, then chronological "
              "wave and zero-based substep. Identical traces require every accepted timestamp, key and "
              "target to match. The JSON also records first input and option memory differences per wave.", "",
              "| Scenario | Comparison | Δ DPS | Identical traces | Seed / wave / ms / substep | Left → right |",
              "|---|---|---:|---:|---|---|"]
    for sid in SCENARIOS:
        for name, pair in summary[sid]["comparisons"].items():
            diff = pair["first_action_divergence"]
            at, choices = "—", "—"
            if diff:
                at = " / ".join(str(diff[k]) for k in ("seed", "wave", "time_ms", "substep"))
                choices = " → ".join((diff[k]["action"] or "wait") if diff[k] else "no substep"
                                     for k in ("left", "right"))
            lines.append(f"| {sid} | `{name}` | {pair['delta_dps']:+.6f} | "
                         f"{pair['identical_action_traces']}/{n} | {at} | {choices} |")
    matches = [p["lanes"][a]["action_sha256"] == p["lanes"][b]["action_sha256"]
               for p in data["pairs"] if p["seed"] < B2 + 8 for a, b in ((PY, LUA), (PY_ONE, LUA_ONE))]
    full = sum(p["lanes"][a]["action_sha256"] == p["lanes"][b]["action_sha256"] for p in data["pairs"]
               for a, b in ((PY, LUA), (PY_ONE, LUA_ONE)))
    equal = sum(p["lanes"][a]["dps"] == p["lanes"][b]["dps"] for p in data["pairs"]
                for a, b in ((PY, LUA), (PY_ONE, LUA_ONE)))
    lines += ["", f"The first eight seeds matched {sum(matches)}/{len(matches)} complete action traces "
              f"at equal pacing. Across all {n} seeds, {full}/{len(data['pairs']) * 2} action traces "
              f"and {equal}/{len(data['pairs']) * 2} paired DPS values matched exactly.",
              "", "## What changed the first decision", ""]
    for sid in SCENARIOS:
        for name in ("policy_native_pace", "policy_one_per_press"):
            diff = summary[sid]["comparisons"][name]["first_action_divergence"]
            if not diff or not diff["right"]:
                continue
            right, state = diff["right"], diff["right"]["state"]
            text = (f"- {sid} `{name}` at {diff['time_ms']} ms had "
                    f"{state['meleeCountLower']} melee targets, {state['rage']:.2f} rage, "
                    f"stance {state['stance']} and {state['gcd']:.3f} s GCD remaining.")
            if "sweeping_strikes" in right["lua_mask"] and state["waveTtkMs"] is not None:
                text += (f" Lua held Sweeping at {state['waveTtkMs']:.2f} ms estimated wave TTK. "
                         "The frozen native `ROUTE_BURST` list excludes Sweeping.")
            elif right["lua_mask"]:
                text += " Lua held " + ", ".join(right["lua_mask"]) + "."
            lines.append(text)
    cases = [(p, lane, row) for p in data["pairs"] for lane, row in p["late_sweeping_diagnostic"].items()]
    if cases:
        lines += ["", "### Additional native runs isolating the Sweeping hold", "",
                  "For each differing action trace, a fresh Python P3 run added only the specified "
                  "Sweeping Strikes hold on late trash. These diagnostics passed Gate 1 and are excluded "
                  "from the six-arm means. A match requires identical DPS and the entire accepted action trace.",
                  "", "| Scenario | Seed | Lua pace | Diagnostic DPS | Match |", "|---|---:|---|---:|---|"]
        for p, lane, row in cases:
            pace = "native" if lane == LUA else "one"
            match = "yes" if row["matches_lua"] else "no"
            lines.append(f"| {p['scenario']} | {p['seed']} | {pace} | {row['dps']:.6f} | {match} |")
    else:
        lines.append("No policy action differences were observed under matched pacing.")
    lines += [
        "", "## Method and scope", "",
        "- All arms use the frozen Cat profile, fresh 35 rage, 250 ms presses and 50 ms environment ticks. "
        "Conf-1 retains its historical options including O4. P3 and Lua disable O4 and 1T precast. "
        "The selected P3 arm uses the native universal macro, O5/O3/O1/O2 and the 115200 HP WW-first tie break.",
        "- The native loop can repeat after off-GCD actions. Both `_one` lanes return after one accepted "
        "submission including queues, controls and stance changes. Each lane drives its own v30 world. "
        "Shared seeds do not force common state after a decision differs.",
        "- Lua 5.0.3 loads the exact addon file with `dofile`. Its own Resolve, Reconcile and Commit methods "
        "control each decision. The bridge supplies observed activation receipts and actual result times. "
        "Resource commits require a native cooldown start and stock must agree after every acceptance.",
        "- The adapter supplies complete native observations, same-target HP loss projections and wave TTK "
        "from causal OptionMemory. Both P3 and Lua receive the phase 2 runner’s explicit hasNextWave bit. "
        "Both see the visible boss flag independently from target classification. "
        "Lua receives no scenario names or future timings. The declared save mode is off.",
        "- This replay measures the generated controller under simulated press pacing. It excludes the "
        "game client, Cat2 traversal, target detection errors and extra client event latency. "
        "Option memory strings record active variant, phase and last exit time. Empty phases in Python "
        "can correspond to named phases in Lua.",
        "", "## Reproduction", "",
        f"Run `python3 scripts/verify_phase3_lua_b2_replay.py --seeds {n}` from `o2o-dps` "
        "with the sibling addon, archived reference files, pinned bridge and `/tmp/boc-lua/bin/lua` available.",
        "",
        f"- Generated Lua SHA-256 `{ident['source_sha256'][ARTIFACT.name]}`",
        f"- v30 SHA-256 `{ident['bridge_sha256']}`",
        f"- Policy hash `{ident['policy_hash']}`",
        f"- Runtime.lua SHA-256 (checkout only) `{data['companion_sha256']['Runtime.lua']}`",
        f"- TrackAPolicyBrainV1.lua SHA-256 (checkout only) `{data['companion_sha256']['TrackAPolicyBrainV1.lua']}`",
        "- The JSON records the Lua executable, adapter, compiler, policy and native reference hashes.", "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lua", type=Path, default=os.environ.get("LUA50", "/tmp/boc-lua/bin/lua"))
    parser.add_argument("--bridge", type=Path)
    parser.add_argument("--seeds", type=int, choices=(8, 16), default=16)
    parser.add_argument("--workers", type=int, default=min(16, os.cpu_count() or 1))
    parser.add_argument("--output-dir", type=Path, default=WORKFLOW)
    args = parser.parse_args()
    os.environ["GOMAXPROCS"] = "1"
    bridge = resolve_bridge(args.bridge, require_v30=True)
    lua = args.lua.resolve()
    identity = identities(bridge, lua)
    seeds = list(range(B2, B2 + args.seeds))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(replay_pair, sid, seed, bridge, lua)
                for sid in reversed(SCENARIOS) for seed in seeds]
        pairs = []
        for job in jobs:
            pair = job.result()
            pairs.append(pair)
            print(pair["scenario"], pair["seed"], pair["gate1"], flush=True)
    if identities(bridge, lua) != identity:
        raise RuntimeError("replay inputs changed during execution")
    validate_archive(pairs)
    data = dict(schema="phase3_lua_b2_replay/v1", identity=identity, seeds=seeds,
                companion_sha256=companion_hashes(),
                profile="v30_B", press_ms=PRESS, env_tick_ms=TICK, entry_mode="fresh",
                gate1="PASS", technical_invalids=0, exact_archive_checks=len(pairs) * len(REFERENCES),
                summary=summarize(pairs), pairs=pairs)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "stage34_lua_b2_replay.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    markdown = report(data)
    # Keep the historical report link in earlier workflow notes working.
    for name in ("stage34_lua_b2_replay.md", "stage34_lua_b2_replay_report.md"):
        (args.output_dir / name).write_text(markdown, encoding="utf-8")
    print(markdown)


if __name__ == "__main__":
    main()
