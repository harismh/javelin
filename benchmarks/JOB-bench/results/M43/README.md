# M43 · Adaptive dense scan windows

The production planner's byte-sized windows reduce the two dense single-table
counts to approximately **31 seconds** on the same 85.10 GiB database used by
[M42](../M42/README.md). The freshly built M42 control took 100.53 seconds on
the source and 191.02 seconds on the target. Both engines counted exactly
147,250,014 owners in each scan and read essentially the same physical bytes.
Primed selective and fused-minimum controls also expose some additional
resident-cache processing cost.

## Fresh matched out-of-core observations

Both engines read the identical immutable revision 15 file. The single-table
queries each have 32 signed 64-bit payload predicates and encompass 152 million
owners. The two wide joins retain M42's packed-reference plan and its
4,063,232-owner block. They serve as disk-intensive regression controls.

| Shape | Exact count | M42 (s) | M43 (s) | M42/M43 | Disk reads GiB M42/M43 | Peak footprint MiB M42/M43 | Peak resident GiB M42/M43 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dense source | 147,250,014 | 100.530 | 31.251 | 3.217× | 36.256 / 36.261 | 154.12 / 122.12 | 6.45 / 6.51 |
| Dense target | 147,250,014 | 191.023 | 30.999 | 6.162× | 36.270 / 36.262 | 154.51 / 121.95 | 5.83 / 6.55 |
| Wide source/target join | 144,875,020 | 62.673 | 63.125 | 0.993× | 73.083 / 73.087 | 127.93 / 128.02 | 6.41 / 6.45 |
| Wide target-prefix join | 18,109,386 | 10.651 | 10.895 | 0.978× | 10.475 / 10.509 | 80.18 / 81.90 | 5.38 / 6.06 |

The dense M43 windows shrink from 16,777,216 to 4,194,304 preferred rows.
This matches the 32 MiB per-column advice interval when physical values are
eight bytes. The M43 source and target observations are within 0.82% of one
another in elapsed time. The corresponding charged process footprints are
about 21% lower than M42, while sampled resident memory remains near 6 GiB.

The measured M42 target baseline encountered unusually slow physical I/O.
The archived M42 source and target observations were 75.346 and 89.824
seconds. Relative to those historical observations, M43's new source and
target are 2.41× and 2.90× quicker respectively. These historical ratios
are context for throughput variability. The primary figures above use fresh
paired observations, with M42 first for the source and M43 first for the
target. Each side's physical reads exceed machine RAM. Each arm has one
observation per full-size shape. The unchanged packed joins vary by +0.72%
and +2.30% in elapsed time, with closely comparable disk traffic.
The [direct observations](evidence/full.json) and
[raw query and sampler archive](evidence/full-observations.tar.gz) retain
these eight checked executions.

## Held-out counts and minima

The [additional checked forms](tools/adaptive43.py) use independent residue
and domain calculations. Each shape has two reversed fresh-process pairs.
The first and second values below follow chronological pair order within
each engine. Time is in seconds and physical reads are decimal GB.

| Shape | Exact answer | M42 clocks | M43 clocks | M42 reads GB | M43 reads GB |
|---|---|---:|---:|---:|---:|
| Thirteen distinct source payloads | 150,070,318 | 30.855, 37.507 | 12.560, 12.642 | 13.767, 15.839 | 15.839, 15.818 |
| Target rank prefix plus 32 payloads | 18,406,378 | 48.017, 0.804 | 4.455, 1.184 | 4.946, 0.024 | 1.300, 0.217 |
| Sparse equality plus six payloads | 148,438 | 34.415, 31.755 | 29.777, 28.021 | 8.514, 8.530 | 8.545, 8.533 |
| Four-byte string offset and eight payloads | 150,812,502 | 23.298, 27.416 | 8.666, 8.510 | 9.933, 9.956 | 9.952, 9.946 |
| General minimum, five payload filters | `[[1]]` | 16.103, 16.628 | 8.308, 7.595 | 7.305, 7.261 | 5.756, 2.958 |
| Fused numeric minimum | `[[-152000000]]` | 11.066, 0.206 | 0.321, 0.268 | 1.757, <0.001 | 0.112, <0.001 |

The dense thirteen-column median improves 2.71×, with M43 reading at least
as many physical bytes as the prior engine across its observed runs. The
string-offset and eight-long shape has closely matched traffic and improves
2.95× at the median. The sparse equality retains the prior 16,777,216-row
window on both builds and reads the same approximately 8.5 GB each time.
Its elapsed-time variation characterizes the retained sparse plan.

The wide selective target prefix uses a 4,063,232-owner M43 window, accounting
for the 33 eight-byte inputs within the 1 GiB logical input budget. The first
long M42 observation has considerably more physical traffic than the first
M43 observation. The reversed second pair runs much quicker as the operating
system cache fills. The general five-filter minimum selects 4,194,304
preferred rows in M43, compared with 134,217,728 in M42. Its physical read
volumes also differ across successive observations. The fused minimum records
the M43 kernel's 4,194,304-row block under `:kernel :block-rows`. Its first
M42 observation reads substantially more disk bytes, and its subsequent
near-resident M43 observation is 62 ms longer than the M42 observation.

