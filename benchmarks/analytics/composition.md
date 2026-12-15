# Can the compiler combine joins, arithmetic and aggregation?

This experiment records the row-based implementation at `5203daff`.
The [batch comparison](fusion.md) reruns these cases with operator fusion.

**The same two operators handled all five cases.** We froze the engine
before running TPC-H Q1 and Q3 and three graph traversals on SNB data.
Javelin selected `:compiled-aggregate` over `:typed-row-source` for all
four Datalog forms, including both starting vertices of the two-hop
query. With composition disabled, the same executable chose
`:indexed-probe` for each case.

Composition sped up the median five-query pass **8.21×**, from **58.68 s**
to **7.15 s**. Datalevin took **275 ms** and had the lowest median in
every case. We summed the query times in each pass, then took the
median of the three repeat passes.

[Raw measurements](composition.csv) · [Run hashes](composition-hashes.json) ·
[Operator design](../../doc/adr/0017-compiled-operators.md#composing-a-row-source-and-an-aggregate)

## Repeated calls on December 16, 2026

Times in milliseconds show the median and range of rounds 1–3. Larger
values in the ratio column indicate a larger benefit from composition.

| Query | Javelin (ms) | Control (ms) | Control ÷ Javelin | Datalevin (ms) |
| --- | ---: | ---: | ---: | ---: |
| TPC-H Q1 | 2,938.90 (2,154.82–3,004.84) | 30,949.20 (30,865.78–30,996.47) | 10.53× | 60.36 (45.88–70.68) |
| TPC-H Q3 | 889.34 (71.26–923.08) | 3,198.89 (3,197.96–3,215.61) | 3.60× | 9.14 (8.48–10.67) |
| Two hops · degree 21 | 31.58 (30.62–1,026.80) | 1,002.62 (97.34–1,018.47) | 31.75× | 12.68 (11.76–12.69) |
| Two hops · degree 920 | 1,174.21 (1,070.02–1,794.30) | 4,418.03 (4,409.90–4,432.79) | 3.76× | 46.47 (33.93–49.56) |
| Three hops · degree 21 | 2,969.85 (1,758.68–3,079.54) | 19,181.74 (18,237.86–19,204.45) | 6.46× | 147.35 (112.04–213.32) |

The same two-hop traversal took about 32 ms from a person with 21 friends
and 1.17 s from a person with 920. The first case also had a 1.03 s
outlier. The control ranged from 97 ms to 1.02 s for the same input.
The 31.75× ratio of medians is particularly sensitive to which calls
overlapped garbage collection.

### Allocation and collections

The table shows the median cumulative allocation per call in decimal MB
and the number of collections during each of the three measured calls.
Peak memory and JVM allocation were outside this experiment.

| Query | Javelin (MB) | Control (MB) | Reduction | Collections · Javelin | Collections · control |
| --- | ---: | ---: | ---: | --- | --- |
| TPC-H Q1 | 1,649.28 | 19,577.52 | 91.6% | 3, 2, 3 | 29, 29, 29 |
| TPC-H Q3 | 129.15 | 2,140.28 | 94.0% | 1, 1, 0 | 3, 3, 3 |
| Two hops · degree 21 | 94.51 | 396.21 | 76.1% | 0, 1, 0 | 1, 1, 0 |
| Two hops · degree 920 | 592.12 | 2,889.53 | 79.5% | 2, 1, 1 | 4, 4, 4 |
| Three hops · degree 21 | 1,539.57 | 11,762.72 | 86.9% | 3, 2, 3 | 19, 19, 18 |

Q3 took 71 ms with zero collections and 889–923 ms with one. The faster
two-hop calls also recorded zero collections. We cannot attribute the
whole difference to collection pauses. Even the fastest Javelin Q3 call
took longer than any of Datalevin's three repeats.

The [row source](../../src/javelin/query/row_source.jank) passes immutable
vectors between steps. The [aggregate](../../src/javelin/query/aggregate.jank)
builds new accumulator states as rows arrive. Q1 still allocated 1.65 GB
to return four groups. The next experiment should combine column reads,
arithmetic and accumulator updates in one batch loop, then measure
allocation per input row and collection time.

### First pass

These are the first calls in a shared process for each configuration.
Only Q1 ran first in the process. The two-hop cases share a query form.

| Query | Javelin (ms) | Control (ms) | Datalevin (ms) |
| --- | ---: | ---: | ---: |
| TPC-H Q1 | 9,736.76 | 44,555.97 | 209.75 |
| TPC-H Q3 | 68.59 | 3,111.24 | 86.16 |
| Two hops · degree 21 | 974.15 | 943.61 | 151.22 |
| Two hops · degree 920 | 1,989.14 | 5,072.40 | 169.89 |
| Three hops · degree 21 | 4,111.41 | 18,965.07 | 230.73 |

## What was held out

The target workloads were known in advance. We developed the operators
against [synthetic readings and site links](../../test/jank/pipeline.jank)
and separate [row source](../../test/jank/row_source.jank) and
[aggregate](../../test/jank/aggregate.jank) tests. The four Datalog
forms, their inputs and the engine source were fixed before running
these queries on Javelin or Datalevin. SQLite provided the ordered
reference rows. During input preparation we changed the graph birth
date threshold from 1990 to 1985 because the initial SQL result was empty.

The [input builder](prepare_composition.py) imports the necessary raw
columns and references. Both stores receive 933,821 facts, then the
same transaction supplies one withheld price. Javelin compacts the
transactional columns before reopening. No aggregate, rank or joined
result is stored as input.

- **TPC-H SF 0.01** uses 1,500 customers, 15,000 orders and 60,175 lines.
  Q1 groups by return flag and line status. Four sums, three averages
  and a count share a ship-date filter. Prices are in cents, and discounts
  and taxes are integer percentage points. Discounted prices therefore
  use units of 0.0001 and charges use 0.000001. Promoting multiplication
  keeps intermediate values exact. Q3 follows line → order → customer,
  filters dates and market segment, sums revenue and keeps ten orders.
  Order key breaks revenue and date ties. Both queries use the parameter
  values in the archived Datalevin SQL at `fc56446e`.
- **[SNB Interactive v1](https://ldbcouncil.org/benchmarks/snb/datasets/) SF 1**
  has 9,892 people and 180,623 undirected friendships. We store both
  directions as multivalued references. Of the 9,163 people with friends,
  the middle person by degree and ID has 21 friends, and the last has 920.
  The same two-hop query ranks destinations by the number of intermediaries,
  excluding the starting person. The three-hop query starts at the middle
  person and ranks cities by the number of simple paths through two people
  born on or after January 1, 1985. These graph queries were written for
  this experiment. They are separate from the official SNB workload.

## Method

The [runner](composition.py) uses a separate process per configuration.
The [native driver](composition_bench.jank) uses the same executable and
store for both Javelin configurations. The control disables only
`pipeline/dispatch` for its process. All pre-existing operators remain
available. The [Datalevin driver](datalevin.clj) disables query caching
and background sampling. Each engine runs the same [Datalog forms](composition.edn)
and arguments with one open snapshot. Each pass rotates the starting
case by one place. Round zero is reported separately. This is one process
per configuration in a fixed order, so the ranges describe within-process
variation only.

The timer covers `d/q` through result realization, including planning.
The drivers check each returned cell and row order against SQLite after
the timer stops. Javelin also records the plan reported by `d/explain`,
the change in `GC_get_total_bytes` and the count of collections. Managed
allocation excludes native buffers. Collection counts give no duration.
Building the executable, loading data, opening the database and checking
answers are outside the timer.

The first JVM run stopped on Q1 because some averages differed from
SQLite by one unit in the last place. We restarted the JVM
with that allowance for double-valued `avg` columns only. Native results,
integer values, keys, counts and ordering require exact equality. We kept
the original native measurements and the original engine and query hashes.

We used a 14-core Apple M4 Pro with 24 GiB, macOS 27.0.1, ahead-of-time
jank 0.1-alpha at `-O 3` and OpenJDK 25.0.2 with `-Xmx5g`. These are
local, unaudited measurements on one input per scale factor.

## Reproduce

Use the [pilot prerequisites](README.md#reproduce) and run from the
repository root. To build the exact engine used here, use `5203daff`.
On later revisions the command below disables fusion for this comparison.
The runner records the binary, workload, source and data
hashes in the results directory. The source hash covers the sorted SHA-256
listing of all `src/**/*.jank` files relative to the repository root.

```sh
set -eu
bench="$PWD/benchmarks/analytics"
work=$(mktemp -d)
mkdir "$work/datalevin" "$work/snb"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
TPCH_WORKLOAD=tpch DBGEN_DIR="$work/dbgen" TPCH_DATA_DIR="$work/tbl" \
  "$work/datalevin/benchmarks/tpch-bench/scripts/generate-data.sh" 0.01
name=social_network-sf1-CsvCompositeMergeForeign-LongDateFormatter
curl -fsSL "https://datasets.ldbcouncil.org/snb-interactive-v1/$name.tar.zst" -o "$work/snb.tar.zst"
echo "0b2e240061e51098bc19e9d5ee535cc16d01da522c8aab3d6dfde6350cbe5bf6  $work/snb.tar.zst" | shasum -a 256 -c -
tar -xf "$work/snb.tar.zst" -C "$work/snb" --strip-components 2 \
  "$name/dynamic/person_0_0.csv" "$name/dynamic/person_knows_person_0_0.csv"
python3 "$bench/prepare_composition.py" "$work/tbl" "$work/snb" "$work/data"
echo "46d7897a7537317dfcfb02cc92ce5376b4b9db33e2fd2f3e7df0c7127e7b8d84  $work/data/facts.bin" | shasum -a 256 -c -
script/build-jank-dlmdb
script/build-jank-benchmark composition
(cd "$work/datalevin" && clojure -T:build compile-java)
python3 "$bench/composition.py" "$work/data" "$work/datalevin" "$work/results"
```
