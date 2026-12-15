"""Paired inference and retrospective calibration for the frozen Track A lanes."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
import math
from random import Random
from statistics import fmean, quantiles, stdev
from typing import Iterable

from .track_a_mvp_scenarios_v1 import load_mvp_scenarios_v1

SKILLS = ("Slam", "Whirlwind", "Sweeping Strikes", "Cleave", "Heroic Strike", "Execute", "Melee")
METRICS = ("dps", "total_damage")
BOOTSTRAP_DRAWS = 4096
BOOTSTRAP_SEED = 714493


def _assumptions(scenarios):
    from .track_a_phase1_environment_v1 import OPENING_RAGE, PRESS_MS

    notes = [
        f"Each scenario starts at {OPENING_RAGE:g} rage. Policies act every {PRESS_MS} ms.",
        "M_O uses v29 paired opener trials on synthetic packs to estimate DP values. "
        "Those trials use a separate seed.",
        "M_E leaves timing with the native micro policy for resources without an expert stream.",
        "The frozen historical build registry has incomplete coverage of item effects for "
        "55127, 55131 and 23073 and enchant 2485. Absolute v29 calibration remains approximate.",
        "Background raid damage excludes the focal player. Per-target pacing estimates use "
        "the logged lifetimes and raid damage trajectory.",
        "GCD idle time and time at the rage cap are sampled on policy presses. Reported rage "
        "waste measures stance-switch loss. The bridge does not expose all overcap losses.",
    ]
    if any(s.startswith("R") for s in scenarios):
        notes.append("Each route runs in one v29 session. Policies and Execute use native rage. "
                     "Auras, swings and procs continue across gaps. Each successor's opening cohort "
                     "unlocks together. Later boss summons follow the nominal route clock.")
    if "R1-A" in scenarios:
        notes.append("R1-A uses Narcissly's N_boss gear with trinkets [23206, 23041] for all five waves.")
    return notes


def _ratio(value, reference):
    return value / reference if reference else None


def _shares(skill_totals, damage):
    return {k: 100 * skill_totals[k] / damage if damage else 0.0 for k in SKILLS}


def _observed(scenarios):
    totals = defaultdict(float)
    for scenario in scenarios:
        for wave in scenario["waves"]:
            for row in wave["focal_skill_damage"]:
                totals[row["name"]] += row["damage"]
    damage = sum(s["focal_damage"] for s in scenarios)
    return {"dps": fmean(s.get("focal_dps", 1000 * s["focal_damage"] / s["duration_ms"])
                         for s in scenarios),
            "total_damage": damage / len(scenarios), "skill_shares_pct": _shares(totals, damage)}


@lru_cache(maxsize=1)
def _resamples(size):
    # Reuse the same seed-index draws for both metrics, all lanes and both baselines.
    rng = Random(BOOTSTRAP_SEED)
    return tuple(rng.choices(range(size), k=size) for _ in range(BOOTSTRAP_DRAWS))


def _paired(values, reference):
    deltas = [v - r for v, r in zip(values, reference, strict=True)]
    delta = fmean(deltas)
    wins, losses = sum(d > 0 for d in deltas), sum(d < 0 for d in deltas)
    n = wins + losses
    # Conditional exact two-sided binomial sign test omits tied pairs.
    tail = sum(math.comb(n, k) for k in range(min(wins, losses) + 1))
    p = min(1.0, 2 * tail / (1 << n))
    if min(deltas) == max(deltas):
        ci = [delta, delta]
    else:
        means = (fmean(map(deltas.__getitem__, indices)) for indices in _resamples(len(deltas)))
        cuts = quantiles(means, n=40, method="inclusive")
        ci = [cuts[0], cuts[-1]]
    return {"mean_delta": delta, "delta_pct": _ratio(100 * delta, fmean(reference)),
            "ci95": ci, "wins": wins, "ties": len(deltas) - n, "losses": losses, "p_value": p}


def _section(panels, scenarios, seeds, lanes, fixture):
    # For overall inference, sample a whole seed block, preserving all five
    # scenarios and both policies within it. Each scenario gets equal weight.
    shards = [panels[s][k] for s in scenarios for k in seeds]
    observed = _observed([fixture[s] for s in scenarios])
    seconds = [r["wall_seconds"] for r in shards]
    section = {"seed_count": len(seeds), "run_count_per_lane": len(shards), "observed": observed,
               "wall_seconds": {"mean": fmean(seconds), "min": min(seconds), "max": max(seconds),
                                "sum": sum(seconds)}, "lanes": {}}
    series = {lane: {metric: [fmean(panels[s][k]["lanes"][lane][metric] for s in scenarios)
                              for k in seeds] for metric in METRICS} for lane in lanes}
    for lane in lanes:
        rows = [r["lanes"][lane] for r in shards]
        result = {"clear_count": sum(r["clear"] for r in rows),
                  "completed_count": sum(r["completed"] for r in rows),
                  "technical_invalids": sum(r["technical_invalids"] for r in rows)}
        for metric, values in series[lane].items():
            result.update({f"mean_{metric}": fmean(values),
                           f"std_{metric}": stdev(values) if len(values) > 1 else 0.0,
                           f"min_{metric}": min(values), f"max_{metric}": max(values)})
        actions = sorted({action for r in rows for action in r["actions"]})
        result["actions"] = {key: fmean(r["actions"].get(key, 0) for r in rows) for key in actions}
        totals = {k: sum(r["skill_damage"].get(k, 0) for r in rows) for k in SKILLS}
        shares = _shares(totals, sum(r["total_damage"] for r in rows))
        result["skill_shares_pct"] = shares
        result["calibration"] = {
            "dps_ratio": _ratio(result["mean_dps"], observed["dps"]),
            "total_damage_ratio": _ratio(result["mean_total_damage"], observed["total_damage"]),
            "skill_share_ratios": {k: _ratio(shares[k], observed["skill_shares_pct"][k]) for k in SKILLS},
        }
        result["paired"] = {baseline: {
            metric: _paired(series[lane][metric], series[baseline][metric]) for metric in METRICS
        } for baseline in lanes[:2]}
        section["lanes"][lane] = result
    return section


def reduce_shards(shards: Iterable[dict]) -> dict:
    """Require a rectangular, validated scenario × seed × eight-lane panel."""
    from .track_a_phase1_pilot_v1 import BRIDGE_SHA256, LANES, SCENARIOS, validate_shard

    panels = defaultdict(dict)
    probes = None
    inputs = {}
    for shard in shards:
        scenario, seed = shard["scenario_id"], shard["seed"]
        if probes is None:
            probes = tuple(shard["probe_ids"])
        validate_shard(shard, scenario, seed, lanes=LANES, probes=probes)
        if scenario not in SCENARIOS or seed in panels[scenario]:
            raise ValueError(f"Unknown or duplicate Phase 1 shard {scenario}/{seed}")
        if shard["gate1"] != "PASS" or any(r["technical_invalids"] for r in shard["lanes"].values()):
            raise ValueError(f"Invalid Phase 1 result {scenario}/{seed}")
        binding = {key: shard[key] for key in (
            "execution_mode", "route_execution_mode", "build_hash", "model_hash", "initial_stock",
            "initial_cooldown_offsets_ms", "manual_sunder_masked", "permissions", "planner")}
        if inputs.setdefault(scenario, binding) != binding:
            raise ValueError(f"Mixed scenario inputs across paired seeds for {scenario}")
        panels[scenario][seed] = shard
    if not panels:
        raise ValueError("No Phase 1 shards")
    scenarios = [s for s in SCENARIOS if s in panels]
    seeds = sorted(panels[scenarios[0]])
    if any(sorted(panel) != seeds for panel in panels.values()):
        raise ValueError("Incomplete paired seed panel across scenarios")
    fixture = load_mvp_scenarios_v1()["scenarios"]
    count = len(seeds) * len(scenarios)
    return {"schema": "track_a_phase1_summary/v1", "gate1": "PASS", "technical_invalids": 0,
            "bridge_sha256": BRIDGE_SHA256, "shard_count": count, "run_count": count * len(LANES),
            "seeds": seeds, "probes": list(probes), "probe_ids": list(probes),
            "assumptions": _assumptions(scenarios),
            "statistics": {"bootstrap_draws": BOOTSTRAP_DRAWS, "bootstrap_seed": BOOTSTRAP_SEED,
                           "ci95": "paired seed bootstrap percentile",
                           "p_value": "two-sided exact sign test excluding ties",
                           "overall": "equal scenario means per paired seed, counts across all runs"},
            "scenarios": {s: {**inputs[s], **_section(panels, [s], seeds, LANES, fixture)}
                          for s in scenarios},
            "overall": _section(panels, scenarios, seeds, LANES, fixture)}


def _effect(pair):
    lo, hi = pair["ci95"]
    pct = "n/a" if pair["delta_pct"] is None else f"{pair['delta_pct']:+.2f}%"
    return (f"{pair['mean_delta']:+.1f} ({pct}) | [{lo:+.1f}, {hi:+.1f}] | "
            f"{pair['wins']}/{pair['ties']}/{pair['losses']} | {pair['p_value']:.3g}")


def render_report(summary: dict) -> str:
    stats = summary["statistics"]
    n_seeds = len(summary["seeds"])
    out = ["# Track A · Phase 1 paired pilot", "",
           f"Gate 1 {summary['gate1']} · {summary['technical_invalids']} technical invalids · "
           f"{n_seeds} paired seed{'s' if n_seeds > 1 else ''} per scenario · "
           f"L7/L8 `probe_ids` {', '.join(summary['probe_ids']) or 'off'}",
           "", "Overall DPS and damage give each scenario equal weight within a seed. "
           "Clear and completion counts cover every run. Skill shares use pooled damage.",
           f"Intervals use {stats['bootstrap_draws']:,} paired bootstrap resamples of whole seeds. "
           "Two-sided exact sign tests exclude ties. Percent changes use the baseline mean.", ""]
    if n_seeds <= 2:
        out.extend(["This small smoke panel only checks execution. Its intervals are too coarse "
                    "to establish a ranking.", ""])
    out.extend(["## Modeling assumptions", "", *(f"- {note}" for note in summary["assumptions"]), ""])
    for name, section in [("Overall", summary["overall"]), *summary["scenarios"].items()]:
        rows, obs, n = section["lanes"], section["observed"], section["run_count_per_lane"]
        timing = section["wall_seconds"]
        out.extend([f"## {name}", ""])
        if "execution_mode" in section:
            out.extend([f'`execution_mode = "{section["execution_mode"]}"`', ""])
        out.extend([f"Observed focal DPS {obs['dps']:,.1f} · damage {obs['total_damage']:,.1f} · "
                    f"shard wall time {timing['mean']:.2f}s ({timing['min']:.2f}–{timing['max']:.2f}s)", "",
                    "| Lane | DPS ± SD | Damage ± SD | Clear | Complete | DPS / observed | Damage / observed |",
                    "|---|---:|---:|---:|---:|---:|---:|"])
        for lane, row in rows.items():
            cal = row["calibration"]
            out.append(f"| {lane} | {row['mean_dps']:,.1f} ± {row['std_dps']:,.1f} | "
                       f"{row['mean_total_damage']:,.0f} ± {row['std_total_damage']:,.0f} | "
                       f"{row['clear_count']}/{n} | {row['completed_count']}/{n} | "
                       f"{cal['dps_ratio']:.3f} | {cal['total_damage_ratio']:.3f} |")
        out.extend(["", "| Lane | vs | Δ DPS | 95% CI | W/T/L | p | Δ damage | 95% CI | W/T/L | p |",
                    "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
        for lane, row in rows.items():
            for baseline, pair in row["paired"].items():
                if lane != baseline:
                    out.append(f"| {lane[:2]} | {baseline[:2]} | {_effect(pair['dps'])} | "
                               f"{_effect(pair['total_damage'])} |")
        out.extend(["", "| Damage share | " + " | ".join(SKILLS) + " |", "|---|" + "---:|" * len(SKILLS)])
        for lane, row in [("Observed", obs), *rows.items()]:
            out.append(f"| {lane} | " + " | ".join(f"{row['skill_shares_pct'][k]:.1f}%" for k in SKILLS) + " |")
        out.extend(["", "| Mean per run | " + " | ".join(k[:2] for k in rows) + " |",
                    "|---|" + "---:|" * len(rows)])
        for action in sorted({a for row in rows.values() for a in row["actions"]}):
            out.append(f"| {action} | " + " | ".join(
                f"{r['actions'].get(action, 0):.2f}" for r in rows.values()) + " |")
        out.append("")
    return "\n".join(out)
