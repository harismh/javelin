# M44 · Adaptive lossless integer encoding

The complete 10.78-billion-fact synthetic database occupies **21.76 GiB**
after native integer encoding, compared with 85.10 GiB in the raw M43
fixture. This is a 3.91× reduction in file bytes. All 10,783,058,824 facts,
304 million owners, 71 attributes and revision 15 survived admission and
reopening. Every persisted segment retains its logical-value statistics.
On this stored fixture the two full single-side counts finish in 19.62
seconds each and the wide join finishes in 39.15 seconds. Compression also
has a warm decoding cost on several held-out numeric and real JOB queries.

## Same logical input, new physical representation

Both physical stores originate from the deterministic M41 input. All 4,197
catalog and blob files regenerated for M43 match the archived M42 manifest.
The M44 store was admitted from those exact files via the ordinary
`d/fill-columns-lazy!` API.

| Storage property | Raw M43 | Encoded M44 |
|---|---:|---:|
| Data file bytes | 91,372,257,280 | 23,368,679,424 |
| Allocated file GiB | 85.10 | 21.76 |
| Payload value bytes (both sides) | 77,824,000,000 | 12,160,039,502 |
| All physical value bytes | 83,904,000,000 | 15,903,041,342 |
| String pool bytes | 6,080,000,000 | 6,080,000,000 |
| Encoded / raw segments | 0 / 1,394 | 1,314 / 80 |

Every encoded segment on this particular full fixture selects a signed
frame, with the dominant 1,216,000,000-byte payload columns stored in
approximately 190,000,000 bytes each. The repeating numeric values usually
need ten bits per cell. Variable ranges and very short terminal pieces
select widths individually. The 32-bit references, label offsets and text
pools retain their existing physical layout. Actual per-attribute codecs,
physical lengths, logical lengths and bit widths are recorded in the
[independent persistent header audit](evidence/full-encodings.ednl), which
reads the codec header independently of the query decoder. The [reopened
layout](evidence/full-layout.ednl) verifies the stored bounds counts.

The raw fixture's SHA-256 is
`bcd661512142cd439c67f9d6a671de6f8658b4df3b72993e1a7407bc9496013f`.
The newly encoded file's SHA-256 is
`87c107f1b1faaf07c3b709a1911ec0f50f82704bac58529844d5f876cf9912d9`.

The sum of the full encoded preparation admission clocks is 418.413
seconds. The raw M42 preparation for M43 took 616.757 seconds. Both
preparations overlapped other builds and QA, so these are records of the
actual preparation runs. The maximum sampled physical footprint during
the encoded preparation was 3.46 GiB. The matched smaller admission study
below supplies the controlled admission-cost comparison. The
[full preparation observations](evidence/full-admission.json) retain group
clocks, physical file growth, sampled process metrics and the full file
fingerprint.

