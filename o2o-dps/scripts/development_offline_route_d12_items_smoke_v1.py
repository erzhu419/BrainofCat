"""Spent-seed item diagnostics; native source decisions stay unchanged.

Run on a Linux compute node after freezing the independent native-inventory
baseline authority. Only item receipts, a few readiness checkpoints and counts
return to the caller; no observations or full endpoint arrays are exported.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from dataclasses import dataclass
import json
import multiprocessing
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Iterator, Mapping, Sequence
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.cat_fury_full_policy_readiness_v4 import CatFuryFullPolicyAdapterV4
from o2o_dps.contra260817_fury_full_policy_v3 import Contra260817FuryFullPolicyAdapterV3
from o2o_dps.fury_runtime_bound_deployed_contra_raid_b_v1 import RuntimeBoundContraRaidBAdapterV1
from o2o_dps.offline_route_authority_runtime_v1 import restore_native_route_case_authority_v1
from o2o_dps.offline_route_baseline_program_v1 import ImportedBaselineWaveProgramSessionV1
from o2o_dps.offline_route_campaign_profile_v1 import D12_BASELINE_PROFILE, D12_RERANK_PROFILE
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d12_smoke_v1 as smoke

NATIVE_ITEMS_AUTHORITY_FILENAME = "d900-d12-native-inventory-baselines-campaign-authority-v1.json"
FROZEN_NOMINEE_ID = "d12-g3-fragment-candidate-0096"
ITEM_IDS = (23041, 22954)


@dataclass(frozen=True)
class _ItemsSmokeContextV1:
    args: argparse.Namespace
    base: Any
    manifests: tuple[Mapping[str, Any], ...]
    successor_wave_id: str
    successor_horizon_ms: int


_ITEMS_SMOKE_CONTEXT_V1: _ItemsSmokeContextV1 | None = None


def items_smoke_manifests_v1(selection: Mapping[str, Any],
        old_authority: Mapping[str, Any], new_authority: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Use the already-frozen nominee, old Cat, and all corrected sources."""
    nominee = selection["selection_receipt"]["frozen_candidate"]
    if nominee["candidate_id"] != FROZEN_NOMINEE_ID:
        raise ValueError("item smoke requires the original frozen D12 0096 nominee")
    old = old_authority["selection_contract"]["candidate_manifests"]
    new = new_authority["selection_contract"]["candidate_manifests"]
    old_cat = next(row for row in old if row["candidate_id"] == "d12-full-source::CAT")
    corrected = [next(row for row in new
        if row["candidate_id"] == f"d12-native-inventory-full-source::{baseline}")
        for baseline in ("CAT", "CONTRA_NEW", "CONTRA_DEPLOYED")]
    return tuple(deepcopy(row) for row in (nominee, old_cat, *corrected))


@contextmanager
def observe_raw_source_items_v1(calls: list[dict[str, Any]]) -> Iterator[None]:
    """Transparent, worker-local taps before item sinks are translated."""
    checkpoint: list[int | None] = [None]
    original_call = ImportedBaselineWaveProgramSessionV1.__call__

    def source_call(self: Any, observation: Any, available: Any) -> Any:
        checkpoint[0] = observation.visibility_cutoff_ms
        return original_call(self, observation, available)

    def tapped_propose(original: Any) -> Any:
        def propose(self: Any, *args: Any, **kwargs: Any) -> Any:
            decision = original(self, *args, **kwargs)
            for sink in decision.raw_sink_order:
                if sink.channel == "item":
                    calls.append({"state_time_ms": checkpoint[0], "api": sink.operation,
                                  "value": sink.value, "source_ref": sink.source_ref})
            return decision
        return propose

    with ExitStack() as stack:
        stack.enter_context(patch.object(ImportedBaselineWaveProgramSessionV1, "__call__", source_call))
        for adapter in (CatFuryFullPolicyAdapterV4, Contra260817FuryFullPolicyAdapterV3,
                        RuntimeBoundContraRaidBAdapterV1):
            stack.enter_context(patch.object(adapter, "propose", tapped_propose(adapter.propose)))
        yield


