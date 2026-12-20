# M49 policy construction and reuse

For a reader who could see 22,784 of 46,360 facts, binding a live filter and making
the first point lookup fell from **893.69 ms to 67.84 ms**. A second reader with the
same permissions took **0.78 ms** and reused the visible indexes. A warm pass over
14 queries took 101.42 ms, close to the 104.00 ms measured on
[M48](../M48/README.md).

M49 [resolves shared policy conditions once](../../../doc/adr/0061-policy-reuse.md)
and reuses immutable selections on one connection. All **23,894 checks** passed. One
narrow membership change took longer on M49, and a reader that missed two commits
still paid for a rebuild. The comparisons use two runs in opposite order on a
synthetic local row store.

## Matched workload and baseline

The [M48 fixture](../M48/tools/fixture.py) has 5,126 entities and 46,360 source
facts, four tenants, four items per person, and six principals. The narrow and
granular scopes have 20 visible entities, with 172 and 136 facts respectively. The
wide scope has 2,560 entities and 22,784 facts. Granular principals have two
independent role memberships. Their overlapping policies grant tag values 1 and 2,
with tag 2 granted by both rules, and expose no private attributes. The same
14-query workload covers scalar points, counts, sums, joins, existence and negation
plus the cardinality-many tag probes.

The baseline is commit `3cbdd4af0437d5dbbc4df37a42e34eaadde1145c`, the recorded M48
binary and its frozen engine source. The previously generated physical references
are reused byte-for-byte after verifying all twelve database file hashes, the exact
reference file, policy source and original build fingerprints. Those references were
constructed independently in Python and checked against SQL and exact native Javelin
answers (168 checks across twelve physically filtered stores). The [admission
manifest](evidence/load-proof.json), [exact answers](evidence/physical-answers.edn),
and [baseline provenance](evidence/baseline.json) describe the copied inputs. Both
implementations re-run side-read checks against the physical stores. All timed
source files are copied into private scratch, and read processes leave their
fingerprints unchanged.

The [score driver](tools/score.py) invokes the same [frozen M48 native read and
maintenance driver](../M48/tools/filter_bench.jank) in two reverse-order rounds.
Each read process opens independently, binds a fresh handle, executes the first
allowed scalar point, primes the 14-query suite, and runs 100 scored sweeps for
small scopes and three for the wide scope. The physical arms read the filtered
stores directly on M49. M48 and M49 live arms read the identical policy source
facts. The opening clock is recorded separately. The first-point clock includes
authorization and first use of the ordinary query planner. Each live handle then
opens another reader for the same principal and another principal with the identical
effective grant, checking every result. The original M48 driver's internal
diagnostic reads selection metadata outside query clocks to observe object identity,
and process memory is sampled at 20 ms.

The [lifecycle driver](tools/lifecycle_bench.jank) checks the same narrow and
granular facts in overlapping lifetimes. It opens an equivalent peer, then the
unequal granular and wide scopes. Closing the first handle must deny its prepared
and ordinary reads while the peer retains access. Reopening before and after the
last handle closes tests cache lifetime. One of the two initially equivalent
principals loses its granting role while the other remains authorized, then regains
the role. Retained, fresh and prepared operations are checked against the exact
physical stores throughout. Trusted instrumentation records handle and cache entry
counts without exposing any facts to application queries.

The capacity test adds 34 synthetic principals in a disposable source copy, one per
distinct indexed group. The [independent Python
generator](tools/pressure_fixture.py) constructs the complete visible fact relation
including reference pruning for each group. Every first point is followed by exact
total fact and EAV relation checks. One reader remains active while the other scopes
are opened and retired. The test records entry counts, reopens the newest and oldest
scopes and checks the original reader after eviction and before closing it. M48 has
no connection-local selection cache, so its cache diagnostics are recorded as
unavailable.

The [fallback fixture](tools/fallback_fixture.py) adds a redundant rule granting tag
2 to granular principals through an extra item-owner/group join. The original
granular tag-extra rule already grants these facts. The supplemental policy source
therefore has the same 46,360 data facts and exact physical answers, but its policy
shape requires the general evaluator. Its timing results are kept separate from the
matched main study.

