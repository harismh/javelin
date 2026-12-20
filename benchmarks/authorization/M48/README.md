# M48 filtered reads

After the first read, a live [`d/filter`](../../../examples/jank/README.md#authorized-reads)
ran 14 queries over 22,784 visible facts in **104.37 ms**. A separate
database containing only those facts took **103.97 ms**. Creating the
live filter and making the first lookup took **896 ms**. A second
handle for the same principal paid nearly the same cost.

The study compares snapshot predicates and live policies on local row
stores. Each uses ordinary `d/q`. We also measured M47's `auth/protect`
and `auth/bind` where their attribute and indexed-value grants can
select exactly the same facts.

## Fixture and reference

The [generator](tools/fixture.py) extends the deterministic M47 fixture to 256 people per tenant, with four tenants, four items per person and six principals. The source contains 5,126 entities and 46,360 facts. Every item includes three values of the cardinality-many `:item/tag` attribute. The two standard scopes select one group or 128 groups, respectively. Those scopes correspond exactly to the M47 groups, including the removal of incoming references to out-of-scope targets. The granular scope also removes private attributes and permits tags 1 and 2. Tag 2 has two independent matching policy rules, one for the granular role and another for the tag-extra role. Both role memberships are present on each granular principal. Principals with the same grants have distinct entity IDs and lookup references. The corresponding predicate filter calls `d/entity` on the immutable source to determine membership and reference targets, and checks each individual datom against the same attributes and value rules.

| Initial scope | Entities | Facts |
|---|---:|---:|
| Full source | 5,126 | 46,360 |
| Narrow | 20 | 172 |
| Wide | 2,560 | 22,784 |
| Granular | 20 | 136 |
| Empty | 0 | 0 |

Each physical store is generated independently in Python by selecting source rows and values and removing references to absent entities. The workload reuses the M47 point, count, sum, join, existence and negation queries and adds a tag-value relation and a value-specific count. The [plain M47 oracle](tools/oracle_fixture.jank) loads the physical stores independently from their row inputs, including a genuinely empty store, and checks each query against SQL and Python reference answers. It saves exact Javelin values to compare subsequent results, including nil counts. All 168 oracle checks across twelve stores pass. See the recorded [physical results](evidence/physical.ednl), [exact answers](evidence/physical-answers.edn) and [admission manifest](evidence/load-proof.json).

## First use and warm reads

All **20,282 exact query answers** pass in the final two reverse-order rounds. Each arm runs in a fresh process. It opens its source, binds or materializes the filter, executes the first allowed scalar point, primes the 14-query suite, and executes 100 scored sweeps for each small scope or three for the wide scope. The two M48 filter arms open the policy source. The M47 arm opens a separately populated plain-schema source with identical facts. The physical controls open smaller, independently populated stores with the same visible facts. Opening is outside the clocks below. The M47 grant's schema has eleven authorized attributes, while the M48 projected and physical schemas also retain the source's four user attributes with no visible user facts.

| Scope | Route | Binding or construction, ms | Bind + first point, ms | Warm suite median, ms | Warm p95, ms |
|---|---|---:|---:|---:|---:|
| Narrow | Physical | 0.009 | 0.157 | 1.281 | 2.422 |
| Narrow | M47 grant | 0.030 | 0.462 | 1.503 | 5.714 |
| Narrow | M48 predicate | 171.735 | 171.861 | 1.373 | 5.540 |
| Narrow | M48 live | 0.029 | 129.949 | 1.429 | 5.682 |
| Wide | Physical | 0.012 | 0.141 | 103.971 | 105.153 |
| Wide | M47 grant | 0.021 | 33.389 | 98.392 | 102.444 |
| Wide | M48 predicate | 228.378 | 228.508 | 100.184 | 100.952 |
| Wide | M48 live | 0.031 | 896.253 | 104.374 | 109.506 |
| Granular | Physical | 0.007 | 0.124 | 1.187 | 2.379 |
| Granular | M48 predicate | 154.995 | 155.125 | 1.277 | 5.369 |
| Granular | M48 live | 0.031 | 172.757 | 1.339 | 5.453 |

Binding plus first point is the median of each process's sum. It includes the eager per-datom predicate scan, which precedes its first query. The policy connection instead resolves and materializes on the first query. M47 binding includes both protection and binding. Both live mechanisms call the ordinary query engine for subsequent reads. Relative to M47, M48 live first use is approximately 281 times slower for the narrow scope and 26.8 times slower for the wide scope. Warm medians differ by -4.9% and +6.1%, respectively. The wide live first-use clocks span 877.805–914.701 ms, and the narrow live clocks span 123.972–135.926 ms. Those results expose the cost of policy-query evaluation on the full source, particularly when repeated statements address separate attributes. The granular case has no exact M47 counterpart because it exposes selected values within the same attribute.

The small-scope warm clocks show repeatable tail latencies at a smaller scale than M47's original 81,920-entity study. There are 22 of 200 live narrow sweeps above 3 ms, compared with 22 M47 and 21 predicate narrow sweeps. Both live narrow processes usually encounter a slow sweep every eight or nine sweeps. The granular live and predicate arms have 19 and 20 of 200 sweeps above 3 ms, respectively. All 400 physical small-scope sweeps remain below 3 ms. No small-scope sweep on any tested route exceeds 30 ms. Live narrow's maximum is 5.977 ms and live granular's is 5.738 ms. The GC counters increase by twelve between first use and the retained heap measurement in each live narrow process, including the final explicit collection. That is consistent with approximately one additional collection per slow sweep. No per-query collection attribution is available, so the counters establish correlation only. See the individual clocks in the [read observations](evidence/read-pairs.json.gz).

## Reuse and memory

An extra handle is bound to the same principal after the timed sweeps, then retired. A separate second principal with the identical effective grant is bound and queried. M47's second principal reuses its protection wrapper. M48's live connections share the trusted source connection but have separate selection state. For both processes of each M48 live role, the existing handle returns the same projected snapshot, row and value-set identities on repeat reads. Both new handles have distinct projected snapshot, row and value-set identities and incur another policy evaluation. This is observed even for the same principal.

| Scope | M47 second principal first point, ms | M48 new handle for same principal, ms | M48 second principal first point, ms |
|---|---:|---:|---:|
| Narrow | 0.045 | 122.060 | 122.522 |
| Wide | 0.075 | 881.239 | 844.108 |
| Granular | | 170.666 | 171.235 |

The immutable predicate's projection also constructs independent row and value-set objects relative to its original source. Adjacent policy revisions do reuse unaffected persistent rows, as measured below. The current implementation's scope indexes are retained per live handle.

GC heap-in-use estimates subtract free bytes from Boehm's heap size after explicit collections at open and after the scored sweeps. The latter precedes construction of the additional M48 handles. Native process footprint is sampled independently at 20 ms. Peak footprint includes database opening, allocations during filtering and the additional principal tests, where applicable.

| Scope | Route | Opened heap, MiB | Retained heap increment, MiB | Peak footprint, MiB |
|---|---|---:|---:|---:|
| Narrow | Physical | 27.0 | -0.01 | 39.8 |
| Narrow | M47 | 84.2 | 0.07 | 137.2 |
| Narrow | Predicate | 85.9 | 0.48 | 137.2 |
| Narrow | Live | 85.9 | 0.04 | 137.3 |
| Wide | Physical | 56.2 | 0.00 | 94.0 |
| Wide | M47 | 84.1 | 9.37 | 154.7 |
| Wide | Predicate | 85.9 | 13.08 | 154.6 |
| Wide | Live | 86.0 | 14.88 | 172.7 |
| Granular | Physical | 26.8 | 0.01 | 39.7 |
| Granular | Predicate | 85.3 | 0.41 | 137.2 |
| Granular | Live | 85.9 | 0.03 | 137.2 |

The small negative changes are GC occupancy estimate noise. The live wide processes retain a median **9.09 MiB** more heap after another equal-grant principal's first query, above the single retained handle estimate. The corresponding changes for narrow and granular are 0.04 and 0.06 MiB. The retained estimates include query/runtime state alongside projection objects.

## Local edits, role changes and skipped revisions

Two reverse-order maintenance rounds start each arm with a fresh copy of the source file. The first commit changes one value outside both standard scopes. The second changes a visible item amount. The third moves a person out of the access group, also changing the visibility of incoming references. For each edit the first retained-handle query and subsequent suite are checked against the physical store for that state. A fresh binding executes the same point on the same new revision. The commit clocks are measured separately and excluded from the query clocks.

| Scope | Edit | M47 retained, ms | M47 fresh, ms | M48 retained, ms | M48 fresh, ms | M48 owners revisited |
|---|---|---:|---:|---:|---:|---:|
| Narrow | Hidden | 0.065 | 0.234 | 2.285 | 124.539 | 1 |
| Narrow | Visible amount | 0.130 | 0.239 | 2.602 | 123.530 | 1 |
| Narrow | Membership move | 0.326 | 0.203 | 2.490 | 126.850 | 9 |
| Wide | Hidden | 0.103 | 37.520 | 13.431 | 895.202 | 1 |
| Wide | Visible amount | 0.175 | 29.838 | 8.729 | 869.825 | 1 |
| Wide | Membership move | 0.460 | 30.528 | 5.615 | 842.854 | 9 |
| Granular | Hidden | | | 2.382 | 176.488 | 1 |
| Granular | Visible amount | | | 2.694 | 172.333 | 1 |
| Granular | Membership move | | | 2.481 | 181.559 | 9 |

Median trusted commit clocks for M48 range from 0.397 to 0.693 ms across these nine observations. The changed entity and attribute hints permit a constrained policy evaluation on the changed entity, followed by persistent index maintenance. The reference visibility change also revisits incoming links. All nine M48 adjacent edit/scope combinations are reported as incremental in both rounds. A known unchanged item row is identity-shared across the hidden and visible value edits. After the membership move its row object changes with the removed owner link, while its unchanged item-key value set remains identity-shared. The first wide membership-move query is approximately 150 times faster through the retained handle than a fresh binding, although still about 12.2 times slower than the matched M47 retained query.

A two-commit gap with reversible hidden edits forces a full policy rebuild from the current revision. The median first query is 123.227 ms narrow, 843.142 ms wide, and 172.177 ms granular. The matched M47 gap clocks are 0.236 ms narrow and 31.180 ms wide. All gap answers agree with the independent physical references. The M48 rebuild diagnoses 19, 2,559 and 19 projected owners respectively after the earlier membership move.

The next commit retracts the actual granting role membership or memberships. Each run verifies zero role datoms on the trusted principal and checks the retained and fresh live point, the full suite, and both explicit and implicit prepared execution against the empty physical store. Median first revocation queries take 2.271 ms narrow, 4.986 ms wide and 2.202 ms granular. They diagnose a complete selection rebuild with zero visible owners. The narrow principal is then switched to group 2 and restored to the standard role, with a median first point of 122.214 ms and the same exact results as the independently filtered group-2 store. Closing the live handle rejects later reads and both normal forms of prepared execution even when the trusted source restores the role. A previously retained immutable predicate snapshot continues to match the initial physical answers after the later commits.

All 664 M48 and 584 M47 maintenance query/prepared checks pass. Initial side-read comparisons also pass for all six M48 arm/scope combinations, checking the complete EAV relation, AVE and VAE selections, indexed ranges, entity/pull and total count (48 checks). See the [maintenance observations](evidence/maintenance.json.gz), [M47 maintenance observations](evidence/m47-maintenance.json), and [native raw observations](evidence/raw-observations.tar.gz).

## Limits of the measurements

These synthetic workloads exercise direct joins between principals and groups, overlapping roles, per-value rules, reference visibility and a change in a principal's group. The first policy read includes a separate Datalog query for each rule and the cost of building indexes. The snapshot predicate uses ordinary `d/entity` calls on the source and scans every fact once.

All comparisons use Javelin with matched visible facts. Longer chains of relationships, different data sizes, predicates, storage modes or hardware may change the results. The wide scope has only six scored passes per arm, so its nearest-rank p95 is the maximum. Each small scope has 200 passes per arm.

### Revocation check and driver rebuild

A preliminary run used a stale benchmark driver compiled before the role attribute became cardinality-many. Adding a role preserved the existing grant, as expected for a many-valued attribute. That run stopped at the revocation check. All tables and totals exclude it. The [preflight comparison](evidence/preflight-driver-proof.ednl) shows that the earlier binary omitted a field present in the driver source.

We rebuilt the driver, verified role retraction and raw role counts, and reran the complete schedule. The independent [role control](evidence/role-control.ednl) ([source](evidence/role-control-source.jank)) confirms that adding an unrelated role leaves access available until the granting role is retracted.

The [build metadata](evidence/build.json) records fingerprints for the final binaries, tools, engine sources and object files. The isolated M48 build began with [byte-identical M47 module objects](evidence/cache-seed.json). The final build [invalidated changed modules and their dependents](evidence/cache-relink.json) and forced recompilation of the driver after its last edits. The commands below also support clean independent builds.

## Reproduction

Run from the repository root, after building the native DLMDB library as described in the [build guide](../../../examples/jank/README.md#build-and-run). The benchmark uses independent native AOT builds with `-O 3`, isolated compilation directories and ordinary local persistent row databases. The [source checksums](evidence/m48-source.sha256) identify the measured implementation. [M47 checksums](evidence/m47-source.sha256) identify the baseline at commit `43fb673bb935e4e1a5ae51ab941da67e7d02dd2f`. All benchmark and fixture paths are generated in the private scratch directory.

```sh
scratch=$(mktemp -d)
tools=benchmarks/authorization/M48/tools
shared=benchmarks/authorization/tools
mkdir -p "$scratch/m47-source" "$scratch/m48-source"
git archive 43fb673b src | tar -x -C "$scratch/m47-source"
cp -R src "$scratch/m48-source/src"
sh "$tools/build.sh" "$scratch/m47-source/src" "$scratch/m47-build" oracle-fixture authorization-bench
sh "$tools/build.sh" "$scratch/m48-source/src" "$scratch/m48-build" filter-bench
python3 -B "$tools/fixture.py" "$scratch/input" --people-per-tenant 256
python3 -B "$shared/run.py" load "$scratch/input" "$scratch/physical" "$scratch/m47-build/oracle-fixture"
"$scratch/m48-build/filter-bench" load "$scratch/input" "$scratch/policy"
for mode in sides read maintenance; do
  python3 -B "$tools/score.py" "$mode" "$scratch/input" "$scratch/physical" "$scratch/policy" \
    "$scratch/m48-build/filter-bench" "$scratch/m47-build/authorization-bench" "$scratch/$mode" \
    --rounds 2 --repeats 3 --narrow-repeats 100
done
python3 -B "$shared/run.py" maintenance "$scratch/input" "$scratch/physical" "$scratch/m47-maintenance" \
  "$scratch/m47-build/authorization-bench" --rounds 2 --roles narrow wide
```