The [archived M42 DuckDB comparison](../M42/README.md#duckdb-stored-table-sql-comparison)
used equivalent logical rows. Its auto-compressed stored tables occupied
21.67 GiB. The M44 encoded Javelin file is within 0.10 GiB of that historical
DuckDB file size. The uncompressed DuckDB file occupied 89.12 GiB. The
separate storage representations include different physical owner-ID and
metadata layouts.

## Fresh full-scale query pairs

Every shape runs through the ordinary public `d/q` entrypoint in a fresh
process. The raw M43 and encoded M44 files hold exactly the same logical
input with separate immutable physical representations. Query order reverses
by shape. Actual physical reads identify the observed cache and storage
conditions.

| Query | Exact count | M43 s | M44 s | M43/M44 | Disk read GB M43/M44 | Peak footprint MiB M43/M44 | Peak resident GiB M43/M44 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dense source | 147,250,014 | 28.796 | 19.622 | 1.468× | 38.900 / 6.116 | 122.12 / 110.21 | 7.00 / 5.65 |
| Dense target | 147,250,014 | 27.900 | 19.624 | 1.422× | 38.951 / 6.102 | 122.14 / 110.12 | 6.98 / 5.42 |
| Wide source/target join | 144,875,020 | 56.503 | 39.146 | 1.443× | 78.466 / 12.813 | 127.98 / 97.93 | 6.91 / 6.57 |
| Wide target prefix | 18,109,386 | 9.129 | 6.570 | 1.390× | 11.281 / 1.241 | 81.32 / 81.88 | 6.75 / 1.78 |

The full scans preserve the 4,194,304-row preferred scan window and the
wide joins preserve their packed-reference block. The two encoded dense
scans read about 6.1 GB per side, versus about 39 GB of raw physical
storage. The reduction in physical I/O is more pronounced than the elapsed
time improvement because the predicates now also decode packed integers.
Each full shape is one direct observation per representation.

| Additional full-store shape | Exact answer | M43 s | M44 s | Disk read GB M43/M44 |
|---|---|---:|---:|---:|
| Fused numeric minimum | `[[-152000000]]` | 5.262 | 3.047 | 2.310 / 0.691 |
| Mixed string offset and eight longs | 150,812,502 | 6.877 | 5.292 | 9.625 / 1.522 |
| Sparse equality and six longs | 148,438 | 27.462 | 4.955 | 8.532 / 1.367 |
| Selective numeric range | 1,001 | 0.225 | 0.135 | 0.072 / 0.030 |
| Shuffled selective count | 941,180 | 1.008 | 0.931 | 0.666 / 0.616 |

All shapes retain the expected exact result. The sparse equality scan has a
5.54× elapsed-time ratio and substantially smaller sampled physical reads.
The raw references remain unchanged in the shuffled count. The
[full query observations](evidence/full-queries.json) keep the individual
exact answers, plans and memory samples. The [raw observation
archive](evidence/full-observations.tar.gz) also retains the native outputs
and sampler counters. The [post-query storage
fingerprints](evidence/full-storage-verified.json) confirm both complete
database files retained their previously verified SHA-256 values.

For equivalent SQL statements, the historical M42 DuckDB auto-compressed
one-thread source, target, full join and prefix observations were 15.257,
17.088, 51.871 and 4.193 seconds. Its historical 14-thread observations were
2.195, 2.308, 22.995 and 0.616 seconds. These [archived SQL
comparisons](../M42/README.md#duckdb-stored-table-sql-comparison) give
compression and thread-count context for the fresh single-worker M44
measurements.

## Matched held-out integer distributions

The independent [held-out generator](tools/generate44.cpp) creates eight
attributes over eight million owners in four unequal physical pieces per
attribute. Each raw attribute has 64,000,000 physical value bytes. Both
engines receive the same values and per-attribute validity bitmaps. A separate input-byte oracle calculates
every expected count, minimum and sampled entity before query execution.
The sparse attribute contains 470,588 facts (5.88% of the owner domain).
All eight inputs are fingerprinted and primed before each production
admission, with the priming work outside the import clocks.

| Distribution | M44 encoding | Width (bits) | M44 value bytes |
|---|---|---:|---:|
| Constant −749 | Frame | 0 | 128 |
| Narrow signed values | Frame | 12 | 12,000,130 |
| Offset near `INT64_MIN` | Frame | 11 | 11,000,131 |
| Five values including both signed extremes | Dictionary | 3 | 3,000,291 |
| Ascending values | Frame | 21 | 21,000,129 |
| Full-width high-entropy integers | Raw | 64 | 64,000,000 |
| 5.88%-present signed values | Frame | 21 | 21,000,129 |
| Different signed bases per piece | Frame | 8 | 8,000,128 |

The raw fallback stores exactly the original 64,000,000 random value bytes.
The wide-range five-value column instead chooses a three-bit dictionary.
The sparse and offset cases exercise the presence bitmap and the signed
base arithmetic at extreme values.

| Measured physical property | M43 | M44 |
|---|---:|---:|
| Data file bytes | 520,749,056 | 148,766,720 |
| Allocated bytes | 520,749,056 | 156,434,432 |
| Sum of clean admission clocks, s | 0.339363 | 0.469439 |

The data file is 3.50× smaller (3.33× using allocated filesystem bytes).
The admission clocks increase 38.3%. The dictionary group accounts for
most of the additional admission clock, taking 0.161 s in M44 and 0.033 s
in M43. The [held-out summary](evidence/heldout.json) records every group and
each engine's per-query observations.

The resident query controls execute the same public Datalog forms. Each
engine has a checked prime and two reversed scored observations. Individual
scored queries have zero sampled physical disk bytes, apart from extremely
small traffic on two observations. This isolates the CPU cost of decoding
well-compressed values while the stored data is resident.

| Query | M43 median ms | M44 median ms | M44/M43 time |
|---|---:|---:|---:|
| Constant count | 9.322 | 9.541 | 1.02× |
| Narrow signed range | 13.611 | 32.555 | 2.39× |
| Extreme offset range | 13.225 | 40.385 | 3.05× |
| Dictionary inequality | 28.598 | 50.415 | 1.76× |
| Ascending range | 11.847 | 24.303 | 2.05× |
| Full-width random range (raw) | 35.530 | 36.125 | 1.02× |
| Sparse signed range | 5.918 | 6.294 | 1.06× |
| Piecewise drift inequality | 12.633 | 20.924 | 1.66× |
| Dictionary minimum | 1.899 | 6.265 | 3.30× |
| Mixed five-attribute count | 22.831 | 15.258 | 0.67× |

The storage reduction has a measurable warm decoding cost for several
dense numeric predicates. The uncompressible raw fallback remains near
its previous resident time. The mixed five-attribute result improves
1.50× at the median. All checked query results match the independent
raw-input oracle, including the dictionary minimum at the signed lower
bound. A separate point test verified 534 complete entities on each engine,
covering piece boundaries and both present and absent sparse values.

## Real JOB and compatibility controls

The archived JOB snapshot was prepared in a private copy, dumped and
repacked to ordinary segmented inputs. Both builds admitted the same 21
groups with the public lazy column writer. Each result retained all
277,878,454 facts, 81 attributes and 385 nonempty physical segments. The
input tree and both database files were independently fingerprinted.

| JOB observation | M43 | M44 |
|---|---:|---:|
| Data file bytes | 3,519,561,728 | 3,236,511,744 |
| Allocated file bytes | 3,529,146,368 | 3,246,243,840 |
| Frame / dictionary / raw segments | 0 / 0 / 385 | 29 / 16 / 340 |
| Admission wall seconds | 6.916 | 3.764 |
| Admission sampled disk-read GB | 1.453 | 0.149 |
| Primed 113-query suite, scored seconds | 3.835, 3.873 | 4.365, 4.320 |

The real JOB file shrinks by 8.04%. Its larger population of raw references,
strings and other unchanged physical pieces limits the file-size reduction.
The admission wall times encounter substantially different measured
physical input traffic even after separate file priming. The warm query
suite median rises from 3.854 to 4.342 seconds (+12.67%), with negligible
physical disk traffic in every scored pass. The largest absolute
per-query increase is 8.50 ms on query 22c. Query 1b changes from 4.46 to
10.35 ms, the largest relative increase. Six queries have lower medians.
All 678 query answers across the scored and prime passes match the original
reference. The [JOB summary](evidence/job.json) preserves every individual
clock and the [encoded attribute audit](evidence/job-m44-encodings.ednl)
records the 45 encoded physical segments.

The [selected-plan diagnostic](evidence/job-regression-plans.ednl) on the
loaded encoded store reports `:semijoin-minima` for both 1b and 22c, with
the general multi-alias reduction selected. The 1b output includes all
three encoded production-year pieces, together with raw string outputs.
The three 22c output attributes use raw pieces. Its encoded input references
and predicates can still contribute decoding work during the joins.

For backwards compatibility, both engines additionally read the same
previously admitted raw legacy JOB and STATS-CEB snapshots. The legacy JOB
suite median changes from 3.881104 to 3.932378 seconds (+1.32%). The 146-query
STATS-CEB median changes from 0.501894 to 0.503095 seconds (+0.24%). All 1,554
answers including the primes match throughout these two existing raw-input
controls. See the [legacy summary](evidence/legacy.json) and
[individual query clocks](evidence/legacy-per-query.csv).

To isolate the newly admitted JOB slowdown, a separate checked series runs
both M43 and M44 on the *same raw repacked M43 file*. Its scored medians are
3.773220 and 3.814566 seconds (+1.10%), with negligible measured physical
traffic. The [raw-only isolation](evidence/job-raw-isolation.json) reproduces
all 678 answers across the same prime and reversed-pair schedule. Most of
the +12.67% warm cost on the encoded JOB representation is associated with
reading the encoded data.

## Private decoder diagnostic

A private bounded-load reader candidate was tested separately from the
production M44 implementation. Both native readers are compiled into one
Jank `-O 3` translation unit. They share identical resident raw input and
encoded buffers and independently checked sums and predicate counts. The
three reversed loop repetitions per arm use four scans of four million
values per observation. The [microbenchmark
summary](evidence/reader-micro.json) records both decoder definitions' source
hashes and CPU and wall clocks. The exact private
[candidate patch](evidence/reader-candidate.patch) applies to the scored M44
codec source.

| Physical representation | Baseline ns/value | Candidate ns/value | Decoder-loop speedup |
|---|---:|---:|---:|
| Frame, 10 bits | 2.826 | 2.310 | 1.223× |
| Frame, 12 bits | 2.841 | 2.511 | 1.132× |
| Frame, 23 bits | 3.223 | 2.565 | 1.257× |
| Dictionary, 3 bits | 3.057 | 2.115 | 1.446× |
| Raw signed integer | 1.613 | 1.245 | 1.296× |
| Constant frame, 0 bits | 1.365 | 2.004 | 0.681× |

All 36 loop observations verified the same independent checksums. The
[individual observations](evidence/reader-micro.csv) also retain CPU
nanoseconds. The earlier native query and import comparisons use the frozen
production reader. This micro characterizes the private variant on resident
buffers.

A second candidate adds a shortcut for zero-bit constant frames and
dictionaries. The same native translation-unit microbenchmark, repeated on
the frozen baseline, observes the following results.

| Physical representation | Baseline ns/value | Candidate 2 ns/value | Decoder-loop speedup |
|---|---:|---:|---:|
| Frame, 10 bits | 2.649 | 2.309 | 1.147× |
| Frame, 12 bits | 2.579 | 2.564 | 1.006× |
| Frame, 23 bits | 3.215 | 2.561 | 1.255× |
| Dictionary, 3 bits | 3.131 | 2.176 | 1.439× |
| Raw signed integer | 1.677 | 1.280 | 1.311× |
| Constant frame, 0 bits | 1.328 | 1.274 | 1.042× |

The revised candidate matches all 36 independent observation checksums.
The [protected-tail oracle](tools/codec_reader_oracle44.cpp) independently
checks 613,582 values across every bit width from 0 through 64, unaligned
row positions, protected terminal pages and signed frame/dictionary extrema.
It passes using the exact candidate source ultimately promoted with the M45
read-set guard. The [candidate patch](evidence/reader-candidate2.patch),
[same-TU summary](evidence/reader-micro2.json),
[individual timings](evidence/reader-micro2.csv), and
[native oracle result](evidence/reader-proof2.json) preserve this decision.
See [M45](../M45/README.md) for final engine-level measurements. The M44
production measurements above preserve the original reader.

## Frozen native builds

M44 retains the [M43 source](../M43/m43-source.sha256) as its serial raw
predecessor. The [M44 source manifest](m44-source.sha256) and
[production patch](source.patch) identify the scored encoded engine.

A targeted Jank execution test passed before a fresh native AOT build
exposed undeclared codec functions in macro-expanding compilation units.
Guarded reader declarations were then added at all those compilation
points, and the corrected full AOT build succeeded. That build admitted
the full fixture. A later broad planner test identified an encoded
unsegmented minimum contract issue. The two query modules were corrected
to retain the typed fused minimum path. The [query repair](evidence/query-repair.patch),
[preparation source manifest](evidence/admission-source.sha256) and
[preparation build record](evidence/admission-build.json) preserve the exact
earlier import binary and source. The query-only repair leaves the stored
format and codec writer unchanged. The corrected query build invalidates both
changed namespaces, their transitive callers, and benchmark entrypoints in
separate cloned native caches. The [cache refresh record](evidence/cache-refresh.json)
lists the invalidated modules and original retained object hashes. Jank also
recompiled 71 of the 72 retained objects itself, so the resulting scored
engine effectively received a fresh native build. The build record preserves
the actual object comparison.

## Reproduce the comparison

Recreate the [M43 raw input and store](../M43/README.md#reproduce-the-matched-study)
first. Use the same separate scratch directories for each admission.

```sh
report=benchmarks/JOB-bench/results/M44
m43=benchmarks/JOB-bench/results/M43
# These variables name the recreated M43 source/build/raw-store/input paths.
mkdir "$scratch/m44-src"
cp -R "$scratch/m43-src/src" "$scratch/m44-src/src"
patch -p1 -d "$scratch/m44-src" < "$report/source.patch"
sh "$m43/tools/build.sh" "$scratch/m44-src/src" "$scratch/m44-build" \
  scale41 compression44 adaptive43 wide42 job-bench stats-bench admit-job parallel45
sh "$m43/tools/build.sh" "$scratch/m43-src/src" "$scratch/m43-build" \
  compression44 dump-job admit-job

python3 -B "$report/tools/compression44.py" "$scratch/full-admission" \
  --input "$scratch/input" --n 152000000 --fixture scale --skip-queries \
  --arm m44 "$scratch/m44-build" "$scratch/encoded-db"
c++ -std=c++20 -O3 "$report/tools/generate44.cpp" -o "$scratch/generate44"
"$scratch/generate44" "$scratch/heldout-input" 8000000 2000003
python3 -B "$report/tools/compression44.py" "$scratch/heldout-results" \
  --input "$scratch/heldout-input" --n 8000000 --fixture heldout \
  --arm m43 "$scratch/m43-build" "$scratch/heldout-raw" \
  --arm m44 "$scratch/m44-build" "$scratch/heldout-encoded"

mkdir "$scratch/job-dump"
"$scratch/m43-build/dump-job" "$scratch/job-private" "$scratch/job-dump"
c++ -std=c++20 -O3 benchmarks/JOB-bench/results/M39/tools/repack_job.cpp -o "$scratch/repack-job"
"$scratch/repack-job" "$scratch/job-dump" "$scratch/job-input" 1048573
python3 -B "$report/tools/job44.py" "$scratch/job-results" \
  --input "$scratch/job-input" --archive target/jank/job-rev-21 \
  --arm m43 "$scratch/m43-build" "$scratch/job-raw" \
  --arm m44 "$scratch/m44-build" "$scratch/job-encoded"
python3 -B "$report/tools/job44.py" "$scratch/job-raw-isolation" \
  --input "$scratch/job-input" --archive target/jank/job-rev-21 --read-only \
  --arm m43 "$scratch/m43-build" "$scratch/job-raw" \
  --arm m44 "$scratch/m44-build" "$scratch/job-raw"

python3 -B "$m43/tools/regression43.py" "$scratch/legacy-results" \
  --archive target/jank/job-rev-21 --job "$scratch/job-private" \
  --stats target/jank/stats-ceb --build m43 "$scratch/m43-build" \
  --build m44 "$scratch/m44-build"
python3 -B "$report/tools/scale44.py" "$scratch/full-results" \
  --input "$scratch/input" --arm m43 "$scratch/m43-build" "$scratch/database" \
  --arm m44 "$scratch/m44-build" "$scratch/encoded-db" \
  --shapes payload-source-broad payload-target-broad out-of-core-join wide-prefix-join \
    source-fused-min source-mixed9 source-sparse7 numeric-selective shuffle-selective-count
```

For the private reader diagnostic, apply its saved evidence patch to a
separate copy of the M44 source and invoke `tools/codec_micro44.py` with the
two `integer_codec.jank` files. Both decoder implementations compile in one
native AOT module, which verifies each scan's independent checksum.

```sh
mkdir "$scratch/reader2-src"
cp -R "$scratch/m44-src/src" "$scratch/reader2-src/src"
patch -p1 -d "$scratch/reader2-src" < "$report/evidence/reader-candidate2.patch"
baseline="$scratch/m44-src/src/javelin/columns/integer_codec.jank"
candidate="$scratch/reader2-src/src/javelin/columns/integer_codec.jank"
python3 -B "$report/tools/codec_micro44.py" "$scratch/reader2-micro" \
  --baseline "$baseline" --candidate "$candidate" --cache-seed "$scratch/m44-build/cache"
python3 -B "$report/tools/codec_reader_oracle44.py" "$scratch/reader2-proof" \
  --baseline "$baseline" --candidate "$candidate"
```
