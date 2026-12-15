"""Run frozen D9 donor-timing/priority factorial selection and heldout."""

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.offline_route_campaign_profile_v1 import D9_PROFILE
from scripts.development_offline_route_d6_remote_v1 import main


if __name__ == "__main__":
    raise SystemExit(main(D9_PROFILE))
