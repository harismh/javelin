# M46 · Sustained local transactions, reads, search and compaction

An initial M42 pilot with a 1 GiB private LMDB map reached
`MDB_MAP_FULL` during the retained-reader workload, about 23.3 seconds
into the native process. A long-lived borrowed transaction can prevent
reuse of pages published afterward. The [pilot evidence](evidence/capacity-pilot.json)
records that capacity failure and its partial file size. Both scored
arms use a 16 GiB map reservation, with the same workspace, offered schedule
and reader lifetime. The actual file high-water, allocated bytes and
remaining map capacity are tracked independently from process memory.

## Workload and correctness contract

The native driver starts from a typed 16,384-row local store with a text
search field, a durable WAL, and one borrowed initial transactional-column
snapshot. A paced writer replaces row scores in round-robin order and
changes a searchable marker every 1,024 commits. The writer compacts
transactional columns after each such group, while a reader repeatedly
checks all of the following against the revision it obtained from the
primary and against the original held snapshot.

- Current point key and score, aggregate of scores, and positive and negative
  full-text searches.
- The original point, zero aggregate, original text hit and absence of the
  newly introduced term at the retained revision.
- Compaction receipts replacing physical column pages, revision monotonicity,
  all final rows, final text and aggregate, and the reopened store.

The [native driver](tools/sustained46.jank) emits start and end timestamps
for each transaction acknowledgment, reader iteration and compaction. Its
[independent Python verifier](tools/sustained46.py) checks every observed
revision and acknowledged-count interval against the schedule and actual
operation intervals. It counts true read/write and read/compaction overlaps,
checks every compaction publication, and records backlog, drain, p50/p99/max
latency for each operation, per-second progress and the retained physical
footprint and resident working set. Latency of acknowledgment measures from
the actual transaction start. Offered-response latency measures from the
scheduled deadline and includes any backlog.

The initial pinned reader tests native typed-column access across publication
and compaction. The fresh reader exercises the ordinary connection view,
including edited data. Actual executed plans and the physical storage
layout are captured separately by the driver. The [M45 native large-query
overlap test](../../../JOB-bench/results/M45/README.md) exercises an encoded
parallel scan across a real concurrent publication as a complementary
correctness check at production-size scale.

## Sustained native comparison

Both engines complete all **30,720 acknowledged writes at an offered
512/s**, all 30 compactions and every checked read and reopen in the
60-second offered interval plus final drain. Their initial revision is
258; the final revision is 31,008. The final engine keeps the writer,
reader and compaction progress near the M42 baseline on this workload.
Each engine runs one full paced trial on a fresh private local store.

| Progress and correctness | M42 | Final M45/M46 |
|---|---:|---:|
| Acknowledged writes | 30,720 | 30,720 |
| Compactions with pages replaced | 30 | 30 |
| Checked current + retained reader iterations | 2,560 | 2,530 |
| Distinct fresh revisions observed | 2,560 | 2,530 |
| Reader iterations overlapping writes | 2,538 | 2,515 |
| Reader iterations overlapping compactions | 33 | 34 |
| Peak outstanding scheduled writes | 25 | 22 |
| Outstanding writes at 60 s | 0 | 1 |
| Final write/compaction drain after 60 s | 27.23 ms | 44.25 ms |
| Final row, aggregate, search and reopen checks | Pass | Pass |

Each reader iteration checks eight individual query results using its
current and retained views. The native driver verifies 20,480 query
results on M42 and 20,240 on the final engine. The independent verifier
then validates every observed revision and write count against the actual
transaction and compaction timing intervals.

### Latency

All latencies below are milliseconds, with nearest-rank percentiles over
the complete native trial. Current read latency includes the changing
overlay present on freshly acquired revisions.

