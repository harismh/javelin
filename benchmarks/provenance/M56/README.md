# M56 provenance-aware minima

M56 extends the guarded compiler to the original IMDb Join Order Benchmark.
It accepts and verifies **113/113 full JOB forms** through the existing
typed semijoin-minima operator. Across JOB, STATS-CEB, M24 and M27, total
coverage rises from M55's 150/266 to **263/266**. Every accepted form meets
both 5% warm-time gates in these runs. Minima support retains distinct
candidate bases and their positive multiplicities, including each tied
winner. Bounded retained updates expose a replacement minimum after
deletion, including SQL-null handling.

For an ungrouped eligible minimum, the native wrapper passes the validated
original form to the existing checked reducer. Scalar minima can be reduced
as a one-column relation, then converted to their scalar result, and the
existing scalar comparison binder handles supported inputs. Native execution
checks matching schema, live column state and view ownership. A successful
empty relation is distinguishable from a declined physical plan. The
native trace uses the semijoin-minima family label only on operator success.
The M55 logical delay remains deferred for these typed answers.

## Original corpus and oracle

| Suite | Forms | M55 accepted | M56 accepted and verified | Native route |
|---|---:|---:|---:|---|
| JOB | 113 | 0 | 113 | Semijoin minima |
| STATS-CEB | 146 | 146 | 146 | Weighted tree |
| M24 | 3 | 1 | 1 | Fused projection |
| M27 | 4 | 3 | 3 | Fused batch |
| Total | 266 | 150 | 263 | 263 native |

The three declines remain M24 owner-region and heldout-rollup (negation)
and M27 skewed-regions (arithmetic and disjunction), all with reason
`:clause`. Both logical and native physical eligibility checks accept
all 113 original JOB forms.

The full IMDb archive was the pinned revision-21 snapshot (277,878,454
facts), prepared as a private metadata-converted copy following the
existing JOB loader. The [archive](../../JOB-bench/results/2026-12-07-job-range-scans/README.md)
contains the independent full JVM oracle `replay/replayed-jvm.edn`,
the original forms and canonical replay rows. The driver verifies that
the original forms match the repository JOB fixture forms by ID and that
the archived JVM and prior native answers agree for all 113 forms.
Every measured JOB answer checks against the full JVM map. The separate
JOB suite exercises the small blank, populated, nullable and witness
fixtures against their stored JVM oracles. No new JVM engine timing is
included here. The original archive and private benchmark data file
hashes were checked before and after the run.

## Full JOB and relational continuity

The [JOB driver](tools/m56_job.jank) and
[continuity driver](tools/m56_continuity.jank) use three fresh processes
per suite with reversed case order in the middle round. Each case rotates
ordinary, ordinary-prepared and unified first execution, so each arm
occupies each position once. First totals include the initial preparation
or compilation and immediately following execution of that plan. Two
rotating warm repetitions per process give six samples per arm and case.

For full data, the experimental plan is compiled normally and its compile
clock is recorded. The benchmark replaces only the logical delay with a
sentinel that throws before a witness scan. The original native templates,
eligibility checks, and `proof/evaluate :answer` call remain intact.
Successful timed native calls assert that the original and sentinel delays
are unrealized. A native decline is recorded and aborts the logical arm.
All 789 first provenance calls and all following warm calls succeeded
natively. The JOB arms verified 3,051 answers, and relational continuity
verified 4,050 for a total of 7,101. No full JOB or STATS symbolic witnesses
are enumerated.

The table gives medians of case sums across rounds (and warm repetitions).
First preparation lists ordinary-prepared / unified. First total and warm
columns list ordinary / ordinary-prepared / unified. All times are ms.

| Suite | First preparation | First total incl. setup | Warm total | Within 5% of ordinary / prepared |
|---|---:|---:|---:|---:|
| JOB, 113 | 5.415 / 66.239 | 3812.095 / 3784.973 / 3875.010 | 3762.382 / 3759.508 / 3758.261 | 113 / 113 |
| STATS, 146 | 4.872 / 21.845 | 488.765 / 480.566 / 494.985 | 458.459 / 454.341 / 453.228 | 146 / 146 |
| M24, 1 | 0.066 / 0.167 | 3.694 / 3.792 / 3.841 | 3.790 / 3.783 / 3.741 | 1 / 1 |
| M27, 3 | 0.190 / 0.204 | 12.743 / 13.036 / 12.430 | 11.640 / 11.158 / 11.262 | 3 / 3 |

JOB first unified execution alone has a reconstructed median of 3811.317
ms. Unified compilation still takes approximately 12.2× ordinary
preparation, and first answer including setup is 1.65% above ordinary
and 2.38% above prepared. Warm throughput is approximately 30.1 queries/s
for each arm. Across the 113 JOB case medians, unified/ordinary ratios
range from 0.966 to 1.021, and unified/prepared from 0.966 to 1.021.
Query 15d has the highest ratios.

