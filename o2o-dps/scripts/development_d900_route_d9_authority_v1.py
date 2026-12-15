"""Freeze the D9 timing/priority factorial authority from compact local inputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D9_PROFILE
from o2o_dps.offline_route_d9_campaign_authority_v1 import (
    build_d9_campaign_authority_from_files_v1,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=(
            ROOT / "results/offline-wave-policy-v1" / D9_PROFILE.authority_filename
        ),
    )
    args = parser.parse_args()
    authority = build_d9_campaign_authority_from_files_v1()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(authority, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "D9_FACTORIAL_AUTHORITY_FROZEN",
                "path": str(args.output),
                "candidate_counts": authority["selection_contract"]["candidate_counts"],
                "selection_seed_pair_count": D9_PROFILE.selection.seed_count,
                "heldout_seed_pair_count": D9_PROFILE.heldout.seed_count,
                "panel_coverage": authority["derivation_receipt"]["panel_coverage"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
