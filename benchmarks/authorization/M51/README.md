# M51 committed revision gaps

An already active wide reader that misses 32 committed revisions now catches up
in **1.542 ms** instead of **96.745 ms**, revisiting two entities instead of
rebuilding the projection of 2,560 entities. The next revision beyond the
bounded history forces a full rebuild. A skipped membership change also removes
incoming references from unchanged rows and a skipped policy revocation returns
an empty selection. The measured plain writer retains a bounded summary with an
8.4% reduction in median throughput. Exact tracking costs a further 3.1% in this
workload. The active wide reader write control is more variable across runs.

## Fixture and protocol

The baseline is `35227d0a`, whose engine source is identical to the M49 engine.
The current implementation is the optimized M51 candidate in the [source
manifest](evidence/candidate-source.sha256). Both native drivers use `-O 3` on an
Apple M4 Pro (14 cores, 24 GB RAM), macOS 27.0.1, with the same Jank compiler and
DLMDB library. The [build record](evidence/build.json) includes the binary and
source fingerprints. All 102 reused baseline engine objects match the previous
M49 object manifest. The final candidate [cache manifest](evidence/candidate-cache-seed.json)
checks the unchanged source files and the object hashes of 85 reused modules.
It recompiles changed modules, their transitive dependents and the driver.