## First use and warm reads

All **17,346** main read answers pass across 18 fresh processes. M49's policy
evaluator resolves principal-bound prefixes, groups compatible read rules and uses
indexed scope postings for the supported shapes. The improvements are largest in
first use and in separate readers with a previously materialized grant.

| Scope | Route | Bind + first point, ms | Binding only, ms | Warm suite median, ms | Warm p95, ms |
|---|---|---:|---:|---:|---:|
| Narrow | Physical | 0.204 | 0.007 | 1.267 | 2.435 |
| Narrow | M48 live | 122.392 | 0.032 | 1.436 | 5.591 |
| Narrow | M49 live | **0.877** | 0.038 | 1.433 | 5.667 |
| Wide | Physical | 0.143 | 0.013 | 104.286 | 106.812 |
| Wide | M48 live | 893.692 | 0.030 | 104.004 | 105.571 |
| Wide | M49 live | **67.841** | 0.035 | 101.420 | 107.083 |
| Granular | Physical | 0.120 | 0.005 | 1.160 | 2.311 |
| Granular | M48 live | 178.205 | 0.029 | 1.336 | 5.474 |
| Granular | M49 live | **0.913** | 0.035 | 1.326 | 5.532 |

We added binding and the first lookup in each process, then took the median.
First use was about 140 times faster for the narrow policy, 13 times faster for
the wide policy and 195 times faster for the granular policy.
The wide individual M49 first-query clocks are 67.761 and 67.851 ms, compared with
903.382 and 883.941 ms in M48. Binding itself is inexpensive on either
implementation. The measured cost is primarily paid by the first lookup. The pooled
warm wide suite median is about 2.5% lower than M48, and warm small-scope medians
are within 1%. All physical control results agree with their live counterparts.

Warm small scopes retain the recurring tail seen in M48. In each narrow arm, 22 of
200 protected sweeps exceed 3 ms. Both granular live arms have 20 of 200 above 3 ms.
Physical narrow and granular sweeps remain under 3 ms. M49's protected narrow
maximum is 5.991 ms, versus 5.888 ms in M48. No tested small-scope warm sweep
exceeds 30 ms. The wide scope has six scored observations per route, so its
nearest-rank p95 is the maximum. See [read
observations](evidence/read-pairs.json.gz).

### Separate reader reuse

A new reader is bound to the same principal after the warm sweeps, queried once and
retired. Another reader with a different principal but identical effective grant is
then bound and queried while the original reader stays live.

| Scope | M48 same principal, bind + first ms | M49 same principal, ms | M48 equivalent principal, ms | M49 equivalent principal, ms |
|---|---:|---:|---:|---:|
| Narrow | 122.237 | 0.395 | 121.178 | 0.321 |
| Wide | 895.461 | 0.882 | 893.551 | 0.776 |
| Granular | 171.036 | 0.401 | 169.442 | 0.324 |

For all three scopes in both final M49 processes, the new reader shares the original
projected snapshot, row and value set by object identity, including when the
principal is distinct. Both M48 processes in every scope construct independent
selections. M49 still resolves the principal and the effective signature for a new
reader. A warm read on a previously resolved handle has a different cost from
opening a reader and validating equivalence.

## Memory and reader lifetimes

The GC heap-in-use estimate is Boehm heap size minus free bytes. Explicit
collections precede the open and retained measurements and follow the final
equivalent-reader probe. Peak physical footprint is process-wide, sampled
independently, and includes source opening and temporary allocations. All values
below are medians over the paired read processes.

| Scope | Route | Opened heap, MiB | Single-reader retained increment, MiB | Second-reader retained increment, MiB | Peak footprint, MiB |
|---|---|---:|---:|---:|---:|
| Narrow | Physical | 26.83 | 0.01 | | 39.75 |
| Narrow | M48 | 86.08 | 0.04 | 0.02 | 137.18 |
| Narrow | M49 | 85.78 | 0.03 | -0.01 | 137.16 |
| Wide | Physical | 56.46 | 2.49 | | 94.03 |
| Wide | M48 | 85.99 | 14.85 | 8.61 | 163.98 |
| Wide | M49 | 85.82 | 14.66 | -0.01 | 154.70 |
| Granular | Physical | 26.75 | 0.02 | | 39.77 |
| Granular | M48 | 85.99 | 0.04 | 0.05 | 137.23 |
| Granular | M49 | 85.85 | 0.05 | -0.01 | 137.19 |

