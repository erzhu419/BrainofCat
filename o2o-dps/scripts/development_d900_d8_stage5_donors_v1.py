"""Write the compact d900 wave70 Fury START donor manifest on the data host."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from o2o_dps.offline_route_d8_donor_starts_v1 import (
    D900_WAVE70_ID,
    extract_d900_wave70_fury_starts_v1,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage5", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--wave-id", default=D900_WAVE70_ID)
    args = parser.parse_args()
    manifest = extract_d900_wave70_fury_starts_v1(
        args.stage5, wave_id=args.wave_id
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
    print(
        json.dumps(
            {
                "status": "D8_DONOR_STARTS_EXTRACTED",
                "output": str(args.output),
                "wave_id": manifest["source"]["wave_id"],
                "fury_player_count": manifest["fury_player_count"],
                "start_count": manifest["start_count"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
