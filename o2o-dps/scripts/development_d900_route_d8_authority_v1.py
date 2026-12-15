"""Freeze the D8 donor-guided two-wave authority from compact local inputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D8_PROFILE
from o2o_dps.offline_route_d8_campaign_authority_v1 import (
    build_d8_campaign_authority_from_files_v1,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=(
            ROOT / "results/offline-wave-policy-v1" / D8_PROFILE.authority_filename
        ),
    )
    args = parser.parse_args()
    authority = build_d8_campaign_authority_from_files_v1()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(authority, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "D8_DONOR_AUTHORITY_FROZEN",
                "path": str(args.output),
                "campaign_id": D8_PROFILE.campaign_id,
                "candidate_counts": authority["selection_contract"]["candidate_counts"],
                "selection_seed_pair_count": D8_PROFILE.selection.seed_count,
                "heldout_seed_pair_count": D8_PROFILE.heldout.seed_count,
                "donor_player_count": len(
                    authority["derivation_receipt"]["donor_source"][
                        "other_fury_player_guids"
                    ]
                ),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