The fixture reuses the [M49 physical stores](../M49/README.md#matched-workload-and-baseline).
The 5,126-entity, 46,360-fact policy source contains six principals, and the wide
reader sees 22,784 facts in 2,560 entities. A previously independent Python model
constructed the physical views and SQL answers, which were verified by ordinary
Javelin queries. The [M49 admission record](../M49/evidence/baseline.json)
provides the source and physical database fingerprints. This run verifies the
policy source and four relevant physical store hashes before and after scoring.
Each measured process writes to a fresh disposable copy with the same source
fingerprint. Reference stores are read independently.

The [native driver](tools/revision_gap_bench.jank) initializes the live reader and
prepares a scalar amount query and an owner-reference query. On each gap, the
**first** write changes a visible amount and each remaining write changes the
same hidden item's amount. The last write is therefore hidden for every gap of
two or more. Alternating the visible value alternates between two independently
materialized, complete physical EAV relations. The refresh clock measures the
first scalar lookup after the writes. The native driver then checks the answer,
both prepared queries (one with explicit and one with implicit live input), the
fact count, the complete EAV set and the actual revision distance, outside that
clock. Trusted diagnostics record the refresh route and the number of revisited
entities.

The matched schedule has three process pairs in alternating order. Each process
performs four sweeps, alternating ascending and descending gap order, for 12
observations per requested gap per build. Initial cache setup and all validation
are outside the refresh clocks. The active live handle stays open for every gap.

## Refresh costs across commits

| Gap in logical revisions | Baseline median ms | M51 median ms | Baseline / M51 rows revisited | M51 route |
|---:|---:|---:|---:|---|
| 1 | 1.350 | 1.263 | 1 / 1 | Incremental |
| 2 | 94.779 | **1.531** | 2,560 / 2 | Incremental |
| 4 | 87.745 | **1.533** | 2,560 / 2 | Incremental |
| 8 | 93.932 | **1.536** | 2,560 / 2 | Incremental |
| 32 | 96.745 | **1.542** | 2,560 / 2 | Incremental |
| 33 | 95.260 | 94.359 | 2,560 / 2,560 | Full build |

Candidate gap-32 calls took 1.477–1.803 ms. All 48 covered multi-revision
observations used incremental refresh with the complete two-entity change
summary. All 12 gap-33 observations had unavailable coverage and rebuilt.
The positive result at gap 32 cannot be obtained by applying only the last
summary, which contains the hidden entity. This particular workload has only
two distinct changed entities, regardless of revision distance.

Two additional cases put the security-relevant change before a hidden edit and
read after both commits. Three observations per build pass for each control.

| Skipped transition | Baseline median ms | M51 median ms | Baseline / M51 rows revisited |
|---|---:|---:|---:|
| Visible edit + person's membership move | 81.395 | 2.194 | 2,559 / 10 |
| Principal role revocation | 0.498 | 0.559 | 0 / 0 |

The membership move makes the person invisible. The full physical oracle
includes the resulting pruning of owner and reviewer edges into that person.
M51's summary contains three changed IDs including the hidden edit, and the
projection revisits ten entities including incoming reference sources. The
revocation correctly takes the full-build path with no visible rows. A newly
bound reader is checked on each of these final revisions after the retained
reader refreshes. The original immutable predicate-filtered snapshot still
matches the original physical EAV relation after both changes.

Across the six scored gap processes there are 972 counted revision, answer,
prepared, relation, count, and retained/fresh checks, plus the initial point and
prepared checks performed before scoring. Every one passes.

## Write overhead and retained history

The same executable also scores a single-thread file-backed ordinary row store
under its default options. Each transaction replaces the scalar amount of one
existing item with a new integer. Three runs per arm use 64 warm-up commits and
3,000 timed commits, for 9,000 write samples per arm. The plain store is the
independent M49 initial-full store with the policy schema removed. The exact arm
uses that same plain store with `store/track-changes!` held throughout the run.
The active wide arm uses the policy source with a resolved live reader that
remains idle while writes occur. No query maintenance work occurs in the timed
writer loop. Throughput includes the sample loop and transaction calls. The
latency clock covers each individual `d/transact!` call and its receipt. p99 is
the nearest-rank percentile over the pooled samples. Throughput is the median of
the independently measured run throughputs.

| Write route | tx/s | Pooled median ms | Pooled p99 ms | Median final GC heap-in-use MiB |
|---|---:|---:|---:|---:|
| Baseline, plain | 4,455 | 0.203 | 0.877 | 85.09 |
| M51, plain | 4,083 | 0.211 | 1.158 | 85.25 |
| M51, plain with exact tracking | 3,958 | 0.216 | 1.232 | 85.20 |
| Baseline, active wide | 4,008 | 0.213 | 1.124 | 100.72 |
| M51, active wide | 2,934 | 0.231 | 1.417 | 101.34 |

The plain throughput falls 8.4% and its p99 increases 32%. Opting into exact
tracking has a further 3.1% throughput cost relative to M51 plain writes. The
active wide throughput comparison falls 26.8% in this schedule, with substantial
variation: the M51 active runs achieve 2,698, 2,934 and 3,937 tx/s. Their corresponding
baseline runs achieve 3,887, 4,143 and 4,008 tx/s.

A supplemental, separate active-only schedule increases the score length to
6,000 writes per arm in each of two reverse-order rounds. The baseline records
4,117 and 3,753 tx/s, versus 3,341 and 3,827 on M51, an 8.9% reduction in
median throughput. Its pooled p99 is 1.622 ms on the baseline and 0.692 ms on
M51. These supplemental observations show ordinary variability in this short
local writer workload. They are kept separate from the main comparisons.

The initial candidate, before the bounded-window accounting optimization, had
consistently higher active writer p99 (1.749 and 2.551 ms, versus 0.728 and
0.631 ms on its baseline) in a shorter 600-write preflight. The final candidate
uses running history counts to avoid walking the complete retained window per
publication. [Preflight evidence](evidence/write-preflight.json) includes the
measurements that prompted this change.

At the end of every scored M51 writer process the connection has precisely 32
retained logical revisions and 32 changed-ID occurrences. Summary-only arms
retain zero exact payload bytes. Exact tracking holds 64 effective datom events
and reports **13,184 bytes**, using the history's conservative encoded-byte
budget estimate (four times the EDN character count). This is the exact payload
estimate, separate from the summary objects and actual allocator occupancy.
The budget is bounded by 32 revisions, 16,384 summarized IDs, 8,192 exact
changes and 1 MiB of estimated exact payload bytes.

The driver verifies each of the 32 ordered revision-level pairs of retraction
and addition against the known edit sequence, checks that a 33-revision exact
request returns unavailable, and verifies that releasing the last tracker
removes the exact history and reduces the exact payload estimate to zero while
summary coverage remains. All 21 final exact validation checks pass. The
median post-collection heap of the exact writer decreases from 85.20 to 85.15
MiB after release. The process-level Boehm estimate is heap size minus free
bytes, including the database, query state and timing vector. It cannot isolate
the actual allocator bytes retained by the small history window. The row and
revision counts and exact-byte diagnostic are the direct history measures.

The workload tests small replacements, a hot entity, one active wide reader,
and one writer on one machine. Longer transactions, many independent changed
IDs, concurrent writers, and different durability settings may change both
refresh and writer costs. No Datalevin comparison is made because the tested
committed-history and live-policy maintenance contract is specific to Javelin.

## Evidence and reproduction

The [scored observations](evidence/results.json) and [raw EDNL samples](evidence/final-raw.tar.gz)
contain the final clocks and validation diagnostics. The separate [active-only
repeat](evidence/live-repeat.json) has its own [raw samples](evidence/live-repeat-raw.tar.gz).
[Initial candidate raw data](evidence/write-preflight-raw.tar.gz) retains the
rejected accounting approach's write preflight. These files include each write
latency. The engine and driver fingerprints are under [evidence](evidence/).

From the checkout root, given the verified policy and physical stores produced
by the M49 reproduction instructions:

```sh
scratch=$(mktemp -d)
mkdir -p "$scratch/before-source" "$scratch/after-source"
git archive 35227d0a src | tar -x -C "$scratch/before-source"
cp -R src "$scratch/after-source/src"
tools=benchmarks/authorization/M51/tools
sh "$tools/build.sh" "$scratch/before-source/src" "$scratch/before-build" baseline
sh "$tools/build.sh" "$scratch/after-source/src" "$scratch/after-build" candidate
python3 -B "$tools/score.py" "$policy" "$physical/stores" \
  "$scratch/before-build/revision-gap-bench" "$scratch/after-build/revision-gap-bench" \
  "$scratch/scored" --rounds 3 --gap-rounds 4 --writes 3000
python3 -B "$tools/score.py" "$policy" "$physical/stores" \
  "$scratch/before-build/revision-gap-bench" "$scratch/after-build/revision-gap-bench" \
  "$scratch/active-repeat" --modes live --rounds 2 --writes 6000
```

The default proof file accepts the original M49 database hashes. To use a freshly
recreated M49 input, pass `--proof` with the policy SHA-256 and physical SHA-256s
from the independently verified new load. This proof must use the keys
`policy-source-sha256` and `physical-source-sha256` in the same format as the
M49 admission manifest. The optional [cache seeder](tools/seed.py) supports
faster native builds with identical unaffected sources in private build paths.
