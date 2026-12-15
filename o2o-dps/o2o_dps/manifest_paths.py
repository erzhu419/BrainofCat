"""Resolve recorded paths without moving or rewriting source manifests."""
from pathlib import Path, PureWindowsPath


def resolve_manifest_path(text: str, *, base: Path | None = None) -> Path:
    candidate = Path(text).expanduser()
    windows = PureWindowsPath(text)
    if not candidate.is_absolute() and windows.is_absolute() and len(windows.drive) == 2:
        # WSL preserves the full drive-relative suffix under its mount point.
        mount = Path("/mnt", windows.drive[0].lower())
        resolved = mount.joinpath(*windows.parts[1:]).resolve()
        if ".." in windows.parts or not resolved.is_relative_to(mount):
            raise ValueError(f"invalid Windows drive path: {text}")
        return resolved
    return (candidate if base is None else base / candidate).resolve()
