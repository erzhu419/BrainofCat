# O2O-DPS current status

Updated: 2026-10-11.

## Results that actually compare against Cat / Contra

| Stage | Frozen model and build | Independent seeds | Result |
|---|---|---:|---|
| V8 | Composed multi_two -> single_long; live Bonereaver, selected Rage Potion | 256 | Effective damage +13.62% vs Cat; also ahead of both Contra adapters. |
| D4 | Chronicle d900 wave69, three targets; historical Tauren Fury segment-0042 | 48 | Effective damage +21.97% vs Cat, 39/48 paired wins; all four source controllers behind. |
| D5 | Same wave69 and historical build; complete program search | 48 | Effective damage 13,979.37 vs Cat 10,068.18 (+38.85%, 45/48 wins), deployed Contra 6,850.43, Contra_new 8,678.14, offline Pi_D 9,165.40. |

D4/D5 measure damage until clear or the 15,531 ms horizon. D5 clears in 10/48
seeds versus Cat 8/48. These results establish improvement in these particular
models; many winning seeds are not many independently tested waves.

Evidence: [V8 report](UPPER_KARA_CAUSAL_V8_2026-09-20.md),
[D4 fresh panel](results/offline-wave-policy-v1/d900-d4-fresh-all-seed-2026101049-2026101096-v1.json),
[D5 confirmation](results/offline-wave-policy-v1/d900-d5-confirmation-2026102049-2026102096-v1.json).

## Subsequent route search

D6-D9 freeze the D5 wave69 program and search the next, single-target wave70.
They compare against the retained offline-derived successor, not Cat/Contra.
D6 heldout ties that parent exactly. D7-D9 do not pass selection; no new policy
is accepted. D9 has 864/864 valid executions and 29/32 clears for every lane;
the best new candidate has 2,938.36 damage versus retention 2,961.29.
These outcomes neither revoke D5's gain nor establish a new Cat loss.

The limitation is substantive: D8 imports whole donor START timelines, while
D9 mainly changes tail priorities. Fixed-time steps are frequently preempted
by tail actions. Its 27 candidate programs produce only nine execution
phenotypes. This is not yet the intended multi-source short-strategy search.

## Current implementation direction

Replace absolute donor deadlines with short feedback fragments: visible-state
guards, queue/off-GCD rules, accepted-GCD termination, and a bounded elapsed
window. Mine source branch fragments and confirmed offline actions, then search
contiguous block replacement, swaps, insertion and deletion. Keep the unchanged
parent in every candidate panel; preserve route-level long-CD ownership and
native cross-wave state. Confirm that edits alter actual accepted actions before
spending another large multi-seed campaign on them.

Implemented: source-branch and confirmed-GO fragment extraction, finite
accepted-GCD runtime, block neighborhoods with an exact unchanged parent, and
mixed legacy/fragment route execution. The first native diagnostic on reused
seed 2026102405 has 13/13 valid lanes and ten execution phenotypes; all twelve
fragment programs execute explicit actions. None beats the old retention on
this seed. This verifies execution diversity, not performance superiority.
The queue-first execution correction also passes a repeated native diagnostic:
13/13 valid lanes, ten phenotypes, 1-5 accepted explicit actions per fragment
program; old retention remains ahead. [Compact diagnostic and programs](results/offline-wave-policy-v1/d900-fragment-native-queue-first-diagnostic-seed2026102405-v1.json).
The fragment-variant generator additionally changes short-rule order, rage
guards, fragment length and local timeout. These variants can feed the same
block neighborhood; the native diagnostic above predates that expansion.
Focused integration regression: 94 tests passed.

## D10 fragment campaign

Frozen: 256 behavior-distinct fragment programs plus exact old retention;
32 fresh selection seed pairs (8,224 lanes), with 48 independent heldout pairs
reserved for a nominated winner. Six confirmed-GO donors contribute 25 actions
and 14 single-GCD fragments; five Cat/Contra branch fragments complete the
19-fragment library. There are 115 fragment variants. All six source parents
have zero-edit lanes. Shared predecessor, focal build and route CD plan stay
fixed. D10 setup/integration tests: 82 passed.