def compact_items_diagnostic_v1(*, endpoint: Mapping[str, Any], outcome: Any,
        observations: Sequence[Any], wave_audits: Mapping[str, Any], successor_wave_id: str,
        successor_horizon_ms: int, raw_source_calls: Sequence[Mapping[str, Any]],
        **_unused: Any) -> dict[str, Any]:
    unlock = endpoint["actual_gate_unlock_ms"]
    accepted_items = []
    for receipt in outcome.receipts:
        if receipt.get("kind") != "OPTIONAL_OFF_GCD_EXECUTED":
            continue
        action = receipt.get("action", {})
        if action.get("item_id") in ITEM_IDS:
            at = receipt["state_time_ms"]
            accepted_items.append({"item_id": action["item_id"], "state_time_ms": at,
                "relative_to_successor_ms": at - unlock, "decision_index": receipt.get("decision_index"),
                "wave_phase": "successor" if at >= unlock else "predecessor",
                "route_owned": action["item_id"] == 22954})
    readiness = {}
    for item_id in ITEM_IDS:
        points = [{"state_time_ms": observation.visibility_cutoff_ms,
                   "ready_in_ms": action.ready_in_ms, "legal": action.legal}
                  for observation, actions in observations for action in actions
                  if action.action.item_id == item_id]
        successor = [point for point in points if point["state_time_ms"] >= unlock]
        legal = [point for point in successor if point["legal"]]
        readiness[str(item_id)] = {
            "observed_checkpoint_count": len(points),
            "first_checkpoint": points[0] if points else None,
            "first_successor_checkpoint": successor[0] if successor else None,
            "first_successor_legal_checkpoint": legal[0] if legal else None,
            "successor_legal_checkpoint_count": len(legal),
            "minimum_successor_ready_in_ms": min((point["ready_in_ms"] for point in successor), default=None),
        }
    kinds = Counter(receipt["kind"] for receipt in outcome.receipts
                    if receipt.get("state_time_ms", -1) >= unlock)
    duration = endpoint["route_terminal"]["elapsed_ms"] - unlock
    source_calls = [{**row, "relative_to_successor_ms": row["state_time_ms"] - unlock}
                    for row in raw_source_calls]
    fallback = next((row["domain_fallback_calls"]
        for row in wave_audits.get(successor_wave_id, ())
        if row["kind"] == "ROUTE_WAVE_SESSION_DIAGNOSTIC"), None)
    return {"accepted_item_events": accepted_items,
            "accepted_item_count_by_id": dict(Counter(str(row["item_id"]) for row in accepted_items)),
            "raw_source_item_call_count": len(source_calls), "raw_source_item_calls": source_calls[:16],
            "raw_source_item_calls_truncated": len(source_calls) > 16,
            "item_readiness": readiness, "successor_accepted_gcd_count": kinds["TERMINAL_GCD"],
            "successor_accepted_queue_set_count": kinds["QUEUE_SET"],
            "successor_accepted_off_gcd_count": kinds["OPTIONAL_OFF_GCD_EXECUTED"],
            "successor_domain_fallback_calls": fallback, "successor_duration_ms": duration,
            "successor_horizon_ms": successor_horizon_ms,
            "successor_endpoint_within_horizon": 0 <= duration <= successor_horizon_ms}


