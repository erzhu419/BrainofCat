# Milestone 2 Tier-W Review Triage & Closure Receipt (`batch_002_phase2-macro-v2-options-and-v30`)

> **Reviewed Artifact**: `03_web_gpt_review.md` + `attachments/BrainOfCat_M2_Phase3_Review.md` + `attachments/brainofcat_m2_audit.py`  
> **Reviewer**: ChatGPT Web `6.3 Astra Pro (max)` (`brainofcat-code-gpt` on `zl701465`)  
> **Reviewer Verdict**: `CONDITIONAL_PASS` — *"Start Phase 3 now. Proceed with Phase 3 immediately. Resolve the public synchronization issue in parallel."*

---

## 1. Immediate Closure of the Single M2 Condition (Public Sync Discrepancy)

- **Root Cause**: Manual `SYNC_FILES` list in `sync_phase2_to_github.py` omitted 11 companion files modified between `ab22a29` and `d596004` (`cat_warrior_evil_policy_v1.py`, `contra260817_xxkbz_policy_v1.py`, `track_a_historical_build_v1.py`, `track_a_capability_parity_receipt_v1.py`, `sim_bridge_dynamic_v3/4/5.py`, etc.).
- **Resolution & Cryptographic Verification**:
  1. Synced 100% (`30/30`) of `git diff --name-only ab22a29..d596004` into the public export repo (`BrainofCat` `main`).
  2. Ran ChatGPT Web's own `brainofcat_m2_audit.py` against all 7 staged HPC manifests pulled from `node001` (`staged_manifest_{conf1..3,sens1..4}.json`):
     - **Result**: **`641 paths compared, 0 different` on ALL 7 manifests (`4,487/4,487` file SHA-256s byte-identical)**, **`Source warnings: 0`**, `exit code 0`.
     - **Conclusion**: Proves 100% cryptographically that the 16,192-run Split C HPC campaign executed the exact fair 20-rage Sweeping Strikes `Cat` and `Contra` baselines. Zero re-runs required.
  3. Ran `19/20/25/29/30` Battle Stance rage boundary sweep (`cost=20` and `cost=30`) + live Windows native `v30` bridge execution directly against the public export checkout:
     - `10/10` boundary cells exact match across `Cat`, `Contra`, and `SweepingPrepRequest`.
     - `LIVE v30 Native cat`: first SS cast `(1250, 25, 20)` PASS.
     - `LIVE v30 Native contra`: first SS cast `(1250, 25, 20)` PASS.
     - `LIVE v30 zero-override`: `sweeping_strikes_cost=30, active=False` PASS.

## 2. Quantitative & Mechanistic Corrections Accepted Immediately

1. **S4 Attribution Corrected (HIGH-VALUE BREAKTHROUGH)**:
   - S4 contains exactly 5 elites (`126,343..373,728` HP), so `melee_count <= 5 < 8` makes `O3: melee_count >= 8` unreachable on S4.
   - `Conf-2`'s **`+231.1 DPS` (+123.0 over `Conf-1`)** on S4 was driven by **`O3_WW_FIRST` (`target_max_hp >= 115200`) + `DELEGATE_ALL` macro (and abstaining from O1/O4)**.
   - **Action**: Immediately run the exact 6-variant S4/S5/route mechanistic ablation (`A..F` + `Y01` options-only + `O4-off` observability ablation + S5 `historical_entry` opener check) on Split A/B dev seeds (`3046120001..3046120032`) as Phase 3 Stage 3.1B!
2. **Exact Matched 16-Seed Precast ON−OFF (`Sens-4` minus `Conf-1` on identical seeds `3046120101..3046120116`)**:
   - `S6`: `P2_full_cat +36.97 DPS (11/5)`, `P2_full_contra +34.64 DPS (11/5)` (`L1`/`L2` exact `0.00`, `16/16` ties).
   - `R1-C`: `P2_full_cat +58.53 DPS (10/6)` (`1562.42` vs `1503.89`).
   - **Policy**: Keep `allow_1t_precast = False` by default in Phase 3 (only opt-in on declared routes/verified signals).
3. **Exact Intervention Denominators (`Conf-1`, 384 shards = 64 seeds × 6 scenarios)**:
   - `P2_full_cat`: **`5,937`** accepted native submissions (`20,848` entries, `13,437` changed, `7,500` waits; `O1:937, O2:2316, O3:635, O4:2011, O5:38`).
   - All 3 Full lanes combined: **`17,577`** accepted native submissions (`5,937 + 5,866 + 5,774`).
4. **Legacy-Engine Wording Precision**: Refer to `Conf-3` strictly as a *legacy-engine (`v29` binary) comparison with Phase 2 decoupled/empirical environment* rather than a legacy coupled-tick replay.

## 3. Accepted Phase 3 Architecture Plan (Immediate Kickoff — Round 3)

1. **Stage 3.1B (Parallel HPC Dev Ablation on Split A/B, ~3 min)**:
   - Isolate S4 `O3_WW_FIRST` × `{UNIVERSAL, DELEGATE_ALL}` × `O4 off/on` (`A..F`), add `Y01` options-only arm, test `S5_OPENER_STANCE_FIRST` under `historical_entry` (`2458`) + decompose stance order vs rage-source thresholds, test `Conf-2` `R1-B`/`R1-A` macros × `Conf-1` micro, and quantify **`O4` client-observability loss** (`O4-off` & client-observable subset) on Split A/B!
2. **Stage 3.1A + 3.2A/B (Codex `gpt-6.3-astra @ ultra` Implementation in Parallel)**:
   - Upgrade `addon/Runtime.lua`: action-bar 172-slot identity cache (re-checking `IsCurrentAction` every press, event-driven invalidation on slot/page/stance/macro/spellbook/profile), unified immutable per-decision snapshot with explicit `known / observed_at / source / target_epoch / equipment_epoch`, lower/upper `melee_count` bounds, separated `confirmed_boss` vs `cat_boss_like (>300k)`, Slam cast lifecycle + swing-phase tracker, and pre-coalescing continuous Shadow stream.
   - Build stateful Track A Lua `PolicyBrain` compiler & runtime (`Resolve(snapshot, memory, permissions) -> {DELEGATE|HOLD|WAIT|PENDING}`, `Commit(proposal_id, receipt)`, `Reconcile(pending, observation)`), pinned `Cat (WarriorEvil)` default base (ZERO Bloodthirst in Track A!), 100% deterministic Python↔Lua golden-trace parity suite (including rejected actions, masks, memory, queue state, and delayed receipts).
   - Add Track B DW (`17/34/0`) talent/hand fingerprint isolation (`A -> B -> A` transitions, Bloodthirst preserved on B, offhand missing guard).
3. **Stage 3.2C (Fresh Untouched Split D Holdout Promotion, `3046120201..3046120264`, 64+ seeds)**:
   - Compare `L1..L4`, `L8`, frozen `Conf-1`, synthesized full-info hybrid, client-observable hybrid, and exact compiled Lua with delayed receipts on completely untouched Split D seeds + an unseen route!