Complete: selection 8,224/8,224 and heldout 96/96 executions are valid.
Nominee `d10-fragment-candidate-0042` gains 20.52% damage in selection and
13.44% on 48 independent heldout pairs versus the old wave70 retention.
Heldout clears are 42/48 for both, and mean residual health improves. However,
29 paired wins / 19 losses give one-sided sign p=0.096706, above the frozen
0.05 threshold. Decision: **NOT_PROMOTED**; the old policy stays retained.
Selection took 31.60 minutes; heldout took 75.81 seconds. Full endpoints stay
remote; [heldout summary](results/offline-wave-policy-v1/d900-d10-heldout-2026102549-2026102596-v1.summary.json)
is local. The 257 programs produce 143 execution phenotypes. The nominee's
heldout accepted actions are all explicit fragment actions, not tail fills.

Next: diagnose the heldout losses before constructing another neighborhood.
All 19 losses have lower focal damage; 17 are damage-only losses and two also
leave more residual health. No loss regresses clear status. Existing compact
endpoints do not retain rage or fragment wait history, so replay two loss seeds
and one win for diagnosis only. These spent seeds will not be reused as fresh
confirmation for any revised candidate.

Focused replay of seeds 2026102593, 2026102563 and 2026102556 reproduces all
six original endpoints exactly. The nominee waits for Execute for 2,300,
3,200 and 1,600 ms respectively. In seed2563, BT/WW are ready at 45.24 rage
while the target is still at 31.48-26.83% HP; they are not selected. Seed2593
instead has a prolonged low-rage interval and unfavorable crit/miss outcomes.
Slayer's Crest 23041 is actually accepted in all three; it is not unavailable.
Diagnostic queue SET counts are separate from native Heroic Strike hits.
[Small replay diagnostics](results/offline-wave-policy-v1/d900-d10-focused-fragment-diagnostics-v1.json).

## D11 balanced local improvement

Fixed the bounded-neighborhood position bias: replacements and insertions now
visit each position before exhausting a donor pool. D11 freezes 128 searched
programs plus unchanged old retention, with exact D10 nominee and six donor
parents included. It jointly explores queue conditions and Execute waits,
independent timeouts at both positions, skill replacements, insert/delete,
swap and tail edits. Runtime execution semantics are unchanged.

Complete: 4,128/4,128 selection executions are valid; 129 wire programs produce
83 native execution phenotypes. Best `0029` yields 3,532.07 mean damage versus
retention 3,236.24 (+9.14%), with 29/32 clears each. Its 19 wins / 13 losses
give sign p=0.18854. No searched candidate passes the original nomination gate;
retention stays frozen and D11 heldout was not started. Selection took 18m14s.
These are training results, not independent confirmation or Cat comparisons.

## D12 multi-generation search

Implemented: three generations of 128 candidates plus old retention, with eight
exact elite parents per generation; block replacement, skill reorder, insert,
delete, repeat, queue/resource edits and state-driven fragment entry/exit.
Parent and generation rotations make the finite panel use different offline
donors. The server-side pool covers 17 similar observed waves, 83 Fury sequences
and 319 confirmed GO actions, yielding 41 distinct fragments and eight donor
parents. Only a 257 KB source pool returns locally.

Training deliberately reuses 32 paired seeds across generations. Eight finalists
from all generations are reranked on 128 new pairs. One nominee is then frozen
for 512 fresh confirmation pairs. The primary objective is feasible mean
effective damage; confirmation requires the paired mean-difference 95% bootstrap
CI above zero, with clear rate and mean residual health nonworse. Sign wins
remain secondary. D10/D11 protocols and negative decisions are unchanged.

Full Cat, deployed Contra and Contra_new successor controllers are wired as
continuous route children, using the same equipment/talents, incoming native
state and route CD owner. A separate fixed 512-pair panel uses the nominee's
confirmation seeds and reproduces the retention endpoints before comparisons.
It cannot select a new nominee. Large endpoints remain remote; only summaries
return. Training uses 64 native lanes/node; small-lane reranking and confirmation
run several seed shards concurrently within that same budget.