### Targeted resident recheck

The two cache-sensitive shapes were repeated without competing native QA or
compilation. For each shape, an M43 and then an M42 prime preceded two
reversed fresh-process pairs. The [resident recheck](evidence/resident.json)
keeps all primes and individual scored observations. Physical disk reads in
this table are decimal MB.

| Shape | M42 scored seconds | M43 scored seconds | M42 reads MB | M43 reads MB | Median change |
|---|---:|---:|---:|---:|---:|
| Target prefix | 0.748308, 0.788334 | 0.848578, 0.981888 | 1.10, 30.10 | 11.75, 83.69 | +19.1% |
| Fused numeric minimum | 0.193786, 0.192225 | 0.257579, 0.312432 | 0, 0.15 | 0.61, 17.76 | +47.7% |

Both forms retain their exact answers. In the first near-resident fused
minimum pair, the M43 query takes about 64 ms longer with only 606,208 sampled
physical bytes read. This indicates real warm execution overhead on the
paged minimum shape. The median additionally incorporates the higher second
M43 disk traffic. The target-prefix candidate also incurs more sampled disk
traffic in both scored runs, making its elapsed-time difference partially
cache-sensitive. These costs accompany the measured large dense scan gains.

### Observed scan mechanism

The [separately instrumented traces](evidence/diagnostics.json) count successful
scope-limited advisory calls and the bytes requested. These counts describe
the actual windows and physical advice requests. Their instrumentation and
overlap with later preparatory QA exclude their clocks from the scored pairs.

| Shape | Actual windows M42 / M43 | Largest window M42 / M43 | Hint calls M42 / M43 | Advised bytes M42 / M43 |
|---|---:|---:|---:|---:|
| Dense thirteen fields | 20 / 39 | 7,999,999 / 4,194,304 | 247 / 494 | 8,287,944,704 / 15,807,929,624 |
| Target prefix | 20 / 39 | 7,999,997 / 4,063,232 | 65 / 130 | 2,181,038,080 / 4,159,996,864 |
| Sparse equality | 19 / 19 | 8,000,000 / 8,000,000 | 0 / 0 | 0 / 0 |
| Fused numeric minimum | — | kernel block 4,194,304 in M43 | 0 / 38 | 0 / 1,215,994,376 |

The dense thirteen-field scan reads 15,808,000,000 logical value bytes.
The M43 hint requests cover almost the entire span. Equality retains the
same physical windows and zero requests. The fused path adds bounded advice
to its numeric filter column within the paged minimum kernel. It reduces
physical pieces directly outside the general window visitor.

## Primed narrower and relational regression controls

Each narrow shape had a verified prime per engine, followed by two reversed
pairs. The [observations](evidence/controls.json) retain exact answers,
individual clocks, sampled physical reads and both memory measures.

| Shape | M42 median ms | M43 median ms | Change |
|---|---:|---:|---:|
| Numeric selective | 28.671 | 28.332 | −1.18% |
| Numeric broad | 106.499 | 110.538 | +3.79% |
| Exact string | 43.741 | 46.624 | +6.59% |
| Clustered selective count | 29.164 | 27.847 | −4.52% |
| Clustered broad count | 247.921 | 246.398 | −0.61% |
| Shuffled selective count | 404.742 | 401.470 | −0.81% |
| Shuffled broad count | 517.884 | 568.118 | +9.70% |
| Shuffled broad minima | 1,604.605 | 1,381.775 | −13.89% |

The exact-string calls read no sampled physical disk bytes in either scored
pair and add approximately 3 ms to the median. The slower M43 shuffled broad
count reads 48.5 MB from disk, and its other scored call takes 515.940 ms
with zero measured physical disk reads. Both M42 calls take 517–518 ms.
Shuffled broad minima retain unequal physical disk traffic across the scored
observations.

The relational controls use the same private legacy JOB snapshot and the
pinned STATS-CEB prepared columns. JOB checks every one of its 113 published
answers. STATS-CEB checks all 146 scalar cardinalities. Each engine executes
one checked prime and two scored passes in reversed order. All 1,554
answers across the two datasets and six passes per dataset match their
independent references.

| Workload | M42 scored seconds | M43 scored seconds | Median change |
|---|---:|---:|---:|
| JOB, 113 queries | 4.003908, 4.005208 | 3.986583, 4.011994 | −0.13% |
| STATS-CEB, 146 queries | 0.515954, 0.523636 | 0.518693, 0.524851 | +0.38% |

The [relational summary](evidence/relational.json) records immutable input
fingerprints, query totals and process metrics. The
[per-query clocks](evidence/relational-per-query.csv) include the primes and
both scored pairs.

## Dataset, timing and reproducibility