The source heap dominates each live process. The small negative increments are GC
occupancy estimate variation. For the wide equivalent grant, the incremental
retained heap of the second reader falls from 8.61 MiB to effectively zero, while
the first selection's increment remains near 15 MiB. Peak physical footprint also
falls by 9.28 MiB in the wide matched comparison.

The supplemental lifecycle runs provide 300 exact query/prepared/trusted-source
checks across the two builds, plus direct identity, role-count and denied-read
checks. M49 reports one cache entry for one reader, still one entry for two
equivalent readers, and three entries when the unequal wide and granular readers
join the two narrow readers. The unequal projections have distinct snapshot and row
identities. After the first reader closes, its ordinary and both prepared execution
forms are denied, but the equivalent peer remains authorized. Opening a new reader
while that peer is alive shares its projection. Closing all four readers clears the
cache to zero entries on both runs.

| Lifecycle probe, narrow | M48 first point, ms | M49 first point, ms | M49 reuse observation |
|---|---:|---:|---|
| New equivalent peer | 123.944 | 0.415 | shared |
| Closed original, surviving peer | 0.093 | 0.097 | existing handle |
| Reopen with peer alive | 122.593 | 0.355 | shared |
| Reopen after every reader closes | 115.353 | 0.746 | local build |
| Revoke one principal | 2.266 | 0.398 | local build |
| Equivalent peer after revocation | 119.037 | 0.710 | local build |
| Fresh revoked principal | 2.332 | 0.333 | shared empty projection |
| Fresh authorized peer | 114.305 | 0.317 | shared |
| Restore revoked principal | 120.730 | 0.724 | local build |
| Peer after restoration | 115.371 | 0.324 | shared |

These times cover the first point lookup alone. Revoking one reader produced a
different selection from the peer who retained access. The two readers shared a
selection again after restoration. The source connection remained usable after all
readers closed.

Clearing the cache did not immediately reduce the measured heap. It held zero
entries after all readers closed, but the first heap estimate after collection was
100.08 MiB, close to 100.11 MiB with the wide reader open. The estimate fell to
86.45 MiB after a later close and collection. See [lifecycle
observations](evidence/lifecycle.json.gz).

### Bounded cache under unequal scopes

Each of the two pressure rounds on each build checks 37 points, 37 full EAV sets and
37 counts after opening 34 distinct group grants in one revision (444 checks across
four processes). M49 reaches exactly 32 cached entries and never exceeds the limit.
Opening a new handle for the newest group reuses its cached selection. A new
handle for the oldest group rebuilds its selection because that entry has been
evicted. The original reader keeps its own selection and continues to return
the correct facts. The cache empties when the last reader closes.

| Pressure probe | M48 point, ms | M49 point, ms |
|---|---:|---:|
| Distinct group first point (66 across two runs) | 122.478 | 0.770 |
| Original reader after eviction | 0.105 | 0.118 |
| Newest group reopened | 125.482 | 0.361 |
| Oldest group reopened | 123.388 | 0.764 |

For distinct groups, first points took 0.674–5.834 ms on M49 and 119.563–133.918 ms
on M48. The M49 heap estimates were 100.20 MiB at open, 109.43 MiB with the
populated cache and 100.33 MiB after all readers closed. This process also held the
extra principals and the independently generated reference facts, so its absolute
heap sizes differ from those of the main read experiment. See [capacity
observations](evidence/pressure.json.gz) and [independent group
facts](evidence/pressure.edn.gz).

## Revision maintenance, skipped commits and fresh readers

Both builds use the M48 maintenance schedule against disposable copies of the same
source. An outside-scope edit, a visible value edit and a membership move are
followed by the retained reader's first point, a full suite, prepared queries and a
further fresh reader on that revision. The fresh reader comes **after the retained
reader has already refreshed its selection**. Thus the M49 fresh query can reuse the
current-revision cache. Its clocks measure follow-up reader cost in the same
connection, whereas the M48 fresh reader rebuilds. They should be interpreted
alongside the cold first-use results above.