The M55 STATS preparation saving remains visible (M55 matched first
unified preparation 24.164 ms, M56 21.845 ms). Current STATS warm ratios
range from 0.947 to 1.033 against ordinary and 0.960 to 1.030 against
prepared. M24 passes its six-sample gate here. Earlier longer M55
confirmation still showed a pooled miss, and these shorter measurements
leave that historical variation visible.

### First-position and cache sensitivity

The first full JOB process includes a large cold-data cost even though
plans are freshly compiled in all three processes. The table gives first totals (ordinary / prepared / unified, seconds)
and process wall clocks for the three passes.

| Process | First total | Process wall |
|---|---:|---:|
| 0 | 7.893 / 5.770 / 4.955 | 41.558 |
| 1 | 3.794 / 3.785 / 3.839 | 34.160 |
| 2 | 3.812 / 3.771 / 3.875 | 34.356 |

Summing each case's observation by first-call position gives these
JOB clocks in seconds. The first position is exposed to substantially
more page access. Each arm takes that position once for every case,
and all arms had an actual first execution of the prepared or compiled plan.

| Arm | First | Second | Third |
|---|---:|---:|---:|
| Ordinary | 7.962 | 3.772 | 3.765 |
| Prepared | 5.801 | 3.761 | 3.763 |
| Unified | 5.017 | 3.836 | 3.816 |

These are first-plan execution clocks with varying page-cache state.
The warm comparison and medians across all three rounds reduce the effect
of that first-process variation. Wall clocks include database opening,
verification, output and orchestration parsing.

## Bounded ties, deletion and retained minima

The [minima driver](tools/minima_bench.jank) evaluates an independently
modeled fixture with eight posts per owner and sizes 128 and 1,024. It uses
the following form, whose minima can have different winning roots and
whose `:with` basis retains owner identities.

```clojure
[:find (min ?score) (min ?kind) (datalevin-bench.core/sql-min ?note)
 :with ?owner
 :where [?p :post/owner ?owner] [?p :post/score ?score]
        [?owner :person/kind ?kind]
        [(get-else $ ?p :post/note :datalevin-bench.core/sql-null) ?note]]
```

The reference aggregates posted facts into a full positive
`[score kind note owner]` support map. It finds each aggregate minimum
independently and keeps every matching basis key, accounting for multiple
proofs of a key. SQL-null note rows are excluded when a non-null note
exists. In an all-null group they all support the nil output. Three runs
at each size use three rotating warm samples per arm and ten edit steps.
All 2,268 value equality checks, graph and sharing assertions passed.

The following 128-post trace illustrates the crossed winners and changes
in candidate support. Removing one score-1 proof leaves both winning
basis keys, removing its last proof removes one key, and deleting the last
score-1 key reveals score 2 from different roots.

| Transition | Result tuple | Candidate keys | Total proofs | Score winner keys / proofs |
|---|---|---:|---:|---:|
| Initial | [1 "a" "aa"] | 80 | 128 | 2 / 4 |
| Remove one tied score | [1 "a" "aa"] | 80 | 127 | 2 / 3 |
| Remove one owner's last tied score | [1 "a" "aa"] | 79 | 126 | 1 / 2 |
| Remove final tied scores | [2 "a" "aa"] | 78 | 124 | 4 / 16 |
| Change winning owners' kind | [2 "b" "aa"] | 78 | 124 | 4 / 16 |
| Remove one winning note | [2 "b" "aa"] | 77 | 124 | 4 / 16 |
| Remove remaining winning notes | [2 "b" "bb"] | 75 | 124 | 4 / 16 |
| Remove all present notes | [2 "b" nil] | 72 | 124 | 2 / 16 |
| Restore winners | [1 "a" "0"] | 73 | 125 | 1 / 1 |

Initially the kind minimum has four basis keys and 16 proofs, while the
note minimum has four basis keys and four proofs. After deleting all
present notes the nil note winner has 72 distinct keys and 124 proofs.
At 1,024 posts the corresponding nil note winner has 632 keys and 1,020
proofs. The unrelated attribute change preserves the entire retained root
map, and a later gap-33 rebuild accounts for the changed owner tie even
though the visible tuple is unchanged.

### Timings and retained-state checks

Median warm clocks in ms (nine samples per arm and size) follow.

| Posts | Ordinary | Prepared | Logical answer | Full support | Symbolic | Winners from support |
|---:|---:|---:|---:|---:|---:|---:|
| 128 | 1.677 | 1.685 | 1.461 | 1.324 | 1.542 | 0.082 |
| 1024 | 16.242 | 17.503 | 12.801 | 13.064 | 15.297 | 0.738 |