The raw fixture has 10,783,058,824 facts and 304,000,000 owners across 71
attributes. Its stored size is 91,372,257,280 bytes. Every regenerated input
catalog and blob matches the archived M42 input manifest. Its SHA-256 is
`6bf8487e9d15d884f419d3090046973bdb35cb05bf6230fa1d48217033222ee9`.
The admitted DLMDB file also matches the prior M42 and M41 store byte for
byte, with SHA-256
`bcd661512142cd439c67f9d6a671de6f8658b4df3b72993e1a7407bc9496013f`.
The [storage fingerprint](evidence/storage.json) verifies this SHA-256 again
after the full read-only suite.

The host is an Apple M4 Pro with 14 logical CPUs and 24 GiB of physical
memory. The two query builds use fresh native Jank `-O 3` object directories from
[M42's frozen source](m42-source.sha256) (commit `0bd98da6`) and
[M43's frozen source](m43-source.sha256), recreatable from the baseline with
the [production source patch](source.patch). The exact executables and toolchain
are recorded in [build.json](build.json). Input generation, preparation and
compilation occurred before scored queries. The full M42 regeneration
admission took 616.757 seconds across 15 groups and overlapped preparatory
compiles and QA. The primary pairs ran serially after those other operations
finished. Each query starts in a new process while retaining the OS file
cache. The clocks cover public `d/q` after opening the pinned revision and
verifying its preferred plan. The 100 ms Darwin process sampler records
cumulative physical read bytes and peaks of both charged physical footprint
and resident memory, including process setup and execution.

## Archived SQL context

The [M42 DuckDB observations](../M42/README.md#duckdb-stored-table-sql-comparison)
used equivalent stored tables and independently checked the same counts.
These DuckDB v2.0.1 numbers are historical observations on the same host and
are included alongside fresh M43 measurements as storage-format and thread
count context. The SQL automatic-compression database occupied 21.67 GiB and
the forced-uncompressed database occupied 89.12 GiB.

| Engine/storage | Threads | Source (s) | Target (s) | Wide join (s) | Prefix join (s) |
|---|---:|---:|---:|---:|---:|
| Javelin M43 raw, fresh | 1 | 31.251 | 30.999 | 63.125 | 10.895 |
| DuckDB auto, archived M42 | 1 | 15.257 | 17.088 | 51.871 | 4.193 |
| DuckDB auto, archived M42 | 14 | 2.195 | 2.308 | 22.995 | 0.616 |
| DuckDB uncompressed, archived M42 | 1 | 72.799 | 83.504 | 193.191 | 35.385 |
| DuckDB uncompressed, archived M42 | 14 | 10.367 | 10.334 | 44.830 | 2.870 |

The automatic DuckDB representation reads substantially fewer bytes because
the repeated 10-bit payload values compress well. M43's raw full-scan and
join pairs read the same bytes as M42. The M43 work targets the efficiency of
that physical access pattern while preserving single-worker execution.

## Reproduce the matched study

From the repository root, create fresh source and data directories and build
both revisions. The saved patch reproduces the M43 source manifest exactly.
The JOB archive and STATS-CEB prepared inputs are the same ones documented in
the [JOB](../../README.md) and [STATS-CEB](../../../stats-ceb/README.md) reports.

```sh
report=benchmarks/JOB-bench/results/M43
old_report=benchmarks/JOB-bench/results/M41
scratch=$(mktemp -d)
mkdir "$scratch/m42-src" "$scratch/m43-src"
git archive 0bd98da6 src | tar -xf - -C "$scratch/m42-src"
cp -R "$scratch/m42-src/src" "$scratch/m43-src/src"
patch -p1 -d "$scratch/m43-src" < "$report/source.patch"

for rev in m42 m43; do
  sh "$report/tools/build.sh" "$scratch/$rev-src/src" "$scratch/$rev-build" \
    scale41 wide42 adaptive43 job-bench stats-bench
done
c++ -std=c++20 -O3 "$old_report/tools/generate.cpp" -o "$scratch/generate"
"$scratch/generate" "$scratch/input" 152000000 8000003
python3 -B "$report/../M42/tools/admit42.py" "$scratch/admission" \
  --build "$scratch/m42-build" --database "$scratch/database" --input "$scratch/input"
mkdir "$scratch/job-private"
"$scratch/m42-build/job-bench" --prepare target/jank/job-rev-21 "$scratch/job-private"
sh "$report/tools/study43.sh" "$scratch/results" "$scratch/database" "$scratch/input" \
  "$scratch/m42-build" "$scratch/m43-build" "$scratch/job-private"

for shape in target-prefix32 source-fused-min; do
  python3 -B "$report/tools/adaptive43.py" "$scratch/resident" \
    --database "$scratch/database" --input "$scratch/input" \
    --build m43 "$scratch/m43-build" --build m42 "$scratch/m42-build" \
    --label prime --shapes "$shape"
  python3 -B "$report/tools/adaptive43.py" "$scratch/resident" \
    --database "$scratch/database" --input "$scratch/input" \
    --build m42 "$scratch/m42-build" --build m43 "$scratch/m43-build" \
    --label score --rounds 2 --shapes "$shape"
done
```

Run the scored pairs serially with other heavy native work idle. The raw
result and sampled-memory files remain in scratch. The scripts independently
check every answer and summarize each observation.