| Scope | Edit | M48 retained, ms | M49 retained, ms | M48 fresh after refresh, ms | M49 fresh after refresh, ms | IDs revisited |
|---|---|---:|---:|---:|---:|---:|
| Narrow | Outside-scope value | 2.306 | 0.385 | 122.171 | 0.312 | 1 |
| Narrow | Visible value | 2.527 | 0.418 | 122.786 | 0.300 | 1 |
| Narrow | Membership move | 2.482 | 2.740 | 121.919 | 0.332 | 9 |
| Wide | Outside-scope value | 10.790 | 0.962 | 888.775 | 0.907 | 1 |
| Wide | Visible value | 11.304 | 1.032 | 864.048 | 0.929 | 1 |
| Wide | Membership move | 5.460 | 1.337 | 861.930 | 0.851 | 9 |
| Granular | Outside-scope value | 2.252 | 0.364 | 173.006 | 0.312 | 1 |
| Granular | Visible value | 2.616 | 0.416 | 170.561 | 0.324 | 1 |
| Granular | Membership move | 2.458 | 0.545 | 172.581 | 0.323 | 9 |

M49 retains the incremental path in all 18 adjacent edit observations, as M48 does.
Unchanged rows remain shared across the outside-scope and visible edits, and when
the membership moves the affected row is replaced while unchanged value sets remain
shared. The narrow membership move has one longer M49 observation (4.909 ms),
yielding the 2.740 ms two-run median despite the other observation finishing in
0.571 ms. Both M48 retained move clocks are 2.482 ms. These two samples cannot
explain the slower call. Wide retained update medians improve by between 4.1 and
11.2 times. Trusted commit clocks are measured separately in the raw observations.

| Scope | M48 two-revision gap, rebuild ms | M49 two-revision gap, rebuild ms | M48 role revocation, ms | M49 role revocation, ms |
|---|---:|---:|---:|---:|
| Narrow | 121.896 | 0.724 | 2.202 | 0.379 |
| Wide | 858.377 | 70.444 | 2.218 | 0.409 |
| Granular | 170.506 | 0.828 | 2.265 | 0.392 |

Both mechanisms rebuild when the reader skips two commits. The initialized
selections contain 19 narrow, 2,559 wide, and 19 granular owners after the
membership move, verified against the independent physical references. The M49 gap
is approximately 12.2 times faster in the wide scope, and over 168 times faster for
the small scopes. The role transition removes every granting role datom, verifies
zero on the trusted source, and checks both retained and fresh live readers and old
prepared reads against the empty physical store. Changing the narrow principal to
group 2 rebuilds the selection in 0.784 ms on M49 versus 126.567 ms on M48. The
earlier immutable predicate snapshot remains unchanged after source revisions and
retirement of the live reader. Both implementations deny retired ordinary and
prepared reads. All **1,328** maintenance query and prepared checks pass across the
twelve processes. See [maintenance observations](evidence/maintenance.json.gz).

## General policy fallback control

The additional owner join requires the general query evaluator. The other
rules still use the indexed path. M49 can verify that a second handle belongs
to the same principal on the same connection. It cannot establish that two
different principals have equal access through this join, so each gets a
separate selection. The visible facts and application queries stay unchanged.

| Scope | Route | Bind + first point, ms | Warm suite, ms | Same principal bind + first, ms | Equivalent principal bind + first, ms |
|---|---|---:|---:|---:|---:|
| Narrow | Physical | 0.134 | 1.351 | | |
| Narrow | M48 | 125.474 | 1.462 | 123.258 | 123.269 |
| Narrow | M49 | 1.022 | 1.474 | 0.434 | 0.895 |
| Granular | Physical | 0.130 | 1.227 | | |
| Granular | M48 | 180.452 | 1.360 | 182.608 | 173.005 |
| Granular | M49 | 1.467 | 1.375 | 0.408 | 1.310 |

