# M63 incremental refresh for nested pull queries

At 1,024 posts, the median refresh for small edits that changed the
answer fell from **15.965 ms to 0.611 ms**. Across all 180 polling
intervals, including writes and occasional rebuilds, the single reader
took **0.328 s** in M63 versus **2.385 s** in M62. The four-reader
workload took **2.554 s** versus **4.804 s**.

Two costs remain. Rebuilding after a gap of 33 commits took longer,
and median peak process footprint with one pull reader increased
from 68.86 to 84.84 MiB. See [memory and sharing](#memory-and-sharing)
and the [Datalevin comparison](#disk-comparison-with-original-datalevin).

[ADR-0076](../../../doc/adr/0076-incremental-pull-projections.md) extends
pull-based subscriptions to literal nested pull projections
with a checked positive-query base relation and one projected tuple per
root. It retains previously rendered tuples and addresses them by root
ID. A covered update that preserves membership replaces only the changed
vector slots. An entering or leaving root rebuilds the ordered root vector and ordinal map using the existing unaffected tuple objects. Unordered shapes
preserve projected multiplicity and derive their change flag from net
row-count differences among affected roots. Dense or expired windows
rebuild, and unsupported shapes use ordinary query execution. The public
subscription report and connection lifecycle are unchanged.

## Matched workload

The [M63 driver](tools/m63_bench.jank) reuses the M62 fixture, receipt
validation, trace generation, query clocks, initialization, refresh-report
checks and lifecycle sampling functions. This keeps the primary read and
write intervals comparable to the exact M62 binary from commit
`92b988fc0e6279c69b57927a338328dad4b65d66`. Its archived source manifest
was verified against that commit and its native binary SHA-256 checked
against the original [M62 evidence](../M62/evidence/build.json).

The ordered query is

```clojure
[:find ?p (pull ?p [{:post/owner [:db/id :person/kind]}])
 :where [?p :post/owner ?owner]
 :order-by [?p]]
```

Every owner has eight posts. Upstream owner-category changes affect
otherwise unchanged post projections. Direct owner moves, removal, and
restoration change the selected roots or their nested values. Unrelated
attributes and support-only changes do not contribute to the pull.
The same 15-step M62 cycles include sparse edits, no-op and net-zero
transactions, idle polls, a committed roundtrip, dense owner-category
batches and covered/expired 32-/33-revision gaps. Gap traces place a
relevant edit first and unrelated noise commits afterward. This checks
coverage across the entire window.

Memory cases include a small 128-post pull, the primary 1,024-post pull,
and a 1,024-post mixed trace with two union readers, one count reader and
one ordered pull reader. The 1,024-post disk pull supplies a matched
file-backed ordinary Datalevin control at the primary scale. Memory traces
use 12 cycles (180 polls per reader), disk traces use six (90 polls).
Each cell compares the M62 subscription (ordinary projection fallback),
M63 subscription, and same-build ordinary and prepared Javelin queries.
Three fresh processes per arm rotate process order, with alternating
case traversal. The four-arm order has some position imbalance across
three rounds. All modes receive the same edits, independent model,
receipts, endpoint queries and initial/previous/retained answer checks.

Ordinary clocks measure answers, followed by a separate report-building
clock. Subscription clocks include the complete `refresh!` report. The
M62 cache batch of 256 dereferences remains measured separately from
write-plus-refresh service. Each transaction clock includes its normal
receipt. The service cost sums timed intervals and excludes the model,
logging and verification. The memory suite uses the same in-memory
1,024-post pull and mixed traces in separate processes with aligned
Darwin physical-footprint and Boehm heap checkpoints before and after
GC at lifecycle boundaries. The primary timing runs use natural GC.
M63 pure pull subscriptions use the bounded committed summary window,
requiring no exact-change lease. Mixed readers retain the existing two
union and count consumers' exact window until the last such reader
closes. We verify the actual projection route and its revisited root
count, including zero on irrelevant changes and a full rebuild on dense
and uncovered histories. The independent sharing suite checks tuple
object identity on equal unaffected projections, outside scored timing
and physical-memory runs.

## Verified timings

All 48 primary processes pass, with 14,040 reader polls, 19,824
receipt-bearing writes and 7,560 publication/poll steps. The table
reports pooled medians and nearest-rank tails in milliseconds.
Direct and prepared are same-build M63 answer-only calls, whereas
both subscription modes include the complete refresh report. Mixed
is a distribution across two union, one count and one pull reader.

| Store | Posts | Query | Polls/arm | Median M62 sub / M63 sub / direct / prepared | p95 same order | p99 same order |
| --- | --- | --- | --- | --- | --- | --- |
| disk | 1024 | pull | 270 | 17.374 / 0.127 / 17.602 / 17.385 | 18.735 / 12.151 / 18.691 / 18.523 | 19.385 / 19.096 / 19.132 / 18.856 |
| memory | 128 | pull | 540 | 1.617 / 0.075 / 1.676 / 1.698 | 2.997 / 1.019 / 3.016 / 3.050 | 3.235 / 2.314 / 3.138 / 3.154 |
| memory | 1024 | mixed | 2160 | 0.266 / 0.153 / 28.739 / 28.870 | 21.344 / 16.797 / 50.645 / 50.975 | 60.537 / 62.321 / 52.611 / 52.989 |
| memory | 1024 | pull | 540 | 15.156 / 0.119 / 17.189 / 17.286 | 18.293 / 12.508 / 18.679 / 18.447 | 19.179 / 19.248 / 19.029 / 18.751 |

The primary 1,024-post pull median decreases from 15.156 ms in M62 to
0.119 ms in M63 (127×). Across the three processes the new subscription
medians are 0.114, 0.122 and 0.124 ms. The same-build ordinary and
prepared medians are 17.189 and 17.286 ms. On changed revisions
only, M62/M63 pull medians are 15.875/0.135 ms. The smaller pull
case decreases from 1.617 to 0.075 ms and the 1,024 disk case from
17.374 to 0.127 ms. These medians include the idle and no-op windows
alongside selective and whole-answer changes.

To isolate updates that actually change the projection, the next table
includes only result-changing polls in the eight M52 sparse phases.
For each case the independent reference flags the same 144 polls in
memory and 72 on disk for every mode. The measured M63 medians remain
below a millisecond even when idle, unrelated, and unchanged results
are excluded. Clock units are milliseconds.

| Store / posts / query | Samples/arm | Median M62 sub / M63 sub / direct / prepared | p99 same order |
| --- | ---: | ---: | ---: |
| memory 128 pull | 144 | 1.706 / 0.134 / 1.634 / 1.710 | 3.016 / 1.685 / 3.207 / 3.107 |
| memory 1024 pull | 144 | 15.965 / 0.611 / 16.976 / 17.018 | 19.385 / 3.721 / 18.883 / 18.656 |
| memory 1024 mixed, pull reader only | 144 | 16.922 / 0.640 / 16.358 / 16.319 | 22.397 / 4.843 / 19.865 / 20.047 |
| disk 1024 pull | 72 | 17.222 / 0.879 / 17.375 / 17.084 | 19.385 / 3.673 / 19.249 / 18.757 |

### Selective updates, membership and rebuilds

For the primary in-memory 1,024-post single pull, the per-phase
comparison below reports candidate root revisits verified through the
internal subscription route. Sparse aggregates the eight M52 edit
phases. A removed root counts as one revisit even though it produces
no new tuple. The M62 ordinary fallback does not expose a projection
visit counter. Units are milliseconds.

| Phase | Polls per arm | Median M62 sub / M63 sub / direct / prepared | M63 sub p99 | Candidate roots revisited |
| --- | ---: | ---: | ---: | --- |
| sparse | 288 | 16.037 / 0.106 / 17.080 / 17.157 | 3.415 | 0, 1, 8, 10 |
| support-only | 36 | 15.137 / 0.050 / 17.204 / 17.462 | 1.903 | 0 |
| category | 36 | 15.986 / 0.125 / 17.199 / 17.489 | 0.180 | 8 |
| simultaneous | 36 | 15.989 / 0.244 / 16.935 / 17.669 | 0.328 | 10 |
| owner-remove | 36 | 15.777 / 2.752 / 16.194 / 15.902 | 3.415 | 1 |
| owner-restore | 36 | 16.207 / 1.206 / 17.633 / 17.183 | 3.742 | 1 |
| unrelated | 36 | 16.544 / 0.044 / 17.177 / 17.085 | 0.060 | 0 |
| idle | 96 | 0.014 / 0.015 / 17.314 / 17.287 | 0.027 | 0 |
| roundtrip | 36 | 14.966 / 0.133 / 17.237 / 17.495 | 0.209 | 8 |
| dense | 36 | 16.581 / 12.424 / 17.562 / 17.392 | 13.325 | 1024 |
| gap-four | 36 | 15.924 / 0.133 / 17.076 / 17.396 | 0.174 | 8 |
| gap-32 | 12 | 15.517 / 0.195 / 17.422 / 17.389 | 0.238 | 8 |
| gap-33 | 12 | 16.007 / 19.227 / 17.137 / 16.984 | 19.817 | 1024 |

At 1,024 posts, a category edit revisits eight posts with unchanged root IDs
and new projected values (0.125 ms median), and the simultaneous
incoming move and category edit revisits ten (0.244 ms). Unrelated
updates revisit zero roots (0.044 ms). On a committed A→B→A roundtrip
the eight affected projections retain equal values and the correct
revision advances with no reported result change. The largest remaining
selective cost occurs on membership edits. One-root removal and
restoration medians are 2.75 and 1.21 ms, respectively, because
changes to the ordered root vector require rebuilding ordinals and
constructing the resulting vector of retained tuples. Both remain
substantially faster than the M62 fallback but exceed one millisecond.

The 32-revision covered gap refreshes eight projections (0.195 ms).
The 33-revision gap rebuilds all 1,024 rows, with median 19.227 ms
versus 16.007 ms in M62 and 16.984 ms prepared. Dense changes also
rebuild all rows, with median 12.424 ms versus 16.581 ms in M62.
Rebuilding the maintained base and projection indexes incurs work
additional to merely obtaining an answer. The full-trace p99 therefore
stays close to M62 and slightly increases on the 1,024-post in-memory
pull (19.179 to 19.248 ms). The mixed arm's p99 likewise changes from
60.537 to 62.321 ms. In the mixed trace the union/count readers retain
their existing work and rebuild paths, and their median changes are
small (union 0.257/0.255 ms and count 0.102/0.101 ms M62/M63).
The mixed pull median falls 16.922 to 0.108 ms.

Across the 540 primary pull polls, the M63 1,024 row trace has 396
incremental refreshes, 36 dense rebuilds, 12 expired-history rebuilds
and 96 same-revision returns. It revisits 1,584 roots across the
incremental polls and 49,152 during rebuilds (50,736 total). In the
same trace M62 executes 444 ordinary queries and skips the 96 idle
polls. Its full-projection row count is 454,620, derived directly from
one projected tuple per live post, with one removed row on 36 polls.
The candidate revisit count includes absent roots, so counts are a
work comparison with this explicit qualification. The mixed pull
and single disk cases have the same per-cycle work pattern, and
initial setup separately renders all 1,024 projections.

### Writer and complete service cost

The transaction workload and ordinary receipt construction match
across arms. All-write clocks include no-op and net-zero transactions,
dense batches and intervening slow-poll writes. Effective sparse
clocks select actual endpoint-changing writes from the eight small
phases (216 per arm in memory and 108 on disk). Units are milliseconds.

| Store | Posts | Query | Write calls/arm | All median M62 sub / M63 sub / direct / prepared | All p99 same order | Effective sparse median same order | Effective sparse p99 same order |
| --- | --- | --- | --- | --- | --- | --- | --- |
| disk | 1024 | pull | 708 | 0.225 / 0.206 / 0.224 / 0.218 | 2.084 / 2.068 / 2.247 / 2.239 | 0.364 / 0.344 / 0.367 / 0.373 | 2.090 / 2.936 / 1.872 / 1.955 |
| memory | 128 | pull | 1416 | 0.032 / 0.031 / 0.032 / 0.033 | 1.201 / 0.215 / 0.241 / 0.246 | 0.070 / 0.045 / 0.071 / 0.073 | 0.114 / 0.115 / 0.127 / 1.247 |
| memory | 1024 | mixed | 1416 | 0.047 / 0.047 / 0.040 / 0.039 | 2.386 / 2.345 / 1.612 / 1.630 | 0.119 / 0.119 / 0.119 / 0.121 | 2.984 / 0.210 / 0.178 / 0.207 |
| memory | 1024 | pull | 1416 | 0.036 / 0.038 / 0.038 / 0.037 | 1.473 / 1.479 / 1.506 / 1.483 | 0.102 / 0.091 / 0.105 / 0.105 | 0.157 / 0.157 / 0.160 / 0.156 |

The in-memory 1,024 pull writer median is 0.036/0.038 ms M62/M63,
and p99 1.473/1.479 ms. Mixed medians remain 0.047 ms and the
p99 changes 2.386 to 2.345 ms. Pull-only subscriptions in both versions
keep exact-history bytes at zero. The file-backed effective sparse
writer p99 increases from 2.090 to 2.936 ms even while overall median
and p99 decrease slightly. These intervals occur between very different
reader computations with potentially different collection histories
and file synchronization variation. They measure writer cost in the
actual interleaved scenario.

The initial row reports setup with the first answer, including the
retained base/projection preparation for M63. Complete trace clocks
sum the measured write and poll intervals per process. Equivalent
report service also charges direct/prepared for a separately produced
report from successive ordinary answers. These clocks preserve the
same write receipt semantics across modes. Values are milliseconds.

| Store | Posts | Query | Initial setup+first M62 sub / M63 sub / direct / prepared | Step median same order | Step p99 same order | Whole trace service same order | Whole report-service same order |
| --- | --- | --- | --- | --- | --- | --- | --- |
| disk | 1024 | pull | 15.015 / 15.918 / 14.849 / 14.731 | 17.954 / 0.611 / 18.091 / 18.015 | 26.133 / 26.175 / 26.712 / 25.970 | 1370.544 / 232.284 / 1657.187 / 1645.473 | 1370.544 / 232.284 / 1669.109 / 1657.351 |
| memory | 128 | pull | 2.045 / 3.016 / 2.711 / 3.046 | 1.756 / 0.134 / 1.840 / 1.845 | 3.888 / 2.849 / 4.066 / 4.177 | 340.856 / 57.264 / 410.120 / 411.964 | 340.856 / 57.264 / 412.987 / 414.820 |
| memory | 1024 | mixed | 123.626 / 118.980 / 94.226 / 96.150 | 18.223 / 1.692 / 111.156 / 111.516 | 149.060 / 148.278 / 134.451 / 135.465 | 4803.569 / 2554.279 / 20108.865 / 20003.187 | 4803.569 / 2554.279 / 21047.109 / 20890.140 |
| memory | 1024 | pull | 18.300 / 15.535 / 15.104 / 15.654 | 15.608 / 0.224 / 17.453 / 17.527 | 19.943 / 20.436 / 20.039 / 19.756 | 2384.894 / 327.955 / 3143.411 / 3108.707 | 2384.894 / 327.955 / 3169.772 / 3135.891 |

The 1,024 in-memory pull service trace decreases from 2,384.894 ms in
M62 to 327.955 ms in M63 (7.3×). Ordinary and prepared comparators
cost 3,143.411 and 3,108.707 ms respectively. Including initial
preparation and first answer, medians are 2,403.696/343.490 ms M62/M63.
The mixed four-reader trace decreases from 4,803.569 to 2,554.279 ms
(1.9×) with unchanged union/count readers participating. Including
setup, medians are 4,927.195/2,672.539 ms. File-backed pull service
also falls from 1,370.544 to 232.284 ms, including all 236 writes
and 90 polling intervals. The candidate's p99 complete step in
memory pull increases slightly from 19.943 to 20.436 ms despite much
lower total service. Dense/expired mixed steps remain expensive,
with p99 149.060/148.278 ms between M62/M63.

The observed setup-inclusive cumulative service favors M63 from setup
on all three 1,024 memory pull and mixed comparisons against M62.
Against same-build prepared, pull crosses at setup, the first poll,
and setup in the three processes, while mixed crosses after one poll
in all three. Disk pull crosses versus M62 at 1, 1 and 0 polls,
and after one poll for all direct/prepared comparisons. At 128 posts,
crossings versus M62 are 1, 0 and 1 polls. These crossings remain
favorable through the rest of the measured trace. They represent the
actual startup and fixed trace clocks, including the writer cost.

## Memory and sharing

In each of two separate runs we checked object identity for every
tuple whose root and projected value stayed the same during an
incremental or idle poll. All **26,554** checks passed. A category
edit reused 1,016 of 1,024 tuples. Removing a post reused all 1,023
remaining tuples, even though the reader rebuilt their positions.
Dense edits and expired intervals rebuilt the result.

For the memory comparison, 24 fresh processes ran the 1,024-post
workloads. Each cell below is the median of three processes, in MiB.
Peak footprint takes the highest internal reading or external sample
in each process. Heap readings follow a collection at each checkpoint.
Allocation sums bytes allocated during the trace after initialization,
including the reference model, validation, logging and cached reads.

| Workload and reader | Peak footprint | Final footprint | Final heap | Heap after close | Heap after scope exit | Allocated during trace |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pull, M62 subscription | 68.86 | 63.84 | 36.26 | 36.25 | 30.48 | 9,689.56 |
| Pull, M63 subscription | 84.84 | 67.08 | 40.54 | 40.30 | 34.14 | 3,768.52 |
| Pull, direct | 68.70 | 67.38 | 39.47 | 39.47 | 32.41 | 11,156.39 |
| Pull, prepared | 68.69 | 66.09 | 39.59 | 39.59 | 32.64 | 11,156.40 |
| Mixed, M62 subscriptions | 103.64 | 96.73 | 58.83 | 56.01 | 31.75 | 20,005.87 |
| Mixed, M63 subscriptions | 103.36 | 87.61 | 60.91 | 58.96 | 35.96 | 14,085.09 |
| Mixed, direct | 103.78 | 103.75 | 55.68 | 55.68 | 33.48 | 63,696.92 |
| Mixed, prepared | 103.81 | 103.73 | 56.42 | 56.42 | 34.17 | 63,694.91 |

The pull trace allocated 61.1% fewer bytes and the mixed trace
allocated 29.6% fewer. The single reader still used more memory
at its peak. Individual peaks were 68.84, 68.86 and 85.80 MiB in
M62 and 84.84, 84.89 and 84.81 MiB in M63. These measurements cover
the whole process. They cannot isolate the size of the index.

At close, the driver still holds the original snapshot and earlier
answers. After the reader loop exits, the connection remains open.
For the pull trace, the median increase in live heap from just after
loading to that last checkpoint was 0.96 MiB in M62 and 4.20 MiB
in M63, computed within each process. For mixed readers it was 1.70
and 4.85 MiB. These short runs leave open how much the conservative
collector retains over repeated subscribe and close cycles.

Pull alone held zero bytes of exact change history at every checkpoint.
The mixed workload used 102,856 bytes at the final poll in both builds.
Closing the first two readers left another union reader active. Closing
the last readers released all exact history. The ordinary bounded
summaries remained available.

## Disk comparison with original Datalevin

The [JVM driver](../M62/tools/poll_datalevin.clj) replayed the same
ordered pull query, 236 writes and 90 polls per run on 1,024 posts.
All 708 transaction receipts and 270 ordered answers matched the
reference. Each of three JVM processes warmed up on a separate store
before opening a new one. We used original Datalevin at
`cf77b26ea5c80812fe46612b1606043a3749dd71`, GraalVM CE 25.0.2 and
`-Xmx5g`. Both disk configurations ran with WAL disabled and otherwise
used their own durability defaults. JVM runs took place separately.

All times are in milliseconds. Total is the median sum of writes
and polls per process, excluding setup. The ordinary calls return
fresh answers. Each subscription already holds its previous answer
and returns a complete refresh report.

| Operation | Median poll | p99 poll | Median write | p99 write | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original Datalevin `d/q` | 7.717 | 11.594 | 0.351 | 3.791 | 565.542 |
| M63 `d/q` | 17.602 | 19.132 | 0.224 | 2.247 | 1,657.187 |
| M63 prepared | 17.385 | 18.856 | 0.218 | 2.239 | 1,645.473 |
| M62 subscription | 17.374 | 19.385 | 0.225 | 2.084 | 1,370.544 |
| M63 subscription | 0.127 | 19.096 | 0.206 | 2.068 | 232.284 |

Datalevin was faster for fresh queries and at the 99th percentile
across all readers. Repeatedly refreshing the same M63 subscription
had the lowest median and the lowest total time on this sequence.

## Reproduction and evidence

The measured host was an Apple M4 Pro with 24 GB of memory running
macOS 27.0.1. Both native builds used jank AOT at `-O 3` and the same
DLMDB library. The memory checkpoints use Darwin `proc_pid_rusage`.
Start in the repository root with M63 checked out, jank, Python 3.11+
and the [DLMDB build](../../../script/build-jank-dlmdb) available.
Use an empty scratch directory. The last command expects a local
Datalevin checkout at the revision above with its JVM dependencies.

```sh
set -eu
scratch=target/jank/m63/reproduce
tools=benchmarks/subscriptions/M63/tools
prior=benchmarks/subscriptions/M62/tools
mkdir -p "$scratch/m62-source" "$scratch/source"
git archive 92b988fc0e6279c69b57927a338328dad4b65d66 src | tar -x -C "$scratch/m62-source"
cp -R src "$scratch/source/"
sh "$prior/build.sh" "$scratch/m62-source/src" "$scratch/m62-build"
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build"
m62="$scratch/m62-build/m62-bench"
m63="$scratch/build/m63-bench"
python3 -B "$tools/score.py" "$m62" "$m63" "$scratch/timing" --suite timing --rounds 3
python3 -B "$tools/score.py" "$m62" "$m63" "$scratch/memory" --suite memory --rounds 3
python3 -B "$tools/score.py" "$m62" "$m63" "$scratch/sharing" --suite sharing --rounds 1
python3 -B "$tools/score_datalevin.py" "$m63" ../datalevin "$scratch/datalevin" --rounds 3
```

The commands build from source without a cache. The measured run
used the original M62 binary and reused 67 unchanged object files
for M63. The [archive tool](tools/pack.py) checks the measured
binary and source identities and the alignment of the two disk
traces. The raw archive omits JVM warnings containing local paths.

* [Timings](evidence/timing.json.gz), [medians and tails](evidence/timing-medians.json.gz)
  and [setup comparisons](evidence/timing-amortization.json.gz)
* [Lifecycle measurements](evidence/memory.json.gz) and [phase medians](evidence/memory-medians.json.gz)
* [Identity checks](evidence/sharing.json.gz), [Datalevin measurements](evidence/datalevin.json.gz)
  and [raw captures with replay fixture](evidence/raw.tar.gz)
* [Build details](evidence/build.json), [M62 sources](evidence/source-m62.sha256),
  [M63 sources](evidence/source-m63.sha256), [tools](evidence/tools.sha256),
  [object files](evidence/objects-m63.json) and [cache records](evidence/cache-seed-m63.json)