Execution status: seven native preflight lanes pass, including all three complete
source controllers, exact old-parent equivalence and an observed phase skip.
Related integration regression: 158 tests passed. The canonical mapper now
passes the frozen Tauren race to Contra; the corrected deployed controller
executes Whirlwind and a queued Cleave without a domain fallback. Before launch,
the earlier authority with shortened donor wave references was archived; only
two coverage-label fields changed, not any program, seed or simulation input.
All three generations are complete: 96 checkpoints match their frozen
authorities and 12,384/12,384 executions are valid. Generation 1's first
coordinator stopped on a duplicate
temporary-file publication. Per-seed `flock` now covers the result recheck,
computation and publication, so an overlapping SSH replay does not recompute.
Control errors are recorded as `D12_CAMPAIGN_FAILED` and exposed by `--status`.
Code uploads use the existing alternate jump route on SSH error 255, with four
transfer lanes; simulation concurrency is unchanged. Node batches now detach
from SSH and publish exit receipts; short control polls retry transport errors,
while native failures still stop the campaign. Large node batches are uploaded
as scripts rather than embedded in SSH arguments. These fixes pass 49 tests,
including Linux background survival, duplicate launch, overlap, native failure,
and large-command regression.

D12 completed at approximately 18:54 CST on 2026-09-30: all 16,608 native
executions are valid. Frozen `d12-g3-fragment-candidate-0096` yields 3,508.23
mean effective damage versus retention 3,050.80 on 512 confirmation pairs
(+14.99%; paired difference 95% CI [366.94, 548.79]); clears are 456 versus
454. The frozen mean-based confirmation decision is **PROMOTED**. Adaptive
training winners rise from 3,248.20 to 3,292.79 to 3,320.63, but six of eight
reranked finalists share one execution phenotype; further search should allocate
elites by actual execution diversity. The original progress and summaries remain
in `results/offline-wave-policy-v1/d900-d12-multigeneration-progress-v1.json`.

## D12 native inventory comparison repair

The completed source panel showed +5.10% versus Cat, +7.23% versus Contra_new,
and +27.86% versus deployed Contra. Inspection found that its Cat adapter did
not expose equipped Slayer's Crest 23041 to the source's automatic slot13 rule.
An independent corrected panel now maps real equipment slots and refreshes
support/readiness from native `AvailableAction.legal/ready_in_ms`. Route-owned
Kiss of the Spider 22954 remains excluded. Contra_new gains the same item locator;
both Contra versions retain their original manual-burst configuration.

The nominee stays frozen; only the three baseline lanes and exact retention are
rerun on the same 512 pairs, with a 64-native-worker budget per CPU node. These
are baseline-repair comparisons, not fresh policy selection. The five-lane
spent-seed diagnostic passes 5/5 native lanes with zero domain fallback. Cat
actually uses Crest at successor unlock +1 ms; the frozen nominee uses it at
+100 ms, while old Cat never does. Cat's damage rises 3,879.81 -> 4,205.20 on
this spent diagnostic seed, not an independent aggregate result.

The corrected panel completed at 20:08:55 CST: 2,048/2,048 native executions
are valid. Complete Cat yields 3,621.70 mean damage; frozen D12 `0096` yields
3,508.23 (**-3.13%**, paired difference 95% CI [-212.29, -14.91]), with 456
versus 457 clears. The earlier +5.10% Cat comparison is superseded. The same
nominee remains +7.23% versus Contra_new and +27.86% versus deployed Contra
under their unchanged manual-burst settings. This repair took 12m52s including
dispatch/retries/reduction. [Corrected compact comparison](results/offline-wave-policy-v1/d900-d12-frozen-nominee-vs-native-inventory-baselines-v1.summary.json).
Old authorities, endpoints and comparisons remain preserved.

## D13 complete-source block search

Implemented and frozen: three complete corrected source controllers, two old
reference policies and 128 short-block variants. Blocks replace only GCD/queue
lanes; source targets, items, stance/control and prefix order remain intact.
Only actual accepted merged actions update source histories and block progress.
An empty wrapper delegates exactly to its complete source. Native equivalence,
Slam replacement, explicit WAIT and equipped-item checks precede training.

