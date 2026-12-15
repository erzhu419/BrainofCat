# Round 1 — Code & Experiment Loop Prompt Pack

- **Batch**: `03_diagnosis/batch_001_phase0-track-a-foundation`
- **Loop Type**: `code`
- **Codex Audit Enabled**: `True`
- **North-Star Roadmap Anchor**: `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/ROADMAP.md`
- **Current input SHA-256**: `65ef21b17d3644280d50df23fe0958e4346d50185e78a9375fdeb416f8cfaa6c`
- **Roadmap SHA-256**: `1c670d685c6ed53af8b223936fa513e3c744ac1d8d5ef2d63eed244d90f6529b`
- **Rounds available including this one**: no numeric round limit specified
- **Routed Codex Account**: `erzhu419-me` (`erzhu419@me.com`, used=7.0%, rem=78.0%, CODEX_HOME=`/home/erzhu419/.codex-accounts/erzhu419-me`)

## 0. Mandatory North-Star Roadmap Check (Prevent Drift & Allow Principled Pivots)
Always cross-check this round against `/mnt/d/WOW/Interface/AddOns/BrainOfCat/workflow/ROADMAP.md` (original architecture, core research thesis, and prior approved revisions):
1. Does this round's work advance the core thesis and main-contribution ablations rather than drifting into local micro-fixes or shortcuts?
2. If empirical results reveal that an early roadmap assumption was overly vague or flawed, explicitly propose a `ROADMAP_UPDATE` (with evidence) and update `workflow/ROADMAP.md` instead of silently drifting.

## 1. Mandatory Previous-Issue Resolution Check (Injected into Codex & Web Pro Prompts)
Initial round of this code loop. Verify baseline implementation integrity, data/eval hygiene, and alignment with `workflow/ROADMAP.md`.

## 2. Standard Code-Loop Audit Questions (Tier-1 Codex & Tier-2 ChatGPT 6.3 Astra Pro)
1. **Previous-Issue Closure**: Are all defects/counterexamples from the previous audit genuinely resolved in code and verified on fresh runs (no shortcuts or narrative-only patches)?
2. **Convergence & Main-Contribution Ablation**: Do experimental metrics show convergence, and does the core mechanism's ablation beat bare baselines and previous milestones without alternative explanations or leakage?
3. **Roadmap Alignment & Next Direction**: Relative to `workflow/ROADMAP.md`, is there any remaining high-leverage next direction or necessary experiment — OR can we declare the code stage complete?
4. **Dual-Model Convergence Declaration**: Explicitly state at the end of your reply:
   - Severity-tagged issues: `P0` (blocking bug/leak/ledger flaw), `P1` (important), `P2` (minor)
   - `new_direction_proposed`: `yes` / `no`
   - `disagreement_status`: `aligned` / `minor` / `ping_pong` (flag if asking to revert something the other model intentionally changed)
   - `goal_achieved`: `yes` / `no` (whether code stage can be considered complete)
   - `verdict`: `code_stage_complete` | `ready_for_paper` | `milestone_passed` | `needs_targeted_fix` | `strategic_fork` | `direction_refuted`

## 3. PI Triage Constitution (For Antigravity Neon)
- **MUST FIX** all verified `P0` code bugs, data/eval leaks, cheating/shortcuts, numerical mismatches, and premature closures.
- **PI FINAL AUTHORITY**: Antigravity (Gemini) owns breakthrough direction and final triage decisions; GPT's overly conservative scope-shrink suggestions may be overruled with written rationale in `04_triage_decision.md`.
- **Fix All P0s First Before 3-Referee / Tier-2 Review (先解决所有 P0 再送三审)**: Whenever any local/self-discovered/Codex `P0` is open (`P0 > 0`), do NOT send to Tier-2 `6.3 Astra Pro` / 3-Referee Panel yet — actively fix all P0s first directly via **Neon Harness -> Codex `gpt-6.3-astra @ ultra` (`workspace-write`)** (max 2 cycles before Stage-2 architectural escalation), re-verify to `P0 = 0`, and then immediately send to Tier-2 / 3-Referee (only exception: Stage-2 `architectural_escalation` after 2 failed Astra cycles).

