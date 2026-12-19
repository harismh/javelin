# Filtering compressed integers on the Join Order Benchmark

Comparing packed offsets directly cut the median time for all 113 IMDb
queries from **4.251 s to 3.816 s** on the compressed store. In the
[six-round comparison](#matched-candidate-validation), the revised
engine finished sooner on the compressed store than on the raw store
in every round. The compressed file remained 8.04% smaller.

The [M44](../M44/README.md#real-job-and-compatibility-controls) and
[M45](../M45/README.md#final-relational-regression-check) reports
compared raw and encoded columns across different builds. To isolate
the cost of the layout, we first ran both stores with one native binary
built from `bd7d09de`. Then we changed the numeric filter and ran
both builds on both stores. All measurements used a 14-core Apple M4
Pro with 24 GiB of RAM.

The original read-only JOB revision 21 archive is copied and prepared in
private scratch. Its raw group files are repacked into the historical
1,048,573-row physical segments. The [input proof](evidence/input-proof.json)
verifies the archive hash before and after extraction and the entire
6,052-file input tree against the M44 fingerprint. Both stores hold the
same revision, 277,878,454 facts and the same logical segmented inputs.

The [driver](tools/paired_job.py) opens a fresh native process for
every pass. The database opens before timing starts. Each query clock
covers `d/q` through collection of the result rows. We record one
warm-up pass per configuration separately from the six scored rounds.
We reverse the order of the configurations each round. The driver
checks every answer against the archived reference and compares the
database file hashes before and after the run. We time individual
operators in a separate process.

The [production baseline manifest](bd7d09de-source.sha256) identifies
the exact AOT source snapshot.

## Isolate storage representation

Both JOB stores were admitted through the same compiled benchmark entry
point. The raw arm uses a benchmark-only redefinition of the integer
encoder callback to persist raw values. The ordinary production query
binary is identical for the two arms. The [raw layout](evidence/job-raw-encodings.ednl)
has 385 raw segments, and the [encoded layout](evidence/job-encoded-encodings.ednl)
has 340 raw, 29 frame and 16 dictionary segments. Both stores have 81
attributes and exactly the archived fact count. The raw data file is
3,519,561,728 bytes and the encoded file is 3,236,511,744 bytes (8.04%
smaller).

| Interleaved pass | Raw wall s | Encoded wall s | Raw sampled disk bytes | Encoded sampled disk bytes |
|---|---:|---:|---:|---:|
| Prime | 10.811272 | 7.944919 | 1,778,724,864 | 861,429,760 |
| 0 | 4.105110 | 4.382286 | 65,536 | 1,671,168 |
| 1 | 3.952745 | 4.346394 | 0 | 1,183,744 |
| 2 | 3.953533 | 4.296478 | 65,536 | 4,096 |
| 3 | 4.029097 | 4.303268 | 32,768 | 65,536 |
| 4 | 3.979041 | 4.330126 | 81,920 | 65,536 |
| 5 | 3.960849 | 4.316203 | 49,152 | 65,536 |
| Scored median | **3.969945** | **4.323165** | | |

The current production binary reproduces an 8.90% warm regression
(353.22 ms across the suite) when its physical input is encoded. Each
of the six measured raw/encoded pairs favors raw under near-resident
conditions. All 1,582 prime and scored answers pass the independent
reference. Of the 113 per-query medians, 92 increase. The six-pass sums
and every individual query clock are preserved in the
[matched baseline summary](evidence/baseline-pairs.json).

## Direct operator attribution

The production query text and measured per-query deltas concentrate the
cost on numeric predicates. Eighty-one forms mention `production-year`
and account for +335.21 ms of the +339.48 ms sum of individual median
deltas. The 29 forms that reference none of the seven encoded attributes
sum to −4.77 ms in the same comparison.

In separate instrumented AOT processes, each of the 113 original query
forms is checked and measured under both physical representations. The
diagnostic intercepts the existing mask operations at their native-call
boundaries and records elapsed time, call counts, attribute and mask-domain
rows. Three instrumented passes per query supply independent operation
medians. These clocks include the called function's dispatch overhead
and are separate from the ordinary timings above.

| Summed per-query operator medians | Raw ms | Encoded ms | Encoded minus raw ms |
|---|---:|---:|---:|
| Numeric filter, `:title/production-year` | 125.505 | 459.445 | **333.940** |
| Numeric filter, `:title/episode-nr` | 5.602 | 14.479 | 8.877 |
| All numeric filters | 131.107 | 473.924 | 342.817 |
| Numeric output minimum | 0.092 | 0.086 | −0.006 |

The dominant path is `masks/numeric!`, which originally decoded every
active value before evaluating its logical bounds. For the 2.5-million
owner production-year domain, representative raw operations take
approximately 1.5–1.6 ms and encoded operations 5.9–6.3 ms. The raw
piece comparisons follow their specialized native path. The actual
semijoin-minima queries retain their earlier route. Their distinct
minimum projection costs are much smaller than the numeric predicate
cost.

The [operator delta summary](evidence/baseline-operator-deltas.json),
[full instrumented results](evidence/baseline-profile-full.json.gz) and
[raw native observations](evidence/baseline-raw-observations.tar.gz)
preserve all attributed calls, routes, per-query clocks and sampler
series. The operator totals are sums of per-query medians from the
diagnostic runs. They can differ from the median of whole-suite times.

## Candidate frame predicate

The candidate translates signed predicate bounds to unsigned frame
offsets once per physical piece. A bounded native vector loop unpacks
sixteen adjacent codes for frames with bit widths from one through eight
and applies the range directly to canonical 0/1 candidate bytes. It
handles independently clipped starting offsets, short terminal payloads,
and empty or inverted intervals. A sparse-aware scalar loop translates
the same bounds on wider safe frames. Dictionary pieces and frames whose
code ranges may overflow the signed output retain the original checked
decoder. The specialized raw predicate loop remains available.

The isolated [candidate patch](frame-mask.patch) changes only
`src/javelin/query/masks.jank`. The [candidate source manifest](candidate-source.sha256)
is verified against an independent patch application to the production
snapshot. The [guard-page oracle](tools/frame_mask_oracle.cpp) compiled
with the exact native definitions independently verifies 74,333,040
signed frame predicate cells across widths 0–64, clipped windows, sparse
candidate sets, terminal protected pages, inversion, empty bounds and
truncated frame errors. It also checks that dictionary and unsafe frame
descriptors decline the specialized path. See the
[native result](evidence/native-frame-oracle.json).

## Matched candidate validation

The original and candidate AOT engines read both of the already-admitted
immutable JOB stores. Each arm has one prime and six warm observations
with successive rounds in reverse order. The clocks sum the same 113
native query invocations in each pass.

| Round | Baseline raw s | Baseline encoded s | Candidate raw s | Candidate encoded s |
|---|---:|---:|---:|---:|
| 0 | 3.923890 | 4.236729 | 3.899788 | 3.813402 |
| 1 | 3.915485 | 4.284569 | 3.910098 | 3.825478 |
| 2 | 3.905665 | 4.282184 | 3.926678 | 3.800460 |
| 3 | 3.894173 | 4.253749 | 3.918198 | 3.818875 |
| 4 | 3.908976 | 4.244057 | 3.905700 | 3.836623 |
| 5 | 3.935151 | 4.248836 | 3.895094 | 3.810411 |
| Median | **3.912231** | **4.251293** | **3.907899** | **3.816139** |

Compression increased the baseline time by 8.67%. With the new filter,
the compressed store took 2.35% less time than raw. Compared with the
baseline, the revised engine took 10.24% less time on compressed data
and 0.11% less on raw data. The revised engine finished 69–126 ms
sooner on compressed data in every round. All 3,164 answers across
the 28 scored and priming passes match the reference. The physical files retain their
original hashes, compression ratio and fact count.

| Resource measure over scored passes | Baseline raw | Baseline encoded | Candidate raw | Candidate encoded |
|---|---:|---:|---:|---:|
| Median peak footprint, MiB | 230.85 | 232.38 | 231.77 | 228.86 |
| Median peak resident, GiB | 2.093 | 2.071 | 2.099 | 2.070 |
| Maximum sampled physical disk reads, bytes | 12,668,928 | 12,800,000 | 12,664,832 | 212,992 |

Most physical reads are negligible relative to the data files. Four
rounds (0, 1, 3, 5) have under 0.3 MB sampled disk reads for both
candidate arms and retain an 85–99 ms encoded advantage.

There are still 25/113 per-query medians in which candidate encoded
takes longer than candidate raw. The largest are 16d (+2.437 ms), 16c
(+1.996 ms) and 25c (+1.526 ms). The first two contain episode-number
predicates. The summed per-query median encoded-minus-raw difference
is −92.929 ms. Compared with baseline encoded, 17 individual medians
increase despite the suite improvement. See the
[four-arm summary](evidence/four-arm-pairs.json) for each query and
each resource observation.

## Operator mechanism after repair

The separately instrumented JOB profile was repeated with the exact
candidate AOT code and the same logical forms, giving the following
summed medians.

| Operator | Baseline raw ms | Baseline encoded ms | Candidate raw ms | Candidate encoded ms |
|---|---:|---:|---:|---:|
| Numeric, `:title/production-year` | 125.505 | 459.445 | 124.928 | 32.026 |
| Numeric, `:title/episode-nr` | 5.602 | 14.479 | 5.549 | 10.858 |
| All numeric masks | 131.107 | 473.924 | 130.477 | 42.884 |
| Numeric minimum | 0.092 | 0.086 | 0.085 | 0.086 |

The production-year mask cost falls by 427.419 ms in this diagnostic.
Its raw cost stays similar, and the episode-number mask cost still
has a 5.309 ms encoded penalty. The measured frame filtering path
accounts for the dominant earlier regression. The diagnostic
[operator deltas](evidence/candidate-operator-deltas.json) and
[complete profile](evidence/candidate-profile-full.json.gz) preserve
all instrumented query and operator observations.

## Independent controls

The held-out fixture has 1,000,000 owners across eight attributes,
262,139-row physical blocks and independently calculated answers.
Both representations were admitted using the same baseline engine
and read by both AOT engines. Raw comprises 32 raw pieces. Encoded
comprises 24 frames, four dictionaries and four raw pieces. The
generator includes signed and offset frames, a constant, ascending
values, high entropy, irregular low-cardinality values, 1-in-17
presence, and drifting bases. Each shape receives a prime and two
reversed scored passes per arm. Every query and all 534 point entity
checks per arm pass. Point timings are single observations.

| Query (frame width or representation) | Baseline raw ms | Baseline encoded ms | Candidate raw ms | Candidate encoded ms |
|---|---:|---:|---:|---:|
| Constant (0-bit) | 1.595 | 1.612 | 1.669 | 1.505 |
| Signed (12-bit) | 2.122 | 4.252 | 2.040 | 3.444 |
| Offset (11-bit) | 1.925 | 3.909 | 2.087 | 3.090 |
| Dictionary (3-bit) | 3.936 | 6.040 | 4.014 | 5.861 |
| Ascending (18-bit) | 1.685 | 2.508 | 1.647 | 2.072 |
| Random (raw) | 5.139 | 5.099 | 5.077 | 5.318 |
| Sparse (18-bit) | 1.074 | 0.954 | 0.962 | 1.007 |
| Drift (8-bit) | 2.164 | 2.949 | 2.181 | 1.910 |
| Dictionary minimum | 0.317 | 1.120 | 0.349 | 1.051 |
| Mixed five predicates | 3.115 | 2.077 | 3.075 | 2.111 |

All count forms actually selected the `:weighted-tree` plan. Their
domains are below the intra-query parallel row threshold. The
dictionary minimum selected `:semijoin-minima`. An independent
[instrumented drift query](evidence/heldout-route.ednl) on the
candidate encoded store called `masks/numeric!` for a 1,000,000-row
inverted equality predicate over four 8-bit frame pieces. The
physical pruning counters recorded two `:numeric-read` and two
`:numeric-all` decisions, and the query returned exactly 997,952.
This verifies actual execution of the new narrow-frame filter for a
non-IMDb query. Wider safe frames use translated scalar comparisons and
dictionary operations retain the checked decoder. Several encoded
shapes remain slower than raw, notably signed/offset and dictionary.
With two short runs per configuration, small differences can reflect
ordinary timing variation.
See the [held-out summary](evidence/heldout-pairs.json), [raw layout](evidence/heldout-raw-encodings.ednl)
and [encoded layout](evidence/heldout-encoded-encodings.ednl).

The existing legacy raw STATS-CEB store provides a separate
146-query control. Baseline and candidate receive one prime and two
reversed rounds. All 876 answers pass. Their scored medians are
0.504261 and 0.508037 seconds respectively, a 0.75% increase over
this short sample. See [STATS-CEB observations](evidence/stats-pairs.json).

The focused Jank tests [integer codec](evidence/qa/integer_codec.log),
[segmented query](evidence/qa/segmented_query.log),
[segment statistics](evidence/qa/segment_stats.log) and
[mask SIMD](evidence/qa/mask_simd.log) all pass. The integer-codec
regression exercises clipped signed frames, sparse candidate masks,
extreme values, empty and inverted intervals alongside the existing
codec and immutable snapshot checks. The native guarded oracle
exercises the exact candidate implementation across widths and
protected payload ends. This follow-up changes query mask evaluation,
leaving admission, file format and snapshot APIs intact. Its timings
measure warm JOB and the listed smaller controls on this host. The
earlier M43–M46 measurements remain observations of their own
revisions.

## Reproduction

[Build and host fingerprints](evidence/build.json) record the arm
binaries and source manifests, including the conservative
[AOT cache refresh](evidence/candidate-cache-refresh.json) used for
the measured candidate. It retained 68 existing objects byte-exact,
rebuilt 37 invalidated objects and omitted three invalidated objects
outside the candidate link. A clean candidate build is also supported.
The [raw candidate validation archive](evidence/candidate-raw-observations.tar.gz)
contains the individual query, memory-metric, sampler and route logs
for all validation arms, including prime and diagnostic passes.

Run from the repository root with the native jank and DLMDB environment
described in the [M44 study](../M44/README.md). The commands create a
private directory for the builds, temporary copies and results. Keep
the original JOB and STATS-CEB stores read-only. The measured import used the
earlier compatible archive-preparation helper, with the repacked input
tree independently checked against the historical byte fingerprint
before admission. The commands below build that helper from the
production snapshot alongside the other drivers.

```sh
scratch=$(mktemp -d "$PWD/target/jank/job-encoding.XXXXXXXX")
report=benchmarks/JOB-bench/results/job-encoding
tools="$report/tools"
m44=benchmarks/JOB-bench/results/M44
mkdir -p "$scratch/baseline-source" "$scratch/candidate-source"
git archive bd7d09dec668a8499f508af8e4064908744e06da src | tar -x -C "$scratch/baseline-source"
cp -R "$scratch/baseline-source/src" "$scratch/candidate-source/src"
patch -p1 -d "$scratch/candidate-source" < "$report/frame-mask.patch"

sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/baseline-build" \
  job-bench dump-job job-admit-control job-encoding-profile compression44 adaptive43 stats-bench
sh "$tools/build.sh" "$scratch/candidate-source/src" "$scratch/candidate-build" \
  job-bench job-encoding-profile compression44 adaptive43 stats-bench heldout-route

mkdir "$scratch/job-private" "$scratch/job-dump"
"$scratch/baseline-build/job-bench" --prepare target/jank/job-rev-21 "$scratch/job-private"
"$scratch/baseline-build/dump-job" "$scratch/job-private" "$scratch/job-dump"
c++ -std=c++20 -O3 benchmarks/JOB-bench/results/M39/tools/repack_job.cpp -o "$scratch/repack-job"
"$scratch/repack-job" "$scratch/job-dump" "$scratch/job-input" 1048573
"$scratch/baseline-build/job-admit-control" raw "$scratch/job-input" "$scratch/job-raw"
"$scratch/baseline-build/job-admit-control" encoded "$scratch/job-input" "$scratch/job-encoded"
for encoding in raw encoded; do
  "$scratch/baseline-build/compression44" encoding-summary "$scratch/job-$encoding" - 0 -
done
python3 -B "$tools/paired_job.py" "$scratch/baseline-pairs" \
  --arm raw "$scratch/baseline-build" "$scratch/job-raw" \
  --arm encoded "$scratch/baseline-build" "$scratch/job-encoded"
python3 -B "$tools/paired_job.py" "$scratch/four-arm-pairs" \
  --arm baseline-raw "$scratch/baseline-build" "$scratch/job-raw" \
  --arm baseline-encoded "$scratch/baseline-build" "$scratch/job-encoded" \
  --arm candidate-raw "$scratch/candidate-build" "$scratch/job-raw" \
  --arm candidate-encoded "$scratch/candidate-build" "$scratch/job-encoded"

for version in baseline candidate; do
  mkdir "$scratch/$version-profile"
  for encoding in raw encoded; do
    for mode in trace profile; do
      repeats=1
      if [ "$mode" = profile ]; then repeats=3; fi
      "$scratch/$version-build/job-encoding-profile" "$mode" "$scratch/job-$encoding" \
        "$scratch/baseline-pairs/queries.edn" "$scratch/baseline-pairs/answers.ednl" - "$repeats" \
        > "$scratch/$version-profile/$encoding-$mode.ednl"
    done
  done
  python3 -B "$tools/summarize_profile.py" "$scratch/$version-profile" "$scratch/$version-profile-summary.json"
done

c++ -std=c++20 -O3 "$m44/tools/generate44.cpp" -o "$scratch/generate44"
"$scratch/generate44" "$scratch/heldout-input" 1000000 262139
"$scratch/baseline-build/job-admit-control" raw "$scratch/heldout-input" "$scratch/heldout-raw" 1000000
"$scratch/baseline-build/job-admit-control" encoded "$scratch/heldout-input" "$scratch/heldout-encoded" 1000000
python3 -B "$m44/tools/compression44.py" "$scratch/heldout-pairs" \
  --input "$scratch/heldout-input" --n 1000000 --fixture heldout --skip-admission \
  --arm baseline-raw "$scratch/baseline-build" "$scratch/heldout-raw" \
  --arm baseline-encoded "$scratch/baseline-build" "$scratch/heldout-encoded" \
  --arm candidate-raw "$scratch/candidate-build" "$scratch/heldout-raw" \
  --arm candidate-encoded "$scratch/candidate-build" "$scratch/heldout-encoded"
"$scratch/candidate-build/heldout-route" "$scratch/heldout-encoded" "$scratch/heldout-pairs/drift.edn" 997952
python3 -B "$tools/paired_stats.py" "$scratch/stats-pairs" --database target/jank/stats-ceb \
  --arm baseline "$scratch/baseline-build" \
  --arm candidate "$scratch/candidate-build"
python3 -B "$tools/frame_mask_oracle.py" "$scratch/candidate-source/src" "$scratch/frame-mask-oracle"
```