| Operation | M42 p50 / p99 | Final p50 / p99 |
|---|---:|---:|
| Write acknowledgment | 0.284 / 6.499 | 0.288 / 6.700 |
| Offered write to acknowledgment | 0.855 / 10.085 | 0.860 / 9.055 |
| Complete reader iteration | 10.154 / 26.710 | 11.031 / 26.742 |
| Compaction | 21.713 / 38.863 | 24.292 / 42.700 |
| Current point | 0.005 / 0.037 | 0.005 / 0.516 |
| Current weighted sum | 9.456 / 26.202 | 10.319 / 26.129 |
| Current search hit | 0.115 / 0.219 | 0.114 / 0.228 |
| Current search miss | 0.072 / 0.156 | 0.072 / 0.169 |
| Retained point | 0.005 / 0.011 | 0.005 / 0.011 |
| Retained weighted sum | 0.116 / 0.212 | 0.153 / 0.257 |
| Retained search hit | 0.077 / 0.173 | 0.078 / 0.178 |
| Retained search miss | 0.067 / 0.148 | 0.068 / 0.171 |

The final engine's write acknowledgment median and p99 change by about
+1.4% and +3.1%, while its p99 from the offered deadline improves by
10.2%. The reader iteration median increases 8.6% with nearly unchanged
p99. Compaction median rises 11.9%. The retained weighted sum median
increases 0.037 ms (+31.9%), and current-point p99 increases by 0.479 ms.
All of these differences are measured in one sustained trial per engine.

### Progress across the offered window

The cumulative acknowledgment and compaction counters continue to rise
throughout the schedule. A transaction scheduled exactly on the sampling
boundary may appear in the offered count before its acknowledgment.

| Elapsed s | M42 writes / reads / compactions | Final writes / reads / compactions | M42 / final pending |
|---:|---:|---:|---:|
| 10 | 5,120 / 457 / 4 | 5,120 / 462 / 4 | 1 / 1 |
| 30 | 15,360 / 1,311 / 14 | 15,360 / 1,310 / 14 | 1 / 1 |
| 50 | 25,598 / 2,148 / 24 | 25,600 / 2,121 / 24 | 3 / 1 |
| 60 | 30,720 / 2,558 / 29 | 30,719 / 2,527 / 29 | 0 / 1 |
| After drain | 30,720 / 2,560 / 30 | 30,720 / 2,530 / 30 | 0 / 0 |

See the [complete per-second windows](evidence/primary-windows.json).
The [primary summary](evidence/primary.json) includes maximum latencies,
exact overlap counts and raw storage diagnostic maps.

### Retained mapping and physical memory

The storage diagnostics are collected before the offered schedule, after
all writes and compactions drain while the original reader is still held,
and after that reader's release and reopen. Page size is 16,384 bytes and
both stores reserve 16 GiB of map capacity. The original borrowed reader
remains revision 258 (native transaction 260) for the entire schedule.

| Retained storage and memory | M42 | Final |
|---|---:|---:|
| High-water pages at retained start | 40 | 40 |
| High-water pages at retained end | 183,185 | 182,938 |
| Remaining appendable map bytes at retained end | 14,178,549,760 | 14,182,596,608 |
| Logical data file bytes at end | 3,001,303,040 | 2,997,256,192 |
| Allocated data file bytes at end | 3,003,170,816 | 3,003,154,432 |
| Retained peak physical footprint MiB | 196.02 | 197.58 |
| Retained last physical footprint MiB | 195.99 | 197.53 |
| Retained peak resident GiB | 2.991 | 2.984 |
| Retained last resident GiB | 2.991 | 2.984 |
| Active / borrowed readers during hold | 1 / 1 | 1 / 1 |
| Active / borrowed readers after release | 0 / 0 | 0 / 0 |
| Active / borrowed readers after reopen | 0 / 0 | 0 / 0 |

The high-water grows during the retained read and remains at its final
value after release. Tail capacity excludes reusable pages below that
boundary. The trial demonstrates sustained progress within this 60-second
hold and larger map reservation. The 1 GiB pilot reached its map limit.

