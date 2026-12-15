"""Freeze D11 from the existing small D10 selection and confirmed-GO guides."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D6_PROFILE, D10_PROFILE, D11_PROFILE
from o2o_dps.offline_route_d11_campaign_authority_v1 import derive_d11_campaign_authority_v1
from scripts.development_offline_route_d6_remote_v1 import RESULTS_RELATIVE


def main() -> None:
    results = ROOT / RESULTS_RELATIVE
    def read(name: str):
        return json.loads((results / name).read_text(encoding="utf-8"))
    selection_name = Path(D10_PROFILE.selection_output_filename)
    selection_name = selection_name.stem + ".summary.json"
    authority = derive_d11_campaign_authority_v1(
        read(D6_PROFILE.authority_filename), read(selection_name),
        read("d900-d10-confirmed-go-groups-v1.json"),
    )
    output = results / D11_PROFILE.authority_filename
    if output.exists():
        if read(output.name) != authority:
            raise ValueError("existing frozen D11 authority differs")
    else:
        output.write_text(json.dumps(authority, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    coverage = authority["derivation_receipt"]["panel_coverage"]
    print(json.dumps({"status": "D11_AUTHORITY_FROZEN", "output": str(output),
        "candidate_counts": authority["selection_contract"]["candidate_counts"],
        "operation_families": coverage["operation_family_candidate_counts"],
        "position_edits": coverage["position_edit_candidate_counts"],
        "exact_d10_parent": coverage["seed_parent_candidate_id"],
        "selection_seed_pairs": D11_PROFILE.selection.seed_count,
        "heldout_seed_pairs": D11_PROFILE.heldout.seed_count}, ensure_ascii=False))


if __name__ == "__main__":
    main()