Training uses 32 fresh paired seeds, then eight distinct native-execution
finalists plus all three complete sources use 128 new reranking pairs. A single
nominee, if it beats the Cat floor at selection, is frozen before 512 independent
confirmation pairs and fixed source comparisons. Prior D12 confirmation pairs
do not tune this panel. All native work stays on the six CPU nodes, at most
64 lanes per node; only small programs and summaries return locally.
Native preflight passes 8/8 lanes with zero fallback: all three zero-block
wrappers reproduce complete native endpoints and accepted action sequences;
the Slam replacement, explicit WAIT reservation and Cat equipped item also pass.
The original 32-shard run failed during execution-phenotype attribution; no
shard completed. Source WAIT/KEEP replaced by a block skill or queue omitted
the explicit unchanged-target receipt. On 2026-10-11 this merge and its source
feedback were repaired; normal source behavior, candidates, seeds and gates
remain unchanged. Runtime regressions pass 87/87 and preflight/coordinator tests
26/26. Old failure logs are archived, including server-side seed and batch logs.

Complete on 2026-10-11: 8,224/8,224 valid executions, zero invalid. Independent
512-pair nominee `0048` has 3,538.34 effective damage versus complete Cat
3,625.63 (-2.41%; paired difference 95% CI [-196.80, 22.93]); clears are
449 versus 452. Decision: **NOT_PROMOTED**. The same nominee is +8.20% versus
Contra_new and +30.44% versus deployed Contra with their unchanged manual-burst
configuration. Its +3.35% advantage on 128-pair reranking did not reproduce in
confirmation. The nominee is one opening Sunder block followed by Cat, not a
new complete skill cycle. [Compact source comparison](results/offline-wave-policy-v1/d900-d13-frozen-nominee-vs-complete-source-baselines-v1.summary.json).

## D14 checkpoint and multi-block search

Implemented: finite blocks can enter after actual accepted GCDs and current
HP/rage/readiness conditions. The complete source runs between interventions;
each block's timer starts on activation. Proposals, waits and queue requests do
not increment GCD checkpoints. Empty edits retain exact D13 source behavior.
Independent offline whole-program guides are also candidates, without Cat
resolution. Source-composition targets, controls, items and route-owned bursts
remain unchanged.

Three generations each evaluate 128 searched programs plus three complete
sources on the same 64 fresh training pairs. Eight native-distinct exact elites
survive each generation; edits include two-action replacement, 2-opt reversal,
insert/delete/repeat, checkpoints and feedback rules. Eight finalists plus the
sources use 256 new reranking pairs; one frozen nominee, if eligible, uses 512
independent confirmation pairs. D12/D13 confirmation results do not select or
tune D14 parents. The initial panel includes eight independent offline guides
and 24 scheduled whole-guide/source compositions. Focused regression: 156/156.
Native checkpoint smoke passes 5/5, including actual source -> Sunder -> source
-> Slam execution and an independent lane with imported-source construction
disabled. First training-shard preflight passes 131/131 with all execution
phenotypes captured; that shard is reused, not extra confirmation evidence.
Current stage: generation-1 selection, 1/64 shards complete at launch. Coordinator
Windows PID 46248; logs use `d900-d14-checkpoint-search-20261011-111837`.
Heavy experiments stay on node001-node006, at most 64 native workers per node.
Live dispatch check confirms 64 native bridge processes on each node (384 total).
[Compact progress](results/offline-wave-policy-v1/d900-d14-checkpoint-search-progress-v1.json).
Full endpoints stay remote; no live-client action is required.

## Limitations

Coverage is not a full Upper Karazhan route or the equipment/talent space.
The archived d900 D2-D5 deployed-Contra comparisons used an incorrect
non-Tauren input for a Tauren build and require corrected reruns. Their numeric
records are preserved, not accepted as current deployed-Contra comparisons.
The Cat comparisons and V8's Gnome build are unaffected by this race fix.
Baseline results are for native source adapters, not complete Lua-client parity;
their shared ready-input API is not a matched physical macro-press clock.
The original D12 Cat panel lacked automatic trinket exposure. The corrected
inventory comparison is separate; Contra manual burst still needs a separately
declared common operator plan before claiming burst-matched superiority.
Raw STARTs are proposals, not successful casts. No searched policy is currently
authorized to control Cat2 in the live client. D10 has positive independent
mean damage but has not passed its promotion gate. It compares the retained
offline-derived wave70 policy, not Cat/Contra directly.
