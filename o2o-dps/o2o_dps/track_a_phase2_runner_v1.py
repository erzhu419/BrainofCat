"""Paired Track A rollouts and whole-seed inference for Phase 2.

An artifact may be a single fitted table, a distilled policy, or a mapping
with "macro" (tables keyed by expert) and "options" (distilled guards).
Without training evidence the macro delegates. The full lanes exercise the
five hand-coded options unless a distilled policy is supplied.
Joint tables supply their fitted guards and H3 factors on full lanes. Encounter
and press settings, including the 1T precast opt-in, remain run parameters.
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager, nullcontext
from dataclasses import asdict
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
import math
import os
from pathlib import Path
from statistics import fmean
import time

from .sim_bridge_dynamic_v6 import SimulatorBridgeDynamicV6
from .track_a_capability_parity_receipt_v1 import native_build_hash, verify_track_a_capability_parity
from .track_a_macro_v2 import MacroControllerV2, MacroV2PolicyTable
from .track_a_mvp_scenarios_v1 import CausalMEOccurrenceQueueV1, compile_causal_me_triggers
from .track_a_native_capabilities_v1 import (
    TrackAPressSessionV1, effective_sweeping_cost, validate_track_a_seed,
)
from .track_a_option_teacher_v2 import (
    DEFAULT_MAX_ENTRIES, DistilledOptionPolicyV2, OptionController,
    collect_option_advantages, family_coverage_counts,
)
from .track_a_phase1_control_v1 import (
    Controller, PRIOR_SEED, Probes, _resources, controllers, plan_route, profile_for, route_card,
)
from .track_a_phase1_stats_v1 import BOOTSTRAP_DRAWS, BOOTSTRAP_SEED, _paired, _resamples
from .track_a_phase1_pilot_v1 import _ACTIONS, _SKILLS
from .track_a_phase2_bridge_v1 import verify_bridge, verify_bridge_sha256
from .track_a_phase2_control_v1 import Arbitration, Factors, factorial_specs
from .track_a_phase2_environment_v1 import (
    SCENARIOS, STOCK, _IDLE, _shift_summons, advance_environment_and_policy, build_scene,
    s6_fixture_required, v30_active, ww_diagnostics,
)

SCHEMA = "track_a_phase2_shard/v1"
MODES = ("diag_2x2", "ablation_h1_h3", "phase2_matrix", "option_collect")
BASES = ("contra", "cat", "hysteresis_switcher")
MACROS = ("Native", "M_E", "M_O_v1", "M_O_v2")
BASELINES = ("L1_native_cat", "L2_native_contra", "L3_me_cat", "L4_me_contra")
MATRIX = (*BASELINES, "L8_m1_probe_contra", "P2_mo_v2_cat", "P2_mo_v2_contra",
          "P2_mo_v2_hysteresis", "P2_full_contra", "P2_full_cat", "P2_full_hysteresis")
PANELS = {"equal_5": SCENARIOS[:5], "equal_6": SCENARIOS,
          "ex_S4": SCENARIOS[1:5], "ex_S4_with_R1_C": SCENARIOS[1:],
          "boss": ("S5", "S6"), "route": ("R1-B", "R1-A", "R1-C")}


def _gates(scene, macro, path, controller):
    if macro == "Native":
        return {}
    if controller:
        return {k: controller.propose for k, _ in _resources(scene.waves[0]["trinkets"])}
    sid = scene.scenario_id
    if macro == "M_O_v1":
        plan = plan_route(path, route_card({"waves": scene.waves, "scenario_id": sid}), scene.history)
        return controllers("L6_mo_contra", sid, scene, plan, STOCK)
    if sid != "R1-C":
        return controllers("L4_me_contra", sid, scene, None, STOCK)
    triggers = compile_causal_me_triggers("S4") + compile_causal_me_triggers("S6")
    queue = CausalMEOccurrenceQueueV1(triggers, {w["encounter_id"]: w["frame"] for w in scene.waves})
    return {r: Controller(r, None, queue, triggers, dict(STOCK))
            for r, ref in _resources(scene.waves[0]["trinkets"])
            if any(t.spell_id == ref.spell_id or t.item_id and t.item_id == ref.item_id for t in triggers)}


def _requires_v30(scene):
    dynamic = scene.build.dynamic
    return dynamic.track_a_v30_calibration is not None or any(
        e.relative_to_wave_unlock for e in dynamic.effective_armor_events)


def _eval_seed(seed):
    if validate_track_a_seed(seed) == PRIOR_SEED:
        raise ValueError("cannot evaluate the planner seed")


def _option_policy(policy, seed):
    if isinstance(policy, dict):
        policy = DistilledOptionPolicyV2.from_dict(policy)
    if policy is not None and seed in policy.train_seeds:
        raise ValueError("option training seed in evaluation")
    return policy


@contextmanager
def _record_options(options, tape):
    if tape is None:
        yield
        return
    previous = options.tape
    options.tape = tape
    try:
        yield
    finally:
        options.tape = previous


def run_lane(scenario_id, seed, bridge, *, base="contra", macro="M_O_v2", macro_table=None,
             controller=None, options=None, factors=None, hysteresis_ms=1000, trace=False,
             press_ms=250, env_tick_ms=50, press_phase_ms=0, lane_id=None, diag=None,
             legacy_probes=None, allow_1t_precast=False, option_policy=None, tape=None,
             scene=None, native=None, **environment):
    """Execute one encounter from load to terminal. Trace data is local to teacher replay."""
    _eval_seed(seed)
    if base not in BASES or macro not in MACROS:
        raise ValueError("invalid expert or macro")
    option_policy = _option_policy(option_policy, seed)
    if isinstance(options, OptionController):
        _option_policy(options.policy, seed)
    path = Path(bridge).resolve()
    scene = scene or build_scene(scenario_id, **environment)
    sid = scene.scenario_id
    if sid != scenario_id or native is not None and native.executable_path != path:
        raise ValueError("lane scenario or live executable differs from requested inputs")
    verify_bridge(path, require_v30=_requires_v30(scene))
    calibration = scene.build.dynamic.track_a_v30_calibration or {}
    active = v30_active(calibration)
    if macro_table is not None and macro == "M_O_v2":
        if isinstance(macro_table, dict):
            macro_table = MacroV2PolicyTable.from_dict(macro_table)
        if seed in macro_table.train_seeds:
            raise ValueError("macro training seed in evaluation")
        # Replay the micro used in a joint fit only on full lanes. Explicit
        # options and factors take precedence over the fitted defaults.
        if options is True:
            if option_policy is None:
                option_policy = _option_policy(macro_table.config.get("option_policy"), seed)
            if factors is None:
                factors = macro_table.config.get("factors")
        if macro_table.selected.get(sid) == "M_E":
            macro = "M_E"
        else:
            controller = macro_table.controller(sid, stock=STOCK)
    if macro == "M_O_v2":
        if controller is None:
            controller = MacroControllerV2(stock=STOCK)
        if seed in controller.train_seeds:
            raise ValueError("macro training seed in evaluation")
    elif controller is not None:
        raise ValueError("a v2 controller requires M_O_v2")
    if not isinstance(options, OptionController) and (tape is not None or options is True or option_policy is not None):
        options = OptionController(
            enabled=options is True and option_policy is None, policy=option_policy,
            press_ms=press_ms, v30_active=active,
            sweeping_consume_without_secondary=calibration.get("sweeping_consume_without_secondary", True),
            allow_1t_precast=allow_1t_precast)
    gates = _gates(scene, macro, path, controller)
    probes = Probes(legacy_probes or ())
    if isinstance(factors, dict):
        factors = Factors(**factors)
    arb = Arbitration(base, controller, options, factors, press_ms=press_ms,
                      phase_ms=press_phase_ms, hysteresis_ms=hysteresis_ms, diag=diag, trace=trace)
    with (nullcontext(native) if native else SimulatorBridgeDynamicV6(path)) as live, _record_options(options, tape):
        session = TrackAPressSessionV1.load(
            live, scene.build, seed, profile_for(base), lane_id=lane_id or f"{macro}_{base}",
            resource_quantities=STOCK, initial_cooldown_offsets_ms=scene.history,
            macro_controllers=gates, allow_explicit_retarget=True, arbitrator=arb,
            micro_probe=probes if legacy_probes else None,
            sweeping_bloodrage_bridge=macro == "M_E" or "H1" in (legacy_probes or ()))

        def begin(index, start, raw):
            nonlocal probes
            wave = scene.waves[index]
            if index and legacy_probes:
                probes = Probes(legacy_probes)
                session._micro_probe = probes
            arb.has_next = index + 1 < len(scene.waves)
            if controller:
                controller.begin_wave(wave["encounter_id"], wave["frame"], start, has_next_wave=arb.has_next)
            else:
                for gate in gates.values():
                    gate.begin_wave(wave["encounter_id"], wave["frame"], start)

        def before(raw):
            target = probes.target(raw, session.execute_cost)
            if target is not None and not raw["dynamic_target_semantics"]["targets"][target].get("physical_immune"):
                return live.set_target(target).state
            return raw

        receipt, row = advance_environment_and_policy(
            live, scene, session, press_ms=press_ms, env_tick_ms=env_tick_ms,
            press_phase_ms=press_phase_ms, on_wave=begin,
            before_press=before if legacy_probes else None, trace=trace)
        if row["track_a_v30_active"] is not active:
            raise ValueError("native v30 activation differs from effective calibration")
        scheduled = scene.build.dynamic.effective_armor_events
        if scheduled:
            batch = live.dynamic_armor_receipts()
            if batch.schedule_complete is not True or len(batch.receipts) != len(scheduled):
                raise ValueError("incomplete terminal armor receipts")
        row["switcher_transitions"] = arb.switcher.transitions
        row["interventions"] = {**arb.telemetry, **(options.telemetry if options else {})}
        row["macro_decisions"] = {f"{r}.{m}": n for (r, m), n in arb.modes.items()}
        row["macro_template"] = controller.template if controller else macro
        row["factors"] = asdict(factors) if factors else None
        row["actions"]["explicit_retargets"] = sum(a.key.startswith("target:") for a in session.accepted)
        if trace:
            row["action_trace"] = [(a.time_ms, a.key, a.target_index) for a in session.accepted]
            row["proposal_trace"] = arb.log
            row["_hits"] = live.dynamic_candidate_damage_receipts().receipts
            row["_accepted"] = session.accepted
        return receipt, row


def _specs(mode, sid, base, h3b_ww, h3b_cleave, ww_reserve_window_ms):
    if mode == "phase2_matrix":
        for lane in MATRIX:
            expert = "hysteresis_switcher" if lane.endswith("hysteresis") else lane.split("_")[-1]
            if lane.startswith("P2"):
                yield lane, dict(base=expert, options=lane.startswith("P2_full_"))
            elif lane.startswith("L8"):
                yield lane, dict(base=expert, macro="M_O_v1", legacy_probes=("H1", "H3"))
            else:
                yield lane, dict(base=expert, macro="M_E" if "_me_" in lane else "Native")
    elif mode == "diag_2x2":
        if sid not in ("S5", "S6"):
            raise ValueError("diag_2x2 supports S5 and S6")
        left, right = ("stance_first", "rage_after") if sid == "S5" else ("ss_prep", "delay_bypass")
        for expert, x, y in product(("cat", "contra"), (0, 1), (0, 1)):
            name = f"{expert}_{left}{x}_{right}{y}"
            yield name, dict(base=expert, macro="M_O_v1", diag={left: bool(x), right: bool(y)})
    elif mode == "ablation_h1_h3":
        for expert, macro, f in product(("cat", "contra") if base == "both" else (base,),
                                         MACROS, factorial_specs()):
            tag = f"{expert}_{macro}_H1{int(f.h1)}_H3a{int(f.h3a)}_H3b{int(f.h3b)}"
            factors = Factors(f.h1, f.h3a, f.h3b, h3b_ww if f.h3b else False,
                              h3b_cleave if f.h3b else False, ww_reserve_window_ms)
            yield tag, dict(base=expert, macro=macro, factors=factors)


def _artifact(data, base, seed):
    _eval_seed(seed)
    macro = data if "selected" in data else data.get("macro", {})
    if "selected" not in macro:
        macro = macro.get(base)
    if macro and macro.get("base_expert") != base:
        macro = None
    options = data if "guards" in data else data.get("options")
    if options and "guards" not in options:
        options = options.get(base)
    return macro, _option_policy(options, seed)


def run_phase2_shard(mode, scenario_id, seed, bridge, *, v30_profile="v29", entry_mode="fresh",
                     starting_rage=35.0, press_ms=250, env_tick_ms=50, press_phase_ms=0,
                     s6_empirical_armor=True, armor_mode=None, s6_per_target_background=True,
                     legacy_coupled_ticks=False, policy_artifact=None, hysteresis_ms=1000,
                     base="contra", max_entries=DEFAULT_MAX_ENTRIES, allow_1t_precast=False, h3b_ww=None,
                     h3b_cleave=None, ww_reserve_window_ms=1500, v30_calibration=None,
                     require_s6_fixture=None, r1c_empirical_armor=False):
    _eval_seed(seed)
    if mode not in MODES or scenario_id not in SCENARIOS:
        raise ValueError("unsupported mode or scenario")
    started = time.monotonic()
    os.environ["GOMAXPROCS"] = "1"
    bridge = Path(bridge).resolve()
    if isinstance(policy_artifact, dict):
        payload = json.dumps(policy_artifact, sort_keys=True, allow_nan=False).encode()
    else:
        payload = Path(policy_artifact).read_bytes() if policy_artifact else None
    data = json.loads(payload) if payload else {}
    if payload and not any(k in data for k in ("selected", "macro", "guards", "options")):
        raise ValueError("unrecognized policy artifact")
    require_s6_fixture = s6_fixture_required(require_s6_fixture, s6_per_target_background, legacy_coupled_ticks)
    env = dict(v30_profile=v30_profile, v30_calibration=v30_calibration, entry_mode=entry_mode,
               starting_rage=starting_rage, armor_mode=armor_mode, s6_empirical_armor=s6_empirical_armor,
               s6_per_target_background=s6_per_target_background, legacy_coupled_ticks=legacy_coupled_ticks,
               require_s6_fixture=require_s6_fixture, r1c_empirical_armor=r1c_empirical_armor)
    settings = dict(press_ms=press_ms, env_tick_ms=env_tick_ms, press_phase_ms=press_phase_ms,
                    hysteresis_ms=hysteresis_ms, allow_1t_precast=allow_1t_precast)
    config = dict(**env, **settings, base=base, max_entries=max_entries, h3b_ww=h3b_ww,
                  h3b_cleave=h3b_cleave, ww_reserve_window_ms=ww_reserve_window_ms,
                  policy_sha256=sha256(payload).hexdigest() if payload else None)
    scene = build_scene(scenario_id, **env)
    binary = verify_bridge(bridge, require_v30=_requires_v30(scene))
    receipts, scores, advantages = [], {}, []
    realized = {}
    with SimulatorBridgeDynamicV6(bridge) as native:
        def play(name, **spec):
            table, guards = _artifact(data, spec["base"], seed)
            receipt, row = run_lane(
                scenario_id, seed, bridge, lane_id=name, scene=scene, native=native,
                macro_table=table, option_policy=guards if spec.get("options") or "tape" in spec else None,
                **settings, **spec)
            receipts.append(receipt)
            realized[name] = {k: row[k] for k in (
                "pulls_ms", "realized_build_hash", "realized_dynamic_digest", "track_a_v30_active")}
            return row

        if mode == "option_collect":
            def rollout(tape):
                name = f"branch_{len(receipts)}"
                row = play(name, base=base, tape=tape, trace=True)
                if len(receipts) == 1:
                    scores[name] = {k: v for k, v in row.items()
                                    if not k.startswith("_") and not k.endswith("_trace")}
                return row

            advantages = collect_option_advantages(scenario_id, seed, rollout, max_entries=max_entries)
        else:
            for name, spec in _specs(mode, scenario_id, base, h3b_ww, h3b_cleave, ww_reserve_window_ms):
                scores[name] = play(name, **spec)
    if not verify_track_a_capability_parity(receipts):
        raise ValueError("Gate 1 failed")
    shard = {
        "schema": SCHEMA, "mode": mode, "scenario_id": scenario_id, "seed": seed,
        "config": config, "bridge_sha256": binary,
        "gate1": "PASS", "technical_invalids": 0, "build_hash": receipts[0].build_hash,
        "model_hash": scene.model_hash, "permissions": receipts[0].runtime_permissions,
        "initial_cooldown_offsets_ms": scene.history, "initial_stock": STOCK.copy(),
        "armor_mode": scene.build.armor_mode, "background_mode": scene.background_mode,
        "gate1_receipts": {r.policy: {**realized[r.policy], "owner_macro": list(r.macro_resources),
                                      "observations": r.observations, "readiness_checks": r.readiness_checks,
                                      "evidence": {k: asdict(v) for k, v in r.evidence}}
                           for r in receipts},
        "lanes": scores, "advantage_rows": advantages,
        "wall_seconds": round(time.monotonic() - started, 4),
    }
    if mode == "option_collect":
        shard["family_coverage_counts"] = family_coverage_counts(advantages)
        for r in advantages:
            shard["gate1_receipts"][r["branch_id"]]["fork"] = _fork_identity(r)
    validate_shard(shard)
    return shard


_ENV_FIELDS = ("v30_profile", "v30_calibration", "entry_mode", "starting_rage", "armor_mode",
               "s6_empirical_armor", "s6_per_target_background", "legacy_coupled_ticks",
               "require_s6_fixture", "r1c_empirical_armor")


def _build_identity(build):
    return (native_build_hash(build.request, build.dynamic.to_wire(),
                              build.route_gates.to_wire() if build.route_gates else None),
            build.dynamic.content_sha256)


@lru_cache(maxsize=32)
def _expected_scene(sid, env_json):
    return build_scene(sid, **json.loads(env_json))


@lru_cache(maxsize=256)
def _realized_identity(sid, env_json, shift):
    build = _expected_scene(sid, env_json).build
    return _build_identity(_shift_summons(build, shift) if shift else build)


def _fork_identity(row):
    return {k: row[k] for k in ("press", "substep", "visible_digest", "option_id", "proposal")}


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _validate_forks(shard):
    rows, receipts = shard["advantage_rows"], shard["gate1_receipts"]
    if not rows or set(receipts) != {f"branch_{i}" for i in range(len(rows) + 1)}:
        raise ValueError("missing option branch evidence")
    entries = defaultdict(dict)
    deltas = ("delta_damage", "delta_duration_ms", "delta_dps", "delta_boss_damage",
              "delta_damage_2gcd", "delta_damage_2swing")
    for index, row in enumerate(rows, 1):
        branch, variant = row["branch_id"], row["option_id"]
        entry = entries[row["press"], row["substep"]]
        if (branch != f"branch_{index}" or variant in entry
                or receipts[branch]["fork"] != _fork_identity(row)
                or row["intervention"] != ("EXPERT_DELEGATE" if variant == "DELEGATE" else variant)
                or row["seed"] != shard["seed"] or row["scenario_id"] != shard["scenario_id"]
                or row["event"] != "OPTION_ENTRY" or row["prefix_verified"] is not True
                or row["accepted"] is not True or len(row["visible_digest"]) != 64
                or not row["visible_features"] or not all(_number(v) for v in row["visible_features"].values())
                or not all(_number(row[k]) for k in deltas) or abs(row["delta_dps"]) > 1e7
                or variant == "WAIT" and row["proposal"] is not None
                or variant == "DELEGATE" and row["proposal"] != row["base_action"]
                or variant == "REFERENCE_POLICY" and (row["proposal"] != row["reference_action"]
                    or row["changed"] or any(row[k] for k in deltas))):
            raise ValueError("unverified or duplicate option replay")
        entry[variant] = row
    budget = shard["config"]["max_entries"]
    if budget is not None and len(entries) > budget:
        raise ValueError("option collection exceeds budget")
    for entry in entries.values():
        first = next(iter(entry.values()))
        offered = first["offered_options"]
        common = ("wave", "time_ms", "visible_digest", "visible_features", "legal_actions",
                  "base_action", "reference_action", "offered_options")
        if (not offered or len(offered) != len(set(offered))
                or any(v.split("_")[0] not in ("O1", "O2", "O3", "O4", "O5") for v in offered)
                or set(entry) != {"REFERENCE_POLICY", "DELEGATE", "WAIT", *offered}
                or any(row[k] != first[k] for row in entry.values() for k in common)):
            raise ValueError("incomplete option entry or inconsistent prefix")
    if family_coverage_counts(rows) != shard["family_coverage_counts"]:
        raise ValueError("incorrect option coverage")


def _validate_diagnostics(row, *, v30_binary, with_options):
    actions, skills, interventions = row["actions"], row["skill_damage"], row["interventions"]
    casts, rage = row["ww_casts"], row["rage_metrics"]
    factors = {"H1", "H3a", "H3b_ww", "H3b_cleave"}
    options = {"O1", "O2", "O3", "O4", "O5", "WAIT"} if with_options else set()
    if (type(row["switcher_transitions"]) is not int or row["switcher_transitions"] < 0
            or not set(_ACTIONS) <= actions.keys()
            or set(skills) != set(_SKILLS.values()) | {"Melee", "Other"}
            or set(row["gcd_idle_breakdown_ms"]) != set(_IDLE)
            or set(interventions) != factors | options
            or not isinstance(casts, list) or row["ww_diagnostics"] != ww_diagnostics(casts)
            or not math.isclose(row["ww_diagnostics"]["total_damage"], skills["Whirlwind"])
            or (rage is not None) != v30_binary
            or v30_binary and not {"gained", "spent", "lost_to_cap", "lost_to_stance", "decay"} <= rage.keys()
            or any(not isinstance(k, str) or not _number(v) or v < 0
                   for mapping in (actions, skills, row["gcd_idle_breakdown_ms"], rage or {}, *interventions.values())
                   for k, v in mapping.items())):
        raise ValueError("invalid Phase 2 reducer diagnostics")
    for key, counts in interventions.items():
        if (counts["accepted"] != counts["accepted_native_submissions"]
                or key in options and counts["entries"] > counts["eligible"]
                or counts["accepted"] + counts["waits_acknowledged"] > counts["changed"]
                or counts["changed"] > counts["eligible"]):
            raise ValueError("inconsistent intervention counters")
    for cast in casts:
        if (not all(_number(cast[k]) for k in ("effective_targets", "total_damage", "primary_damage",
                                               "secondary_damage", "hits", "positive_hits", "overkill"))
                or not math.isclose(cast["total_damage"], cast["primary_damage"] + cast["secondary_damage"])):
            raise ValueError("invalid Whirlwind cast")


def validate_shard(shard):
    """Reject incomplete, mixed or internally inconsistent results before publication."""
    try:
        _validate_shard(shard)
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError(f"malformed or incomplete Phase 2 shard ({exc})") from exc


validate_phase2_shard = validate_shard


def _validate_shard(shard):
    sid, seed, mode, cfg = (shard[k] for k in ("scenario_id", "seed", "mode", "config"))
    _eval_seed(seed)
    if (shard["schema"] != SCHEMA or mode not in MODES or sid not in SCENARIOS
            or shard["gate1"] != "PASS" or shard["technical_invalids"] != 0
            or shard["initial_stock"] != STOCK or len(shard["gate1_receipts"]) < 2):
        raise ValueError("invalid Phase 2 identity or Gate 1")
    env_json = json.dumps({k: cfg[k] for k in _ENV_FIELDS}, sort_keys=True, allow_nan=False)
    scene = _expected_scene(sid, env_json)
    binary = verify_bridge_sha256(shard["bridge_sha256"], require_v30=_requires_v30(scene))
    calibration = scene.build.dynamic.track_a_v30_calibration
    active = v30_active(calibration)
    gear = scene.build.player["equipment"]["items"]
    grants = profile_for("contra").capability_permissions({i: gear[i-1]["id"] for i in (13, 14)})
    if (shard["build_hash"] != _realized_identity(sid, env_json, 0)[0]
            or shard["model_hash"] != scene.model_hash or shard["initial_cooldown_offsets_ms"] != scene.history
            or shard["background_mode"] != scene.background_mode or shard["armor_mode"] != scene.build.armor_mode
            or shard["permissions"] != grants):
        raise ValueError("Phase 2 scenario inputs differ from the declared configuration")
    names = {name for name, _ in _specs(mode, sid, cfg["base"], cfg["h3b_ww"], cfg["h3b_cleave"],
                                        cfg["ww_reserve_window_ms"])}
    if mode == "option_collect":
        names = {"branch_0"}
        _validate_forks(shard)
    elif set(shard["gate1_receipts"]) != names or shard["advantage_rows"]:
        raise ValueError("missing Gate 1 lane or unexpected option forks")
    if set(shard["lanes"]) != names:
        raise ValueError("incomplete Phase 2 panel")
    for receipt in shard["gate1_receipts"].values():
        pulls = receipt["pulls_ms"]
        if (len(pulls) != len(scene.waves) or pulls[0] != 0
                or any(type(t) is not int for t in pulls)
                or any(b <= a for a, b in zip(pulls, pulls[1:]))):
            raise ValueError("invalid wave unlocks")
        shift = pulls[1] - scene.waves[1]["route_start_ms"] if sid == "R1-C" else 0
        if (receipt["track_a_v30_active"] is not active
                or (receipt["realized_build_hash"], receipt["realized_dynamic_digest"])
                != _realized_identity(sid, env_json, shift)):
            raise ValueError("inconsistent native calibration or realized build")
        evidence = receipt["evidence"]
        if (receipt["observations"] < 1 or evidence.keys() != grants.keys()
                or receipt["readiness_checks"] != sum(evidence[f"trinket_slot_{i}"]["ready"] for i in (13, 14))):
            raise ValueError("incomplete native capability evidence")
        for k, e in evidence.items():
            if not (0 <= e["accepted"] <= e["eligible"] <= e["ready"] <= receipt["observations"]
                    and (not e["eligible"] or grants[k])
                    and (k not in STOCK or e["quantity_remaining"] == STOCK[k] - e["accepted"])):
                raise ValueError("invalid native activation counts")
    for name, row in shard["lanes"].items():
        receipt = shard["gate1_receipts"][name]
        _validate_diagnostics(row, v30_binary=binary == "v30",
                              with_options=mode == "option_collect" or name.startswith("P2_full_"))
        if (not row["clear"] or not row["completed"] or row["technical_invalids"]
                or row["track_a_v30_active"] is not active
                or row["sweeping_strikes_cost"] != effective_sweeping_cost(calibration)
                or any(row[k] != receipt[k] for k in ("pulls_ms", "realized_build_hash", "realized_dynamic_digest"))
                or row["pulls_ms"][1:] != [c["unlock_ms"] for c in row["carry"]]
                or any(n["accepted"] != len(row["activation_ms"].get(k, ()))
                       for k, n in receipt["evidence"].items())
                or row["duration_ms"] <= 0 or row["owner_macro"] != receipt["owner_macro"]
                or not math.isclose(row["dps"], 1000 * row["total_damage"] / row["duration_ms"])
                or not math.isclose(sum(row["skill_damage"].values()), row["total_damage"])
                or not math.isclose(sum(row[k] for k in DAMAGE_SPLIT), row["total_damage"])
                or len(row["ww_casts"]) != row["actions"]["whirlwind"]
                or sum(row["gcd_idle_breakdown_ms"].values()) != row["actions"]["gcd_idle_ms"]
                or any(e["accepted"] != row["actions"][k] for k, e in receipt["evidence"].items())):
            raise ValueError(f"inconsistent native score or diagnostics for {name}")
    json.dumps(shard, allow_nan=False)


DAMAGE_SPLIT = ("boss_damage", "required_add_damage", "censored_add_damage")


def _averages(rows):
    return {k: fmean(r.get(k, 0) for r in rows) for k in sorted(set().union(*rows))}


def _section(panel, scenarios, seeds):
    shards = [panel[s][k] for s in scenarios for k in seeds]
    lanes = list(shards[0]["lanes"])
    if any(set(r["lanes"]) != set(lanes) for r in shards):
        raise ValueError("scenarios have different treatment arms")
    references = [k for k in BASELINES if k in lanes]
    if not references:
        references = [k for k in lanes if k.endswith("_H10_H3a0_H3b0")]
    if not references:
        references = [next(k for k in lanes if k.startswith(expert + "_"))
                      for expert in ("cat", "contra")] if shards[0]["mode"] == "diag_2x2" else [lanes[0]]
    series = {lane: [fmean(panel[s][k]["lanes"][lane]["dps"] for s in scenarios)
                     for k in seeds] for lane in lanes}
    result = {}
    for lane in lanes:
        rows = [shard["lanes"][lane] for shard in shards]
        casts = [cast for r in rows for cast in r["ww_casts"]]
        interventions = sorted(set().union(*(r["interventions"] for r in rows)))
        result[lane] = {
            **{f"mean_{k}": fmean(r[k] for r in rows)
               for k in ("total_damage", "duration_ms", "switcher_transitions", *DAMAGE_SPLIT)},
            "mean_dps": fmean(series[lane]),
            "pooled_dps": 1000 * sum(r["total_damage"] for r in rows) / sum(r["duration_ms"] for r in rows),
            "actions": _averages([r["actions"] for r in rows]),
            "skill_damage": _averages([r["skill_damage"] for r in rows]),
            "gcd_idle_breakdown_ms": _averages([r["gcd_idle_breakdown_ms"] for r in rows]),
            "rage_metrics": _averages([r["rage_metrics"] for r in rows]) if rows[0]["rage_metrics"] else None,
            "ww_per_cast": {k: fmean(c[k] for c in casts) if casts else None
                            for k in ("effective_targets", "total_damage", "primary_damage", "secondary_damage")},
            "interventions": {k: _averages([r["interventions"].get(k, {}) for r in rows])
                              for k in interventions},
            "paired": {},
        }
    for lane, row in result.items():
        for baseline in references:
            other = result[baseline]
            row["paired"][baseline] = {
                **_paired(series[lane], series[baseline]),
                "skill_damage_delta": {k: v - other["skill_damage"].get(k, 0)
                                       for k, v in row["skill_damage"].items()},
                **{f"shortfall_{pct}pct": row["mean_dps"] - (1 + pct / 100) * other["mean_dps"]
                   for pct in (6, 10)},
            }
    section = {"scenarios": list(scenarios), "seed_count": len(seeds), "lanes": result}
    if shards[0]["mode"] == "ablation_h1_h3":
        section["factorial"] = _factorial_contrasts(series)
    return section


def _factorial_contrasts(series):
    """Paired marginal effects, averaged over the other two factors per seed."""
    cells = defaultdict(dict)
    for name, values in series.items():
        prefix, code = name.rsplit("_H1", 1)
        cells[prefix][tuple(map(int, code.replace("_H3a", "").replace("_H3b", "")))] = values
    effects, output = {}, {}
    for prefix, runs in cells.items():
        effects[prefix] = {}
        for j, key in enumerate(("H1", "H3a", "H3b")):
            pairs = [(values, runs[flags[:j] + (0,) + flags[j+1:]])
                     for flags, values in runs.items() if flags[j]]
            effects[prefix][key] = [fmean(on[i] - off[i] for on, off in pairs)
                                    for i in range(len(pairs[0][0]))]
    for prefix, row in effects.items():
        base = next(b for b in BASES if prefix.startswith(b + "_"))
        output[prefix] = {
            key: {"effect": _paired(values, [0.] * len(values)),
                  "interaction_vs_native": _paired(values, effects[base + "_Native"][key])}
            for key, values in row.items()}
    return output


def _simultaneous(panel, sections, seeds):
    """One-sided simultaneous bounds using the largest centered bootstrap error.

    Each draw uses one common set of seed indexes for every scenario, both
    target percentages and all four baselines, separately for each policy.
    """
    result = {}
    for lane in MATRIX:
        errors = [0.] * BOOTSTRAP_DRAWS
        cells = []
        for sid, section in sections.items():
            for ref, pair in section["lanes"][lane]["paired"].items():
                if ref == lane:
                    continue
                for pct in (6, 10):
                    key = f"shortfall_{pct}pct"
                    deltas = [panel[sid][k]["lanes"][lane]["dps"]
                              - (1 + pct / 100) * panel[sid][k]["lanes"][ref]["dps"] for k in seeds]
                    cells.append((sid, ref, pct, pair, key))
                    if len(seeds) > 1:
                        for i, sample in enumerate(_resamples(len(seeds))):
                            mean = fmean(map(deltas.__getitem__, sample))
                            errors[i] = max(errors[i], mean - pair[key])
        radius = sorted(errors)[math.ceil(0.95 * BOOTSTRAP_DRAWS) - 1]
        for _, _, _, pair, key in cells:
            pair[key + "_simultaneous_lower95"] = pair[key] - radius
        result[lane] = {}
        for pct in (6, 10):
            sid, ref, _, pair, key = min((c for c in cells if c[2] == pct), key=lambda c: c[3][c[4]])
            result[lane][str(pct)] = {"scenario": sid, "baseline": ref, "worst_delta": pair[key],
                                      "lower95": pair[key] - radius}
    return result


def reduce_phase2_shards(shards):
    panel, inputs = defaultdict(dict), {}
    identity = None
    for shard in shards:
        validate_shard(shard)
        sid, seed = shard["scenario_id"], shard["seed"]
        common = {k: shard[k] for k in ("bridge_sha256", "mode", "config")}
        if identity is None:
            identity = common
        binding = {k: shard[k] for k in ("build_hash", "model_hash", "initial_cooldown_offsets_ms",
                                         "armor_mode", "background_mode", "permissions")}
        if common != identity or inputs.setdefault(sid, binding) != binding or seed in panel[sid]:
            raise ValueError("duplicate shard or mixed experiment inputs")
        panel[sid][seed] = shard
    if not panel:
        raise ValueError("empty Phase 2 panel")
    seeds = sorted(next(iter(panel.values())))
    if any(sorted(rows) != seeds for rows in panel.values()):
        raise ValueError("unpaired Phase 2 seeds")
    sections = {sid: _section(panel, [sid], seeds) for sid in SCENARIOS if sid in panel}
    summary = {"schema": "track_a_phase2_summary/v1", **identity, "gate1": "PASS",
               "technical_invalids": 0, "seeds": seeds, "shard_count": len(seeds) * len(panel),
               "inputs": inputs, "scenarios": sections, "panels": {},
               "statistics": {"bootstrap_draws": BOOTSTRAP_DRAWS, "bootstrap_seed": BOOTSTRAP_SEED,
                              "ci95": "paired whole-seed percentile bootstrap",
                              "p_value": "two-sided exact sign test excluding ties",
                              "shortfall": "policy DPS minus scaled baseline DPS",
                              "smoke_only": len(seeds) < 2}}
    if identity["mode"] == "option_collect":
        summary["advantage_rows"] = [r for sid in sections for k in seeds
                                     for r in panel[sid][k]["advantage_rows"]]
        summary["family_coverage_counts"] = family_coverage_counts(summary["advantage_rows"])
    if identity["mode"] != "diag_2x2":
        for name, subset in PANELS.items():
            if set(subset) <= panel.keys():
                summary["panels"][name] = _section(panel, subset, seeds)
    if identity["mode"] == "phase2_matrix":
        summary["simultaneous"] = _simultaneous(panel, sections, seeds)
    return summary
