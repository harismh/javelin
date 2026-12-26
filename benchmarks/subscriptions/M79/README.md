# M79 · Summary leases and shared-cache limits

The final [M79g checkpoint](../../../doc/adr/0092-subscription-resources.md)
is measured against M78d. With 8,192 posts and one or 32 lagged
plain subscribers, maximum retained exact history fell from approximately
1.00 MiB to zero. The matched writer totals for 16 dense writes
fell from 271 to 174 ms with one subscriber and 284 to 134 ms with
32. Every lagged reader caught up to the independently verified
current answer. Summary readers were counted while open and
returned to zero on closure.

With no subscribers M79 retains zero summary IDs, compared with
12,064 in the previous checkpoint, with no covered summary path.
The initial two-pair median writer total nevertheless rose from
104 to 222 ms. Four additional alternating no-reader pairs gave
medians 102 to 187 ms, with large individual process variation.
This is a measured adverse median despite the idle summary work
being eliminated. The extra M78 totals were 101.824, 99.730,
380.417 and 101.230 ms. M79 totals were 265.757, 351.834, 97.954
and 108.522 ms. The separate timings include every sample.

A broad-query cache pressure pair creates 32 distinct
alpha-renamed forms returning the same full 8,192-row relation.
Both engines keep all subscriptions alive and verify exact fresh
answers after one visible write. M78 cached 32 entries, while
M79 admitted 18 at 1,032,768 logical slots. Closing the readers
cleared every cache entry and its recorded weight. The active
reader state remained substantial. Peak physical footprint was
389.02 to 406.91 MiB and startup 421.600 to 574.105 ms in the
single-pair study. The loaded heaps differed by about 19 MiB.

## Matched resources and cache pressure

The [primary driver](tools/m79_bench.jank) creates a single in-memory
store with 8,192 posts in 32 groups. Each subscribed reader maintains
its own group relation. The writer-only control, one-reader and
32-reader trials run sixteen 512-row value replacement commits,
with every receipt checked. Readers remain lagged until all
sixteen commits finish and then refresh once. The independent
model, complete relation or filtered private report, prior immutable
answer and fresh query are all checked. Direct history and cache
counters are sampled with a separate close and release check.
Two fresh alternating process pairs per reader count measure
writer clocks, setup and lagged final refresh. All sixteen writes
are scored, with zero warmup writes. A separate collected-memory
pair for 32 plain and 32 live authorized readers uses the same
trace. The filtered version uses distinct live principal groups
and checks each complete private report.

The primary cache entry weights are below the new cap. The
32 plain queries produce 58,368 logical slots and the filtered
memory run records 91,136 subscription-cache slots and 66,560
policy-cache slots. The [broad pressure driver](tools/m79_pressure.jank)
creates thirty-two syntactically different queries without changing
the projected relation. Each query contributes 8,192 result rows,
8,192 basis-support keys and 8,192 root keys, for 57,376 logical
slots. Eighteen entries fit under the 1,048,576-slot limit.
Both primary and broad local row snapshots expose nil for
`:count`; the broad run records 8,224 entities. Thus these
logical weights charge the retained derived indexes and result
entries, with an optional detached-view count where available.
There is no counted primary-snapshot fact-size component here.
Open reader states and shared immutable databases contribute to
process memory independently of cache admission.

Writer clocks bracket transactions and refresh clocks include
report construction. Reference checks, setup, memory collection
and fresh queries are outside the writer clock. Allocations
are cumulative bytes in the native runtime. Physical peaks
include the whole benchmark process, with memory measurements
using one fresh pair per shape. The broad pressure pair is a
separate single-pair setup and one-write experiment, with zero
warmup. The extra idle sensitivity uses four pairs with the
original sixteen scored writes, separately archived.


### resources

| Scope | Readers | Engine | Processes | Startup (ms) | Write total (ms) | Write median/p99 (ms) | Refresh total (ms) | Max exact history (MiB) | Max summary IDs | Active summary readers | Query cache entries / logical weight | Policy cache entries / logical weight |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| plain | 0 | m78 | 2 | 0.001 | 103.621 | 6.364 / 7.515 | 0.000 | 0.00 | 12064 | None, None | 0 / None, 0 / None | 0 / None, 0 / None |
| plain | 0 | m79 | 2 | 0.001 | 222.114 | 13.111 / 29.250 | 0.000 | 0.00 | 0 | 0, 0 | 0 / 0, 0 / 0 | 0 / 0, 0 / 0 |
| plain | 1 | m78 | 2 | 11.880 | 270.998 | 16.242 / 25.238 | 0.810 | 1.00 | 12064 | None, None | 1 / None, 1 / None | 0 / None, 0 / None |
| plain | 1 | m79 | 2 | 4.585 | 174.399 | 6.418 / 22.405 | 8.527 | 0.00 | 8192 | 1, 1 | 1 / 1824, 1 / 1824 | 0 / 0, 0 / 0 |
| plain | 32 | m78 | 2 | 162.572 | 284.082 | 21.325 / 24.204 | 36.434 | 1.00 | 12064 | None, None | 32 / None, 32 / None | 0 / None, 0 / None |
| plain | 32 | m79 | 2 | 118.827 | 134.323 | 7.988 / 14.176 | 24.569 | 0.00 | 8192 | 32, 32 | 32 / 58368, 32 / 58368 | 0 / 0, 0 / 0 |

### memory

