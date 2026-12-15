"""Build D7 authority from the compact frozen D6 authority only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_d7_campaign_authority_v1 import (
    D6_AUTHORITY_RELATIVE_PATH,
    D7_AUTHORITY_RELATIVE_PATH,
    build_actual_d900_d7_campaign_authority_v1,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-authority",
        type=Path,
        default=ROOT / D6_AUTHORITY_RELATIVE_PATH,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / D7_AUTHORITY_RELATIVE_PATH,
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="derive and validate in memory without writing the D7 authority",
    )
    args = parser.parse_args()

    authority = build_actual_d900_d7_campaign_authority_v1(
        base_path=args.base_authority
    )
    if not args.check_only:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(authority, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    receipt = authority["derivation_receipt"]
    print(
        json.dumps(
            {
                "schema": authority["schema"],
                "campaign_id": authority["selection_contract"]["campaign_id"],
                "authority_output": None if args.check_only else str(args.output),
                "candidate_counts": authority["selection_contract"][
                    "candidate_counts"
                ],
                "paired_seed_cohorts": receipt["profile"][
                    "paired_seed_cohorts"
                ],
                "gap_behavior_candidate_counts": receipt["candidate_panel"][
                    "coverage_receipt"
                ]["gap_behavior_candidate_counts"],
                "d6_evidence_disposition": receipt[
                    "d6_evidence_disposition"
                ],
                "data_access": receipt["data_access"],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