The initial pinned, fresh-initial and fresh-edited actual query plans all
report `:filtered-sum` on both engines. The final engine's retained base
and compacted final snapshot each have encoded `:row/key`, `:row/score`
and `:row/unit` pieces. The row parent and text pieces are raw. These small
weighted-sum queries report no parallel worker events. The [final M45
large encoded overlap](../../../JOB-bench/results/M45/README.md#final-native-readpublication-overlap)
provides the complementary native multi-worker lifetime check.

The original M46 AOT trials precede a subsequent localized fused-row
descriptor repair. The [gather follow-up](../../../JOB-bench/results/M45/gather-repair.md)
checks a small sealed, edited and retained weighted-sum fixture across the
two exact revisions. Both execute the dedicated `:filtered-sum` route and
pass the oracle, supporting compatibility with this primary M46 query
route. The sustained observations above identify their original source
manifest in the build record.

The separate common-mode comparator uses the ordinary durable row-store API
on both native Javelin and the local Datalevin JVM checkout. It offers the
same paced updates, point reads, aggregate query and text hit/miss queries.
The [common workload](tools/common46.cljc) and [independent verifier](tools/common46.py)
use each query's acknowledged-count interval to validate its result while
the writer is active. This experiment covers the shared row-store and
search functionality. Typed admission, retained native column snapshots
and explicit transactional column compaction are measured in the primary
Javelin comparison above.

## Common row-store comparison with Datalevin

The common trial uses 16,384 initial ordinary Datalog rows on each engine,
15,360 scheduled transactions at 512/s over 30 seconds, and a concurrent
reader performing a point lookup, weighted sum and two full-text searches.
Both engines receive the same row and reference updates and searchable
marker changes. Each receives one untimed initial reader iteration before
the paced period. The native Javelin executable is compared with local
Datalevin commit `cf77b26ea5c80812fe46612b1606043a3749dd71`, with an empty
production source diff. Datalevin uses the JVM development entry point
with a 5 GiB maximum heap (GraalVM CE OpenJDK 25.0.2). Both use WAL and
`transact-ack!`; Datalevin explicitly selects strict WAL durability,
disables background sampling and uses a zero query-cache limit. The final
verifier checks the durable WAL watermark and every row on each arm.

The common comparison covers the shared ordinary row-store operation set.
The earlier native trial covers typed admission, retained snapshots and
transactional column compaction. Here each read's exact allowable result
is independently verified by intersecting its driver-reported committed
count interval with the actual writer acknowledgment intervals.

| Progress and memory | Javelin native | Datalevin JVM |
|---|---:|---:|
| Acknowledged writes | 15,360 | 15,360 |
| Verified queries | 360 | 6,188 |
| Queries overlapping writes | 276 | 2,798 |
| Peak pending writes | 3,709 | 5 |
| Pending at offer end | 93 | 0 |
| Drain after 30 s | 233.236 ms | 0 ms |
| Peak physical footprint MiB | 173.64 | 780.66 |
| Peak resident MiB | 194.97 | 833.34 |

| Operation | Javelin p50 / p99 ms | Datalevin p50 / p99 ms |
|---|---:|---:|
| Write acknowledgment | 0.537 / 15.999 | 0.137 / 0.546 |
| Offered write to acknowledgment | 40.087 / 7,088.013 | 0.503 / 1.430 |
| Point lookup | 0.011 / 0.042 | 0.056 / 0.129 |
| Weighted sum | 322.118 / 408.311 | 4.557 / 7.027 |
| Search `amber` | 0.125 / 0.199 | 0.464 / 1.009 |
| Search `violet` | 0.062 / 0.180 | 0.238 / 0.587 |

Datalevin sustains the much stronger ordinary weighted-sum and write
workload here, completing 17.2× as many checked queries and keeping the
offered backlog nearly empty. Javelin has lower point and text search
latencies and lower measured process memory on this particular trial.
The ordinary-store aggregate remains a substantial Javelin bottleneck.

### Transaction and queue outlier

Javelin transaction 5,965 is scheduled at 11.648438 s, starts at 14.776918 s
and acknowledges at 18.889812 s. Its actual call lasts 4,112.894 ms and its
offered-response time is 7,241.375 ms. Pending scheduled writes rise from
1,602 at its start to 3,707 after its acknowledgment. The longest
offered-response observation is the later transaction 5,976, at
7,243.831 ms including queue delay; its own acknowledgment call lasts
14.369 ms. Fourteen weighted-sum reads overlap the longest acknowledgment
interval and complete in 296.146–333.909 ms, with the point and text reads
also making progress. The aggregate median across the trial is 322.118 ms.
The clocks establish a writer stall and its backlog effect; the trial
includes no per-transaction runtime, GC or storage profiler events with
which to attribute its cause. Datalevin's separate maxima are 6.227 ms
for an acknowledgment and 8.442 ms from the offered deadline.

See the [common run summary](evidence/common-datalevin.json) for exact
outlier timestamps, overlapping read intervals, answer bounds, latency
distributions and memory. The post-run re-verification with the narrower
independent writer intervals accepts every common query result. The
[raw event and sampler archive](evidence/raw-events.tar.gz) preserves the
actual primary and common native output and 100 ms process memory samples.
The JVM's archived `Unsafe` deprecation warning uses the neutral
`<developer-home>` prefix in place of its host-specific home directory.
All measured events and sampler files remain byte-exact.

## Reproduction

Build the native M42 baseline at `0bd98da6` and the final corrected M45
source described by the [M45 benchmark](../../../JOB-bench/results/M45/README.md).
Each uses its own native `-O 3` build directory. Pass the `sustained46` and
`common46` entrypoints to the same AOT build helper used for the prior
analytics milestones. The [build record](build.json) identifies the exact
M42 and final production source manifests, measured binaries, and initial
1 GiB pilot driver hashes. Use new local scratch directories for each trial.

```sh
tools=benchmarks/replication/results/M46/tools
helper=benchmarks/JOB-bench/results/M43/tools/build.sh
sh "$helper" "$m42source/src" "$m42build" sustained46 common46
sh "$helper" "$finalsource/src" "$finalbuild" sustained46 common46
python3 -B "$tools/sustained46.py" "$scratch/primary" \
  --scratch "$scratch/primary-stores" \
  --arm m42 "$m42build/sustained46" --arm final "$finalbuild/sustained46" \
  --rows 16384 --rate 512 --seconds 60 --every 1024
python3 -B "$tools/common46.py" "$scratch/common" \
  --scratch "$scratch/common-stores" --javelin "$finalbuild/common46" \
  --datalevin "$datalevin_checkout" --rows 16384 --rate 512 --seconds 30 --every 1024
```

The raw archive can also be extracted in a new scratch directory. Its
files are named `primary/m42-0.*`, `primary/final-0.*`,
`common/javelin.*`, and `common/datalevin.*`. Calling the verification
functions on those prefixes independently reproduces the scored summaries,
including each primary window and the common outlier audit. For the
primary verifier, pass the matching `sample_origin_ns` from
`evidence/primary.json`.

```sh
report=benchmarks/replication/results/M46
mkdir "$scratch/verify"
tar -xzf "$report/evidence/raw-events.tar.gz" -C "$scratch/verify"
PYTHONPATH="$report/tools" python3 -B - "$scratch/verify" "$report" <<'PY'
import json,sys
from pathlib import Path
from sustained46 import verify as primary_verify
from common46 import verify as common_verify
raw,report=map(Path,sys.argv[1:])
primary=json.loads((report/'evidence/primary.json').read_text())
windows=json.loads((report/'evidence/primary-windows.json').read_text())
for item in primary:
    engine=item['engine']
    result,points=primary_verify(raw/'primary'/f'{engine}-0',item['sample_origin_ns'])
    assert all(item[key]==value for key,value in result.items())
    assert [x for x in windows if x['engine']==engine]==[
        {'engine':engine,'trial':0,**x} for x in points]
common=json.loads((report/'evidence/common-datalevin.json').read_text())
for engine,result in common['trials'].items():
    assert common_verify(raw/'common'/engine)==result
PY
```