| Scope | Readers | Engine | Processes | Startup (ms) | Write total (ms) | Write median/p99 (ms) | Refresh total (ms) | Max exact history (MiB) | Max summary IDs | Active summary readers | Query cache entries / logical weight | Policy cache entries / logical weight |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| filtered | 32 | m78 | 1 | 205.791 | 196.276 | 11.920 / 19.481 | 162.945 | 0.00 | 12064 | None | 32 / None | 32 / None |
| filtered | 32 | m79 | 1 | 184.934 | 142.170 | 9.221 / 11.851 | 96.179 | 0.00 | 8192 | 32 | 32 / 91136 | 32 / 66560 |
| plain | 32 | m78 | 1 | 146.211 | 290.205 | 21.503 / 24.074 | 20.404 | 1.00 | 12064 | None | 32 / None | 0 / None |
| plain | 32 | m79 | 1 | 171.926 | 204.114 | 7.839 / 22.544 | 96.866 | 0.00 | 8192 | 32 | 32 / 58368 | 0 / 0 |

| Scope | Readers | Engine | Peak physical (MiB) | Loaded / active / final / released collected heap (MiB) | Active above loaded (MiB) |
| --- | ---: | --- | ---: | --- | ---: |
| plain | 32 | m78 | 111.41 | 62.84 / 66.28 / 71.84 / 64.92 | 3.44 |
| plain | 32 | m79 | 111.39 | 61.84 / 65.73 / 72.59 / 65.77 | 3.89 |
| filtered | 32 | m79 | 128.78 | 62.77 / 69.18 / 74.64 / 67.01 | 6.41 |
| filtered | 32 | m78 | 111.38 | 61.93 / 68.68 / 72.16 / 65.64 | 6.75 |

### idle-sensitivity

| Scope | Readers | Engine | Processes | Startup (ms) | Write total (ms) | Write median/p99 (ms) | Refresh total (ms) | Max exact history (MiB) | Max summary IDs | Active summary readers | Query cache entries / logical weight | Policy cache entries / logical weight |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| plain | 0 | m78 | 4 | 0.001 | 101.527 | 6.396 / 34.684 | 0.000 | 0.00 | 12064 | None, None, None, None | 0 / None, 0 / None, 0 / None, 0 / None | 0 / None, 0 / None, 0 / None, 0 / None |
| plain | 0 | m79 | 4 | 0.000 | 187.139 | 7.250 / 29.794 | 0.000 | 0.00 | 0 | 0, 0, 0, 0 | 0 / 0, 0 / 0, 0 / 0, 0 / 0 | 0 / 0, 0 / 0, 0 / 0, 0 / 0 |

### Broad query pressure

| Engine | Active readers | Active cache entries / slots | Startup (ms) | Refresh total (ms) | Loaded / active / released collected heap (MiB) | Peak physical (MiB) |
| --- | ---: | --- | ---: | ---: | --- | ---: |
| M78d | 32 | 32 / unreported | 421.600 | 3.824 | 42.41 / 215.15 / 42.99 | 389.02 |
| M79g | 32 | 18 / 1,032,768 | 574.105 | 3.884 | 61.64 / 230.53 / 62.28 | 406.91 |

The primary two-pair 32-reader service is improved on the writer
side, but refresh costs vary. In the separate single-pair memory
arm, the plain final refresh sum increased from 20.404 to 96.866 ms
and released collected heap increased from 64.92 to 65.77 MiB.
The filtered memory run's final refresh sum decreased from 162.945
to 96.179 ms while peak physical footprint increased from 111.38
to 128.78 MiB. The cache cap's logical slot accounting is a limit
on cached work. These process-wide memory samples reflect the
active subscribers and other runtime data as well.

## Reproduction

Apply the M78 and M79 cumulative patches to separate archives of
`960455b6813303e7afaf59c14492751a14d57c9d` as in
[M73](../M73/README.md#reproduction). Build both from frozen source
with DLMDB present. The recorded M79 production objects were seeded
from the independently validated exact M79g native QA build.

```sh
scratch=target/jank/m79/reproduce
tools=benchmarks/subscriptions/M79/tools
sh benchmarks/subscriptions/M75/tools/build-wave.sh 79 "$scratch/baseline-source/src" "$scratch/baseline-build"
sh benchmarks/subscriptions/M75/tools/build-wave.sh 79 "$scratch/final-source/src" "$scratch/final-build"
baseline="$scratch/baseline-build/m79-bench"
candidate="$scratch/final-build/m79-bench"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/resources" --rounds 2
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/memory" --rounds 1 --memory
python3 -B "$tools/pressure.py" "$baseline" "$candidate" "$scratch/idle-sensitivity" --idle
extra="$PWD/benchmarks/subscriptions/M70/tools:$PWD/benchmarks/subscriptions/M72/tools:$PWD/benchmarks/subscriptions/M73/tools:$PWD/$tools"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/baseline-source/src" "$scratch/baseline-build" m79-pressure "$extra"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/final-source/src" "$scratch/final-build" m79-pressure "$extra"
python3 -B "$tools/pressure.py" "$scratch/baseline-build/m79-pressure" "$scratch/final-build/m79-pressure" "$scratch/broad-pressure"
```

- [Native build/source identities](evidence/build.json), [cumulative final M79 patch](evidence/m79-source.patch.gz), [tool hashes](evidence/tools.sha256).
- [Resource timings](evidence/resources.json.gz), [plain and filtered memory](evidence/memory.json.gz), [idle sensitivity](evidence/idle-sensitivity.json.gz), [broad cache pressure](evidence/broad-pressure.json.gz), [raw records](evidence/raw.tar.gz).

All 26 native processes complete their exact checks. The primary
and memory runs contain 16 scored writes per process, the idle
follow-up does the same, and broad pressure uses one scored write
per process. No warmup steps are included in these M79 studies.