def _run_items_smoke_lane_index_v1(index: int) -> dict[str, Any]:
    context = _ITEMS_SMOKE_CONTEXT_V1
    if context is None:
        raise RuntimeError("fork item smoke context is not initialized")
    manifest = context.manifests[index]
    candidate_id = manifest["candidate_id"]
    diagnostic: dict[str, Any] = {}
    raw_calls: list[dict[str, Any]] = []

    def capture(**kwargs: Any) -> None:
        if kwargs["endpoint"]["technical_valid"] is not True:
            return
        diagnostic.update(compact_items_diagnostic_v1(
            successor_wave_id=context.successor_wave_id, successor_horizon_ms=context.successor_horizon_ms,
            raw_source_calls=raw_calls, **kwargs))

    started = perf_counter()
    smoke._smoke_progress_v1("D12_ITEMS_SMOKE_LANE_STARTED", candidate_id)
    try:
        with observe_raw_source_items_v1(raw_calls):
            row = native._run_lane_v1(args=context.args, base_compiled=context.base,
                                     manifest=manifest, diagnostic_callback=capture)
        if row["technical_valid"] is not True:
            raise RuntimeError(f"native item smoke invalid: {row.get('technical_invalid_reason')}: "
                               f"{row.get('replay_invalid_reason')}")
        if index >= 1 and (diagnostic["successor_accepted_gcd_count"] < 1
                           or diagnostic["successor_domain_fallback_calls"] != 0):
            raise RuntimeError("source item smoke requires an accepted GCD and zero domain fallback")
        lane = {**smoke.compact_endpoint_v1(row), **diagnostic,
                "wall_seconds": round(perf_counter() - started, 3)}
        smoke._smoke_progress_v1("D12_ITEMS_SMOKE_LANE_COMPLETE", candidate_id,
            accepted_item_events=lane["accepted_item_events"], wall_seconds=lane["wall_seconds"])
        return lane
    except Exception as error:
        smoke._smoke_progress_v1("D12_ITEMS_SMOKE_LANE_FAILED", candidate_id,
            error=str(error)[-400:], raw_source_item_calls=raw_calls[:8])
        raise RuntimeError(f"native item smoke candidate {candidate_id} failed: {error}") from error


def run_items_smoke_lanes_v1(args: argparse.Namespace, base: Any,
        manifests: Sequence[Mapping[str, Any]], *, successor_wave_id: str,
        successor_horizon_ms: int) -> list[dict[str, Any]]:
    global _ITEMS_SMOKE_CONTEXT_V1
    _ITEMS_SMOKE_CONTEXT_V1 = _ItemsSmokeContextV1(
        args, base, tuple(manifests), successor_wave_id, successor_horizon_ms)
    try:
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
            futures = [pool.submit(_run_items_smoke_lane_index_v1, index) for index in range(len(manifests))]
            return [future.result() for future in futures]
    finally:
        _ITEMS_SMOKE_CONTEXT_V1 = None


def run_native_items_smoke_on_node_v1() -> dict[str, Any]:
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    read = lambda filename: json.loads((results / filename).read_text(encoding="utf-8"))
    nominee_authority = read(D12_RERANK_PROFILE.authority_filename)
    selection = read(D12_RERANK_PROFILE.selection_output_filename)
    old = read(D12_BASELINE_PROFILE.authority_filename)
    new = read(NATIVE_ITEMS_AUTHORITY_FILENAME)
    if any(authority["native_route_case"] != nominee_authority["native_route_case"] for authority in (old, new)):
        raise ValueError("item smoke native build, predecessor or incoming route state differs")
    manifests = items_smoke_manifests_v1(selection, old, new)
    args = smoke.smoke_args_v1(results / D12_RERANK_PROFILE.authority_filename, nominee_authority)
    args.expected_lane_count = len(manifests)
    base = restore_native_route_case_authority_v1(nominee_authority["native_route_case"])
    lanes = run_items_smoke_lanes_v1(args, base, manifests,
        successor_wave_id=base.route_program.cells[1].wave_id,
        successor_horizon_ms=base.route_gates.gates[-1].successor_horizon_ms)
    return {"status": "D12_SPENT_SEED_NATIVE_ITEM_DIAGNOSTIC_COMPLETE",
            "simulator_seed": smoke.SPENT_SEED, "teammate_seed": smoke.SPENT_SEED + 100_000,
            "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False,
            "maximum_parallel_lanes": 4, "source_skill_sequence_modified": False,
            "technical_invalid_lane_count": 0, "lanes": lanes}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-worker", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(run_native_items_smoke_on_node_v1(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
