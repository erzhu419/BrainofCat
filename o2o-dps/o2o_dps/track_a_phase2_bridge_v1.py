"""Select and authenticate Track A executables against the frozen capsule."""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPSULE_MANIFEST = "simulator_patches/wowsims-turtle/o2o-v30/manifest.json"


@lru_cache(maxsize=2)
def _binaries(platform):
    manifest = json.loads((ROOT / CAPSULE_MANIFEST).read_bytes())
    suffix = ".windows-amd64.exe" if platform == "windows" else ".linux-amd64"
    return {version: next(row for row in manifest[key] if row["path"].endswith(suffix))
            for version, key in (("v29", "frozen_v29"), ("v30", "binaries"))}


def _platform():
    return "windows" if os.name == "nt" else "linux"


def verify_bridge_sha256(digest: str, *, require_v30: bool, platform=None) -> str:
    """A single v30 process can also execute lanes with legacy wire inputs."""
    binaries = _binaries(platform or _platform())
    supported = ("v30",) if require_v30 else ("v29", "v30")
    for version in supported:
        if digest == binaries[version]["sha256"]:
            return version
    raise ValueError(f"incompatible bridge SHA-256 {digest}, expected {' or '.join(supported)}")


@lru_cache(maxsize=8)
def _digest(path, identity):
    # A lane reuses the same executable across hundreds of paired rollouts.
    return sha256(path.read_bytes()).hexdigest()


def verify_bridge(path, *, require_v30: bool, platform=None) -> str:
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError(f"missing Phase 2 bridge at {path}")
    stat = path.stat()
    digest = _digest(path, (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
    verify_bridge_sha256(digest, require_v30=require_v30, platform=platform)
    return digest


def resolve_bridge(path=None, *, require_v30: bool, platform=None) -> Path:
    if path is None:
        entry = _binaries(platform or _platform())["v30" if require_v30 else "v29"]
        path = ROOT / entry["path"]
    path = Path(path).resolve()
    verify_bridge(path, require_v30=require_v30, platform=platform)
    return path
