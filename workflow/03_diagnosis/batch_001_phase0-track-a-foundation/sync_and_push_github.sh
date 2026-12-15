#!/usr/bin/env bash
set -euo pipefail

ROOT="/mnt/d/WOW/Interface/AddOns/BrainOfCat"
STAGE="/mnt/c/Users/erzhu/.gemini/antigravity/brain/d067aad0-3d19-4004-a696-f7d9df066e29/scratch/brainofcat_push_stage"

# 1. Copy compact 64-seed Phase 1 summary & report into tracked docs/results_phase1_64seed/
mkdir -p "$ROOT/docs/results_phase1_64seed"
cp -f "$ROOT/o2o-dps/results/track-a-phase1/hpc_64seed_H1_H3/phase1_8lane_report.md" "$ROOT/docs/results_phase1_64seed/"
cp -f "$ROOT/o2o-dps/results/track-a-phase1/hpc_64seed_H1_H3/phase1_8lane_summary.json" "$ROOT/docs/results_phase1_64seed/"
cp -f "$ROOT/workflow/03_diagnosis/batch_001_phase0-track-a-foundation/02_codex_pass_confirm.md" "$ROOT/docs/results_phase1_64seed/tier_l_pass_confirm.md"

# 2. Sync clean source files from ROOT to push staging clone (respecting root .gitignore, zero secrets/binaries/raw data!)
python3 -B - <<'PY'
import os, shutil, subprocess
from pathlib import Path

root = Path("/mnt/d/WOW/Interface/AddOns/BrainOfCat")
stage = Path("/mnt/c/Users/erzhu/.gemini/antigravity/brain/d067aad0-3d19-4004-a696-f7d9df066e29/scratch/brainofcat_push_stage")
assert (stage / ".git").is_dir(), "Push staging repo missing!"

# Update .gitignore first
shutil.copy2(root / ".gitignore", stage / ".gitignore")

# Remove stale files in stage (except .git) before copying clean allowlisted tree
for item in list(stage.iterdir()):
    if item.name in (".git", ".gitignore"):
        continue
    if item.is_dir():
        shutil.rmtree(item)
    else:
        item.unlink()

# Copy allowed top-level items (strictly excluding third-party repos, caches, data, binaries, scratch)
SKIP_TOP = {
    ".git", ".gocache", ".gopath", ".pytest_cache", ".research_chronicle_004acd",
    ".research_chronicle_companion", ".tmp", ".toolchains", "Cat", "Cat2", "Cat2_new",
    "Contra", "Contra_new", "wowsims-turtle", "logs", "tmp", "dps board",
    "ScienceDirect_articles_13Sep2026_13-28-28.314.zip",
}
SKIP_DIRS = {
    ".git", "__pycache__", ".pytest_cache", ".mypy_cache", "offline_data", "bin",
    "results", ".hpc-local", ".local", ".tmp-source-bound-dynamic-v1", "codex_history",
    "node_modules", "venv", ".venv",
}
SKIP_EXTS = {".exe", ".dll", ".so", ".dylib", ".bin", ".gz", ".zip", ".tar", ".sqlite", ".sqlite3", ".db", ".log", ".pyc", ".pyo"}
MAX_BYTES = 2 * 1024 * 1024  # 2 MB hard safety cap per file

copied = 0
skipped_large = []
for dirpath, dirnames, filenames in os.walk(root):
    rel_dir = Path(dirpath).relative_to(root)
    parts = rel_dir.parts
    if parts and parts[0] in SKIP_TOP:
        dirnames[:] = []
        continue
    # Only include clean lightweight workflow docs (ROADMAP.md + concise reports, exclude scratch shell scripts)
    if parts and parts[0] == "workflow":
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
    else:
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if parts == ():
            dirnames[:] = [d for d in dirnames if d not in SKIP_TOP]
    for fn in filenames:
        if fn in (".gitignore", ".env") or fn.startswith(".env.") and fn != ".env.example":
            continue
        src = Path(dirpath) / fn
        if src.suffix.lower() in SKIP_EXTS:
            continue
        if parts and parts[0] == "o2o-dps" and fn == "site.local.json":
            continue
        if src.is_symlink():
            continue
        sz = src.stat().st_size
        if sz > MAX_BYTES:
            skipped_large.append((str(rel_dir / fn), sz))
            continue
        dst = stage / rel_dir / fn
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1

print(f"Copied {copied} clean files to staging; skipped_large={skipped_large}")
PY

cd "$STAGE"
git add -A
# Safety check: verify zero .env, zero site.local.json, zero offline_data, zero bin, and verify simulator_patches ARE included!
git status --short | head -n 30
echo "=== CHECK SIMULATOR PATCHES COUNT ==="
git ls-files o2o-dps/simulator_patches/ | wc -l
echo "=== CHECK FORBIDDEN PATTERNS ==="
git ls-files | grep -E '(^|/)\.env$|site\.local\.json|offline_data/|o2o-dps/bin/|codex_history/' && { echo "ABORT: forbidden file!"; exit 1; } || echo "CLEAN: 0 forbidden files"

if ! git diff --cached --quiet; then
  git commit -m "Phase 0 + Phase 1 Milestone: Track A (21/30/0) fair baselines, Gate 0/1 PASS, 64-seed HPC 8-lane pilot (+2.48% vs Cat, +1.39% vs Contra)"
  git push origin main
fi
echo "=== PUSHED HEAD ==="
git rev-parse HEAD
