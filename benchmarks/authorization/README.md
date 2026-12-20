# M47 protected reads

All **1,200 answers** in the main run matched the independent reference.
The first lookup under a grant covering 40,960 entities took **842 ms**
to build and query the visible indexes. A second principal with the
same grant took **0.120 ms**. After one person left the group, the next
lookup revisited nine entities in **0.440 ms**. Skipping two commits
forced a rebuild that took **576–619 ms**.

The [protected read handle](../../examples/jank/README.md#authorized-reads)
checks the current grant on each operation. The benchmark runs the same
`d/q` forms on a synthetic Javelin store with unrestricted access, a
full grant, an attribute limit and two different entity scopes. It also
runs each restricted workload on a physically filtered copy containing
exactly the visible facts. These controls help separate authorization
cost from the benefit of reading less data. In the [longer narrow-scope
test](#narrow-scope-recurring-tails), 16 of 50 protected sweeps exceeded
30 ms. Every sweep on the matching copy finished within 19 ms.

## Workload and independent oracle

The [fixture generator](tools/fixture.py) constructs four tenants, each
with interleaved people and item entities and overlapping tenant-local
key values. Each person owns four items. Every entity has an indexed
integer access group (64 groups per tenant). Each item has a public
amount, a private value, an owner and a reviewer reference. Some reviewer
references cross a group or tenant boundary. People have public weights
and private values. The narrow grant selects group 1 and the wide grant
selects groups 1 through 128. The attribute-limited role hides both
private attributes. The entity grants allow all fixture attributes.

Independent Python filtering determines visible owners and removes
reference facts whose target is outside the selected entity scope.
The generator publishes these facts as ordinary input datasets. It
executes 12 matching SQLite reference queries against the independently
filtered relations. These cover point lookups, duplicate local keys,
reference edges, count, range predicates, sum, attribute presence,
reference joins, a two-arm existence branch and attribute negation.

The [physical oracle driver](tools/authorization_fixture.jank) imports
each filtered dataset into its own Javelin database and executes the
same unmodified query forms using `d/q`. It checks those results
against the SQL answers and saves the exact Javelin values for comparison
with protected reads. Scalar counts with no rows are normalized to zero
only for the SQLite comparison. Protected query checks use the exact
physical Javelin scalar and relation-set answers.

The update fixture first changes an item amount invisible to both
entity scopes, then changes an authorized item amount in a separate
transaction. Independent filtering confirms that both entity views after
the hidden-only edit are identical to their initial physical stores.
The next transaction moves one person to group 129. Both grants lose
access to that person's facts and to references pointing to them from
visible owners. The oracle independently reconstructs filtered stores for each
state. Revocation uses a live resolver and a retained/prepared handle,
followed by a grant for group 2. A small alternate database reuses all
internal entity IDs and local keys with different group membership and
values. Its physical counterpart verifies cache isolation between
protected stores and rejection of cross-handle prepared substitution.

The [benchmark driver](tools/authorization_bench.jank) times `d/q`
directly in each role and checks every answer. It records protection and
binding separately, first query, a priming suite, repeated queries on
the same handle and the first query of a second principal with the same
grant in the same protected store. Native process memory is sampled
independently of query clocks, and the driver reports GC heap-in-use
estimates at open, after first use and after retained reuse. The
maintenance study times data commits, the first query on a previously
used handle, and the same query through a fresh protection wrapper on
the new revision. A separate two-revision gap uses a reversible hidden
edit to check the retained handle's automatic refresh. Cache diagnostics
are recorded outside those clocks.

## First use and warm queries

The main synthetic store has 16,384 people, 65,536 items, 81,920
entities and 540,672 facts. The data file occupies 137,396,224 logical
bytes. Each source or filtered oracle store was independently populated
using ordinary local connections with in-memory row snapshots, the
storage mode covered by this authorization implementation. The physical
stores' admission, independent input fingerprints and fact counts are
preserved in the [load proof](evidence/main/load-proof.json). The
[physical query answers](evidence/main/physical-answers.edn) were
checked with a clean pre-M47 native build and SQLite before scoring.
There are 108 physical checks across nine main role/revision stores.
The analogous [small-store checks](evidence/smoke/physical.ednl) cover
11 stores and 132 answers, including the separate tenant-copy case.

The four reverse-order rounds use fresh native processes for all eight
arms. Each process opens its database, executes a first point query,
runs a 12-query prime, then runs two scored sweeps. Bound roles also
execute a point query as a second principal with the same effective
grant, after their scored sweeps. All 1,200 exact answers pass,
including the first, prime, warm and same-grant observations.
Unrestricted and full-grant arms read the identical immutable source.
The raw physical control for each restricted role has the exact facts
that role may read. All file hashes are unchanged after scoring.

| Role | Visible owners | Visible facts | First point, ms | Warm 12-query suite, ms | Range of scored sweeps, ms | Same-grant first point, ms |
|---|---:|---:|---:|---:|---:|---:|
| Unrestricted | 81,920 | 540,672 | 0.169 | 4,418.575 | 4,135–4,755 | |
| Full grant | 81,920 | 540,672 | 0.170 | 4,298.691 | 4,169–4,567 | 0.116 |
| Attributes | 81,920 | 458,752 | 1,261.746 | 4,001.820 | 3,863–4,115 | 0.136 |
| Narrow grant | 320 | 1,984 | 3.087 | 36.434 | 14.030–61.952 | 0.067 |
| Wide grant | 40,960 | 266,240 | 842.021 | 1,938.343 | 1,722–2,086 | 0.120 |
| Raw physical attributes | 81,920 | 458,752 | 0.175 | 3,908.222 | 3,756–4,169 | |
| Raw physical narrow | 320 | 1,984 | 0.137 | 16.982 | 15.429–18.207 | |
| Raw physical wide | 40,960 | 266,240 | 0.158 | 1,728.030 | 1,688–1,825 | |

First-point and warm clocks are medians over four fresh processes
and eight scored sweeps per arm, respectively. The first restricted
query includes scope materialization. Diagnostics report
`:mode :build` with 81,920 reprojected owners for attribute-only,
320 for narrow and 40,960 for wide. The narrow and wide selectors use
the existing indexed group postings to obtain those sets. The subsequent
same-grant query reuses the materialization across principals.
Protection and binding are separate from the first query, with median
clocks of 16–18.5 and 8–11 microseconds across bound roles. Binding
the second principal costs 2–3 microseconds.

Source-store opening costs 3.35–3.45 seconds in the five common-source
arms and is outside these query clocks. The physical controls open
their independently smaller stores (median 3.02 seconds for attributes,
9.64 ms for narrow and 1.45 seconds for wide). Database admission is
also outside the authorization measurements. Direct unrestricted
queries use the normal snapshot acquired at open. The bound full grant
resolves the policy and current snapshot on each operation.

The full-grant suite median is 2.7% lower than unrestricted, with
mixed differences across the four paired rounds (full vs unrestricted,
4.423 vs 4.180 seconds, 4.344 vs 4.332, 4.205 vs 4.746, and 4.339
vs 4.525). The full-grant route shares the source facts. Neither
route was consistently faster.
The median warm scalar point query is 59 microseconds through the
full grant and 50 microseconds directly. Attribute-only and wide
warm suite medians are 2.4% and 12.2% above their matched physical
controls. Their result cardinalities and fact counts agree. Those
matched controls have smaller starting row heaps and the attributes
control retains the original physical schema with the hidden facts
removed. The timings therefore compare complete authorized query
paths, including their memory and projected-view context.

| Query median, ms | Unrestricted | Full | Attributes | Raw attributes | Narrow | Raw narrow | Wide | Raw wide |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Tenant-local point key | 0.186 | 0.205 | 0.240 | 0.207 | 0.135 | 0.103 | 0.203 | 0.164 |
| Allowed point | 0.050 | 0.059 | 0.066 | 0.054 | 0.060 | 0.046 | 0.066 | 0.047 |
| Count | 395.180 | 387.824 | 408.721 | 396.462 | 0.919 | 0.912 | 282.649 | 185.504 |
| Range count | 448.861 | 425.322 | 451.646 | 489.589 | 1.161 | 1.045 | 206.694 | 214.990 |
| Sum | 382.322 | 385.970 | 365.338 | 371.116 | 0.810 | 1.605 | 171.196 | 157.388 |
| Private count | 437.954 | 441.450 | 0.144 | 0.128 | 0.942 | 0.866 | 201.256 | 199.571 |
| Owner join | 1,337.675 | 1,310.361 | 1,250.870 | 1,277.828 | 3.176 | 3.697 | 339.145 | 308.660 |
| Existence branch | 472.898 | 478.903 | 524.428 | 479.310 | 26.625 | 5.558 | 227.831 | 224.544 |
| Negation of private attribute | 853.819 | 826.109 | 947.508 | 921.068 | 2.437 | 2.212 | 468.204 | 402.759 |

The private counts are physically absent in the attribute-limited
role, and its negation count returns every visible item. The full
role's key lookup returns four tenant-local key matches, narrow
returns one and wide returns two. Narrow excludes the known
cross-tenant reviewer edge while wide retains it. The sum and both
join queries operate on the visible facts. See the
[four-round observations](evidence/main/read-pairs.json) for every
query clock, including the three other point/ref controls, first
query, prime, policy diagnostics and memory samples.

### Narrow-scope recurring tails

The initial narrow suite median is dominated by a repeatable two-mode
distribution. Every first scored sweep in the main experiment has
one slower branch evaluation. The second scored sweeps are consistently
faster than the matched physical controls.

| Main round | Narrow first sweep, ms | Narrow second sweep, ms | Raw narrow first sweep, ms | Raw narrow second sweep, ms |
|---|---:|---:|---:|---:|
| 0 | 58.533 | 14.336 | 16.378 | 18.131 |
| 1 | 61.952 | 14.030 | 17.780 | 16.444 |
| 2 | 60.262 | 14.220 | 15.429 | 17.519 |
| 3 | 59.131 | 14.106 | 15.855 | 18.207 |

The protected branch alone takes 49.008–52.271 ms in the first
sweeps and 4.073–4.241 ms in the second. The corresponding raw
branch observations lie between 5.323 and 5.777 ms. The main
two-sweep aggregate median thus represents the midpoint of two
different latency bands.

A separate supplemental schedule runs 25 consecutive scored sweeps
after a prime on each arm, in two reversed pairs of fresh processes.
All 1,254 answers pass. These measurements use the same binary
and databases and are kept outside the primary medians.

| Supplemental role | Scored sweeps | Median suite, ms | Range, ms | 90th percentile, ms | Sweeps above 30 ms |
|---|---:|---:|---:|---:|---:|
| Narrow | 50 | 13.807 | 12.319–63.539 | 61.714 | 16 |
| Raw physical narrow | 50 | 16.385 | 14.917–18.705 | 17.885 | 0 |

The percentile uses the nearest-rank observation. Both narrow
processes have slow sweeps at positions 1, 4, 6, 9, 12, 16, 20 and
24. The dominant slow call shifts between branch, count, owner join,
sum, point/reference and range count, taking approximately 45–52 ms.
The longer-run median is 15.7% lower for the protected narrow view,
with a recurring high-latency band. The recorded GC collection counts
at open, after the first point, and after the final explicit
collection are 91, 91, 100 in both narrow processes, and 35, 35, 100
in both raw narrow processes. These aggregate counters describe
whole processes, so the cause of the slow calls remains
unestablished. The [long-run observations](evidence/main/narrow-reuse.json)
retain all individual timings.

### Memory estimates

The memory table describes the main read processes. GC heap-in-use
is heap size minus reported free bytes. The opened and final retained
measurements follow explicit collections outside the measured query
loops. The first-point measurement precedes the next forced
collection. The final increment is the median per-process change
over the opened heap. The sampled process peaks include opening
the source, projection, query work and runtime overhead.

| Role | Opened GC estimate, MiB | After first, MiB | Retained GC estimate, MiB | Retained increment, MiB | Peak footprint, MiB | Peak resident, MiB |
|---|---:|---:|---:|---:|---:|---:|
| Unrestricted | 790.4 | 790.4 | 791.1 | 0.7 | 1,408.2 | 1,434.7 |
| Full grant | 790.4 | 790.4 | 791.1 | 0.7 | 1,373.6 | 1,400.5 |
| Attributes | 790.6 | 905.9 | 855.7 | 64.9 | 1,450.7 | 1,477.1 |
| Narrow | 790.4 | 792.4 | 790.6 | 0.1 | 952.9 | 980.1 |
| Wide | 790.6 | 891.7 | 870.4 | 79.9 | 1,388.9 | 1,415.8 |
| Raw attributes | 682.1 | 682.1 | 682.6 | 0.6 | 1,200.4 | 1,224.0 |
| Raw narrow | 29.2 | 29.2 | 30.4 | 0.7 | 51.8 | 60.9 |
| Raw wide | 416.9 | 416.9 | 417.2 | 0.3 | 711.8 | 729.7 |

The protected source is retained in every grant arm, so even the
smallest authorized scope starts with the full-store heap. The
increment is an estimate of retained GC occupancy including any
query caches. Process peaks include transient allocations throughout
the process. Each protected measurement keeps
one effective grant materialized, reused by two principals. Distinct
simultaneously cached grants could increase the retained footprint.
Process-wide sampled maximum physical reads range from 0.3 MB to
19.9 MB across the eight arms, including opening the database. Raw
sampling series are preserved in the
[native observation archive](evidence/query-raw-observations.tar.gz).

## Incremental authorization maintenance

Two reversed rounds independently copy the same main source and
create a retained protected binding for each entity grant. The
first committed edit (revision 81) changes the amount of an item
outside both scopes. A second edit (revision 82) changes a visible
amount. The third (revision 83) moves an authorized person outside
both scopes. After each commit the first query is measured through
the retained handle, and the same query is measured through a
fresh protection wrapper on the same updated source. The remaining
unchanged query suite and prepared points are checked against the
independent physically filtered references.

| Scope | Edit | Trusted commit, ms | Retained first query, ms | Fresh first query, ms | IDs reprojected |
|---|---|---:|---:|---:|---:|
| Narrow | Hidden | 0.757 | 0.114 | 2.640 | 1 |
| Narrow | Visible amount | 0.900 | 0.178 | 2.890 | 1 |
| Narrow | Membership move | 0.455 | 0.357 | 2.932 | 9 |
| Wide | Hidden | 0.485 | 0.088 | 620.739 | 1 |
| Wide | Visible amount | 0.720 | 0.190 | 606.060 | 1 |
| Wide | Membership move | 0.471 | 0.440 | 576.331 | 9 |

Each value is the median of two trials. The first query is a denied
point, an updated visible point, or the visible item's owner
reference, respectively. Binding and protection creation are
recorded separately from these query clocks. The retained handles
report `:incremental` after every adjacent edit. The hidden-only
edit leaves their entire visible reference unchanged. Following the
visible edit the narrow sum changes from −4,736 to 5,289, while
the item amount read by the retained prepared query changes from
−1,024 to 9,001. After moving person 1, the visible owner-ref and
its retained prepared query both return nil, and the all-owner
join counts fall from 256 to 252 (narrow) and 32,768 to 32,764
(wide). Nine considered entity IDs include the changed person and
its incoming reference owners. The physically filtered stores now
have 319 and 40,959 owners, with 1,973 and 266,228 facts.

The wide role's retained adjacent refresh is sub-millisecond in
all six observations, compared with roughly 0.55–0.64 seconds for
a fresh materialization on the corresponding edited snapshot.
The narrower scope starts from far fewer visible owners, so its
fresh rebuild costs are smaller.

Two reversible hidden commits are then applied without reading the
retained binding, taking the source to revision 85. Both scopes
report automatic rebuilds over the current 319 and 40,959 owners,
respectively. The first query takes 2.622 and 3.102 ms for the two
narrow trials and 575.728 and 619.102 ms for wide. Results are
unchanged from the moved physical reference. This observes the
revision-gap fallback as well as the controlled fresh rebuilds.

The same retained handle subsequently denies both normal and
prepared queries after live policy revocation, then reads the new
group-2 scope after the resolver changes. Retiring the handle with
`unbind!` denies both forms even after the original grant is
restored. The maintenance trials validate 512 ordinary and
prepared answers and all 16 expected denial events.
The [maintenance observations](evidence/main/maintenance-pairs.json)
include individual commits, incremental/fresh/gap clocks,
diagnostics and process memory. Maintenance process peak physical
footprint is 1,005–1,006 MiB for narrow and 1,528–1,563 MiB for wide,
including repeated fresh materializations and query work.

## Additional correctness controls

The smaller fixture uses 128 people per tenant, 2,560 entities and
16,896 unrestricted facts. Its cross-store check compares all four
grants against their independent physical databases. It additionally
compares both separate stores that reuse the same actual entity IDs
under different group membership. Six side-read sets check full EAV
relations, indexed AVE and VAE reads, entity and nested pull results,
exact fact counts and index-range results. The bound prepared
operation rejects a different tenant handle, another same-grant
principal's handle, and an unprotected snapshot. A write through a
bound handle is denied and the two source files retain their hashes.
These checks complement the query workload with direct fact and
reference access. See the [cross-store summary](evidence/smoke/cross-store.json),
[small read summary](evidence/smoke/read.json) and
[small maintenance summary](evidence/smoke/maintenance.json).

This experiment measures trusted in-process protected reads on
ordinary local memory-indexed row snapshots. The results cover the
tested data, policy sizes and query forms. Different policy resolvers,
many distinct cached grants and other storage or query systems can
have different costs. The comparisons with physically filtered
stores are internal Javelin controls for equivalent visible facts.

## Reproduction

The [build metadata](evidence/build.json) records the exact
baseline and measured authorization build, source and driver
fingerprints, native DLMDB library and jank version. The
[baseline manifest](evidence/baseline-source.sha256) identifies
the prior 99-file snapshot, and the [M47 manifest](evidence/m47-source.sha256)
identifies the 101 measured source files. The
[compressed source patch](evidence/m47-source.patch.gz) reconstructs
the measured implementation from the baseline commit.
The [physical observation archive](evidence/physical-raw-observations.tar.gz)
contains fact-store admission and reference checks. The [query archive](evidence/query-raw-observations.tar.gz)
includes each checked query clock, diagnostics, sampled physical
memory and raw process outcomes for the main and small schedules.

Follow the [build guide](../../examples/jank/README.md#build-and-run)
through `script/build-jank-dlmdb`, then run the commands below from the
repository root. The measured machine was an Apple M4 Pro with 24 GiB
of memory, macOS 27.0.1 and jank AOT `-O 3` in clean isolated source
builds. The scratch directory holds the generated inputs, independent
stores, binaries and copied maintenance databases.

```sh
scratch=$(mktemp -d)
tools=benchmarks/authorization/tools
evidence=benchmarks/authorization/evidence
mkdir -p "$scratch/baseline-source" "$scratch/m47-source"
git archive 5cf01e147f9e28a31c6c3d8cb64919bd64551849 src | tar -x -C "$scratch/baseline-source"
cp -R "$scratch/baseline-source/src" "$scratch/m47-source/src"
mkdir -p "$scratch/m47-source/src/javelin/auth"
gzip -dc "$evidence/m47-source.patch.gz" | patch -p1 -d "$scratch/m47-source"

sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/baseline-build" authorization-fixture
sh "$tools/build.sh" "$scratch/m47-source/src" "$scratch/m47-build" authorization-bench

python3 -B "$tools/fixture.py" "$scratch/smoke-input" --people-per-tenant 128 --cross-store
python3 -B "$tools/fixture.py" "$scratch/main-input" --people-per-tenant 4096
for size in smoke main; do
  python3 -B "$tools/run.py" load "$scratch/$size-input" "$scratch/$size-loaded" \
    "$scratch/baseline-build/authorization-fixture"
done

python3 -B "$tools/run.py" cross-store "$scratch/smoke-input" "$scratch/smoke-loaded" \
  "$scratch/smoke-cross" "$scratch/m47-build/authorization-bench"
python3 -B "$tools/run.py" maintenance "$scratch/smoke-input" "$scratch/smoke-loaded" \
  "$scratch/smoke-maintenance" "$scratch/m47-build/authorization-bench" --rounds 1 --roles narrow
python3 -B "$tools/run.py" score "$scratch/smoke-input" "$scratch/smoke-loaded" \
  "$scratch/smoke-read" "$scratch/m47-build/authorization-bench" --rounds 1 --repeats 1 \
  --roles unrestricted full attributes narrow wide raw-attributes raw-narrow raw-wide

python3 -B "$tools/run.py" score "$scratch/main-input" "$scratch/main-loaded" \
  "$scratch/main-read" "$scratch/m47-build/authorization-bench" --rounds 4 --repeats 2 \
  --roles unrestricted full attributes narrow wide raw-attributes raw-narrow raw-wide
python3 -B "$tools/run.py" maintenance "$scratch/main-input" "$scratch/main-loaded" \
  "$scratch/main-maintenance" "$scratch/m47-build/authorization-bench" --rounds 2 --roles narrow wide
python3 -B "$tools/run.py" score "$scratch/main-input" "$scratch/main-loaded" \
  "$scratch/narrow-reuse" "$scratch/m47-build/authorization-bench" --rounds 2 --repeats 25 \
  --roles narrow raw-narrow
```