The full-support and winner extraction costs are separately timed, and
symbolic additionally materializes the fact explanations. At 1,024 posts
startup median compile / first logical answer / DAG build / packed build
costs are 0.222 / 13.207 / 17.969 / 36.388 ms (128-post costs are
0.179 / 2.269 / 1.545 / 4.275 ms). The logical answer includes the initial
lazy materialization.

Retained DAG and packed states maintain the full candidate support and
recompute winners from the positive map. Their root expressions and
support remain exact after all edits and match full fresh builds.
The table shows representative 1,024-post transition medians in ms.

| Transition | Roots revisited / shared | Ordinary | DAG advance / build | Packed advance / build |
|---|---:|---:|---:|---:|
| Remove one tied score | 1 / 1023 | 18.774 | 1.402 / 18.069 | 1.496 / 35.799 |
| Remove final tied scores | 2 / 1020 | 16.633 | 1.397 / 15.776 | 1.383 / 33.218 |
| Change winning owners | 16 / 1004 | 16.506 | 1.718 / 14.173 | 1.914 / 30.709 |
| All notes absent | 200 / 820 | 13.570 | 4.326 / 14.023 | 9.395 / 32.606 |
| Unrelated edit | 0 / 1021 | 13.660 | 1.413 / 15.976 | 1.283 / 29.775 |
| Gap 33 | 1021 / 0 | 17.042 | 13.841 / 16.945 | 29.168 / 30.154 |

The global minima and winner map are recomputed even when no roots are
revisited. This accounts for work on an unrelated edit despite root
sharing. Gap 33 runs a full rebuild. The earlier retained state's answers,
positive support, winner sets and decoded support remained available and
exact.

## Reproduction and evidence

The [build record](evidence/build.json) pins final source, executables and
objects, Jank at `-O 3` and the Apple M4 Pro (24 GB). The measured build
seeded 102 unaffected M55 engine objects, all byte-identical after building.
All 151 relational corpus file hashes and four repository input hashes
match the prior pinned inputs. [JOB input hashes](evidence/job-inputs.json)
record the original and private data files (both byte-identical before
and after native scoring), independent JVM oracle, forms and replay rows.

The following clean-build instructions use final M56 source, the pinned
JOB archive at `target/jank/job-rev-21` and the STATS/M24/M27 data prepared
according to [M54](../M54/README.md). The copy and native reader may require
access to the local DLMDB locking mechanism. All metadata changes occur
in the private destination.

```sh
scratch=target/jank/m56/reproduce
tools=benchmarks/provenance/M56/tools
mkdir -p "$scratch/source" "$scratch/job-view-native"
cp -R src "$scratch/source/"
for module in job-bench m56-job m56-continuity minima-bench; do
  sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" "$module"
done
python3 -B "$tools/job_inputs.py" "$scratch/job-input"
"$scratch/build/job-bench" --prepare target/jank/job-rev-21 "$scratch/job-view-native"
python3 -B "$tools/score.py" "$scratch/build/m56-job" "$scratch/build/m56-continuity" "$scratch/job-view-native" "$scratch/job-input" "$scratch/corpus" --rounds 3 --repeats 2
python3 -B "$tools/minima_score.py" "$scratch/build/minima-bench" "$scratch/minima" --sizes 128 1024 --rounds 3 --repeats 3
```

The measured run used an existing M40 JOB preparation executable with
the same metadata conversion. [pack.py](tools/pack.py) is the recorded
machine's archival utility, checking the pinned local input and binary
hashes. The clean build and score above require no object-cache seed.

- [Exact coverage, first calls and warm samples](evidence/corpus.json.gz), [suite totals](evidence/corpus-totals.json), [per-case medians](evidence/corpus-medians.json)
- [Bounded minima samples and transitions](evidence/minima.json.gz), [median clocks](evidence/minima-medians.json)
- [Raw native logs](evidence/raw.tar.gz)
- [Source](evidence/source.sha256), [objects](evidence/objects.json), [tools](evidence/tools.sha256), [build](evidence/build.json), [cache seed](evidence/cache-seed.json), [JOB inputs](evidence/job-inputs.json) and [continuity input hashes](evidence/corpus-fingerprints.json)

These Javelin-specific comparisons measure identical answer and provenance
contracts. All full-data native scores have six warm samples per arm and
case. They establish parity in this measured workload, with longer
repeated runs required to resolve small timing differences reliably.
The bounded controls quantify the additional cost of storing and maintaining
all candidate proofs and ties described in
[ADR-0068](../../../doc/adr/0068-minimum-witnesses.md).