In both runs, handles for the same principal shared the same snapshot, rows
and value sets. Different principals had distinct copies. Even the narrow
role, which gains no facts from the extra rule, needs this check. All 4,396
fallback read answers and 32 fallback side-read checks pass. The fallback clocks use
25 scored sweeps per process and should be compared within this experiment. See
[fallback read observations](evidence/fallback-read.json.gz).

## Interpretation and limits

The full final schedule passes 23,894 exact query, prepared, relation and count
checks, including 80 direct side-read checks, plus the extra lifecycle
identity/denial and capacity diagnostics. The 168 prior physical proof checks are
reused and verified by file fingerprint.

A first read of the wide selection still takes tens of milliseconds because the
evaluator builds the visible indexes. Different principals can share those indexes
only if all rules support comparison of their resolved bindings. Otherwise only
handles for the same verified principal can share. Each connection caches up to 32
selections for one revision. Active readers can retain their own selections after
eviction.

These results describe two rounds on one machine and one synthetic dataset. Longer
chains of relationships, more frequent writes and longer reader lifetimes can change
the cost of building and retaining selections.

The [build metadata](evidence/build.json) records compiler flags, source and tool
manifests, binaries and native object fingerprints. The candidate build reused
[unchanged M48 modules](evidence/cache-seed.json) after checking them byte for byte.
It recompiled all changed modules, their dependents, both benchmark drivers and the
shared loader. The baseline binary matched its recorded M48 fingerprint. The final
source and tool manifests matched the working tree. The [raw native
observations](evidence/raw-observations.tar.gz) contain the scored timings, memory
samples and validation events.

## Reproduction

Build the local DLMDB library using the [Javelin build
guide](../../../examples/jank/README.md#build-and-run), then run these commands from
the repository root. They compile clean native binaries at `-O 3` using the M48
fixture and reference store loader.

```sh
scratch=$(mktemp -d)
tools=benchmarks/authorization/M49/tools
m48=benchmarks/authorization/M48/tools
shared=benchmarks/authorization/tools
mkdir -p "$scratch/m47-source" "$scratch/m48-source" "$scratch/m49-source"
git archive 43fb673b src | tar -x -C "$scratch/m47-source"
git archive 3cbdd4af src | tar -x -C "$scratch/m48-source"
cp -R src "$scratch/m49-source/src"
sh "$m48/build.sh" "$scratch/m47-source/src" "$scratch/m47-build" oracle-fixture
for rev in m48 m49; do
  sh "$tools/build.sh" "$scratch/$rev-source/src" "$scratch/$rev-build" filter-bench lifecycle-bench
done
python3 -B "$m48/fixture.py" "$scratch/input" --people-per-tenant 256
python3 -B "$shared/run.py" load "$scratch/input" "$scratch/physical" "$scratch/m47-build/oracle-fixture"
"$scratch/m48-build/filter-bench" load "$scratch/input" "$scratch/policy"
python3 -B "$tools/pressure_fixture.py" "$scratch/input/pressure.edn"
for mode in sides read maintenance; do
  python3 -B "$tools/score.py" "$mode" "$scratch/input" "$scratch/physical" "$scratch/policy" \
    "$scratch/m48-build/filter-bench" "$scratch/m49-build/filter-bench" "$scratch/$mode" --rounds 2
done
for mode in lifecycle pressure; do
  python3 -B "$tools/score.py" "$mode" "$scratch/input" "$scratch/physical" "$scratch/policy" \
    "$scratch/m48-build/lifecycle-bench" "$scratch/m49-build/lifecycle-bench" "$scratch/$mode" --rounds 2
done
python3 -B "$tools/fallback_fixture.py" "$scratch/input" "$scratch/fallback-input"
"$scratch/m48-build/filter-bench" load "$scratch/fallback-input" "$scratch/fallback-policy"
for mode in sides read; do
  python3 -B "$tools/score.py" "$mode" "$scratch/fallback-input" "$scratch/physical" "$scratch/fallback-policy" \
    "$scratch/m48-build/filter-bench" "$scratch/m49-build/filter-bench" "$scratch/fallback-$mode" \
    --roles narrow granular --rounds 2 --narrow-repeats 25
done
```