## 4. Pre-Live-Experiment & Post-Build Mandatory Audit Gate (Hard Anti-Bypass Rule)
- **Plan Review != Code Review**: A prior blueprint/plan review NEVER waives post-build code audit once implementation is written.
- **Quantified Anti-Skip Line**: NEVER skip external review when changed code lines >= `300` (or >= `150` touching core/runner/eval files), even when unit tests pass 100%.
- **Mandatory Gate Before Launching Paid/Large Live Experiments**: Run `loop_controller.py check-pre-experiment <project_root> --experiment-tier <pilot|confirmation|large_sweep>` before burning live LLM/CLI/GPU runs (requires post-build external audit on current `HEAD` for `pilot`, and BOTH Codex `tier1` + ChatGPT Web `6.3 Astra Pro` `tier2` post-build audits on frozen `HEAD` for `confirmation`/`large_sweep`).
- **Mandatory Pre-Launch Scale-Safety Tri-Audit (`> 1` Account OR `>= 2` CLI Threads)**: Before launching ANY large-scale task using `> 1` account or `>= 2` concurrent CLI threads, ALWAYS audit **(1) Code Efficiency** (hot loops/cProfile/idempotent resume), **(2) Network Traffic Leakage** (prompt/context bloat, base64/image blobs, uncapped retries/missing timeouts, per-worker redundant fetches), and **(3) Disk Space Abuse** (free disk >= 15 GB, no per-run repo/data duplication, bounded log/checkpoint size), then run `loop_controller.py check-scale-safety` -> `record-scale-audit` -> `check-pre-experiment --accounts <A> --cli-threads <T>`.

## 4.1 Two-Tier Plan-Fidelity, Anti-Cheating & Role-Split Gate
- **Current Plan-Fidelity Status**: NOT YET RECORDED on this loop
- **Calibrated Role Split**: **Codex `gpt-6.3-astra @ ultra`** owns ALL routine code debugging, test/P0 fixes, AND full-repo line-by-line anti-cheating inspection (Web Pro cannot see every local file). **ChatGPT Web `6.3 Astra Pro` (max)** owns deep research/experimental analysis, compromise judgment, and proposing >=2 concrete architectural/methodological solutions (plus Stage-2 escalation ONLY when a conflict survives 2 Codex repair cycles).
- **Tier-L (Fast 2-Min Local Check — Every Major Change `>= 300` code lines or `>= 150` core/prompt/eval lines)**: Neon + read-only Codex check (1) `ROADMAP.md` alignment (encourage evidence-backed **Good Drift** when logged; ban silent **Bad Drift**), (2) raw Prompt/Harness/Eval code for answer spoilers or Track-2 isomorphism, (3) **at least 1 real raw input prompt + output trace** & core mechanism `activation_count > 0`. Do NOT block 20 min on Web Pro for pure refactors/bugfixes.
- **Tier-W (Dossier + Push + ChatGPT Web `6.3 Astra Pro` Analysis — True Milestones Only)**: Required at **(a) first-green / initial pilot results**, **(b) first target achievement**, **(c) substantive method/benchmark/scope pivot**, OR **(d) before `n=5`/frozen confirmation sweeps or paper writing**. Write `05_plan_fidelity_and_integrity_audit.md`, commit & push, record via:
  `loop_controller.py record-fidelity-audit <project_root> --plan-compared-ok --no-cheating-ok --mechanism-active-ok --mechanism-activations <N> --dossier-file <dossier.md> [--web-reviewed]`
  and verify `loop_controller.py check-plan-fidelity <project_root>` exits `0` (minor `<= 50`-line non-core tweaks like timeout/logging do not invalidate a verified Web Pro sign-off, whereas any edit in core/prompt/eval/llm files or `> 50` lines invalidates it).

## True While-Loop Stop Rule
After every result and on every wake, check the current ledger, evidence, scope, pending work and remaining budget. Reassess the original objective before closing it.
If an authorized next step remains, set `new_direction_proposed` to `yes` and `goal_achieved` to `no`. The owner must resume existing work or execute that step with a fresh round brief. A milestone alone cannot close a continuing objective.
Honor user stops and hard limits. Record unavoidable decisions or dependencies as holds. Only report completion after verifying the requested deliverables and checking that no useful in-scope work remains.
