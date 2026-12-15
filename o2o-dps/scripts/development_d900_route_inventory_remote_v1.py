"""Stage the compact D6 route inventory and inspect adjacent d900 waves.

The Chronicle gzip remains on the shared server filesystem.  Only a compact
JSON projection of the selected route neighborhood is printed locally.
"""

from __future__ import annotations

import json
from pathlib import Path
import shlex
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.development_d900_v6_followup_plan_v1 import PYTHON, STAGE5
from scripts.development_offline_wave_policy_d900_d2_remote_v1 import RUNTIME


NODE = "node004"
FOCAL_GUID = "0x0000000000576754"
SELECTED_ORDINALS = (69, 70)


def main() -> None:
    sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
    import scheduler  # type: ignore[import-not-found]

    target = scheduler._ssh_target_for_node(NODE)
    source = ROOT / "o2o_dps/offline_route_wave_inventory_v1.py"
    subprocess.run(
        [
            "rsync",
            "--archive",
            "--no-owner",
            "--no-group",
            "--no-perms",
            "-e",
            scheduler._ssh_rsync_shell_for_node(NODE),
            str(source),
            f"{target}:{RUNTIME}/o2o_dps/",
        ],
        check=True,
        timeout=120,
    )
    code = f"""
import json
from o2o_dps.chronicle_external_compact_target_reducer_v1 import reduce_external_team_wave_record
from o2o_dps.offline_team_wave_policy_v1 import load_offline_team_wave_record_v1
from o2o_dps.offline_route_wave_inventory_v1 import build_route_wave_inventory_v1
d = build_route_wave_inventory_v1({STAGE5!r}, focal_player_guid={FOCAL_GUID!r})
selected = []
for row in d["waves"]:
    if row["encounter_ordinal"] not in {set(SELECTED_ORDINALS)!r}:
        continue
    reduction = reduce_external_team_wave_record(
        {STAGE5!r},
        instance_id=row["instance_id"],
        encounter_id=row["encounter_id"],
        wave_id=row["wave_id"],
    )
    record = load_offline_team_wave_record_v1({STAGE5!r}, wave_id=row["wave_id"])
    exact_trace_actor_guids = sorted(
        player["player"]["guid"]
        for player in record["players"]
        if player.get("exact_trace_indices")
    )
    target_evidence = []
    for target in reduction["hostile_targets"]:
        incoming = target["incoming_damage"]
        healing = target["healing_received"]
        target_evidence.append({{
            "target_guid": target["target_guid"],
            "activity": target["activity"],
            "death": target["death"],
            "overkill_adjusted_positive_damage": incoming[
                "overkill_adjusted_effective_damage"
            ],
            "positive_healing_received": healing["positive_sum"],
        }})
    selected.append({{
        "encounter_ordinal": row["encounter_ordinal"],
        "wave_ordinal": row["wave_ordinal"],
        "encounter_id": row["encounter_id"],
        "wave_id": row["wave_id"],
        "status": row["status"],
        "source_observed_window": row["source_observed_window"],
        "observed_duration_ms": row["observed_duration_ms"],
        "focal": row["focal"],
        "enemy_target_guids": row["distinct_voting_enemy_target_guids"],
        "actions": [{{
            "ordinal": action["ordinal"],
            "at_ms": action["at_ms"],
            "action_key": action["action_key"],
            "lane": action["lane"],
            "target_guid": action["voting_enemy_target_guid"],
        }} for action in row["focal_controllable_start_actions"]],
        "resource_candidates": row["long_cooldown_or_item_candidates"],
        "exact_trace_actor_guids": exact_trace_actor_guids,
        "compact_target_evidence": target_evidence,
    }})
print(json.dumps({{
    "schema": "development_d900_route_inventory_remote_projection/v1",
    "node": {NODE!r},
    "stage5": {STAGE5!r},
    "focal_guid": {FOCAL_GUID!r},
    "inventory_summary": d["summary"],
    "selected_waves": selected,
    "contracts": d["contracts"],
}}, ensure_ascii=False, separators=(",", ":")))
"""
    command = (
        f"cd {shlex.quote(RUNTIME)} && "
        f"{shlex.quote(PYTHON)} -c {shlex.quote(code)}"
    )
    rc, stdout, stderr = scheduler.run_on(
        NODE, command, timeout=300, check=False
    )
    if rc != 0:
        raise RuntimeError(
            f"remote route inventory failed (rc={rc}): {stderr[-2000:]}"
        )
    result = json.loads(stdout.strip().splitlines()[-1])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
