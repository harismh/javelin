# M59 differential provenance between two immutable snapshots

One customer changes regions. Eight of 1,024 invoices move between
regional totals. M59 compares two snapshots of the same store and
traces all eight moves to a single change in the customer's record.

Running the query twice took about 25 ms. Explaining the change from
scratch took 57.93 ms with exact tracking off. With tracking on, a
reader that already held the old proof graph could refresh it and
explain the change in 16.09 ms. Including planning and building that
first graph brought the time to 30.34 ms. The reader shared 1,016
unchanged parts of the graph across snapshots. The tables call this
in-memory representation a DAG (directed acyclic graph).

[ADR-0072](../../../doc/adr/0072-differential-provenance.md) describes
the endpoint contract. Its source namespace is new, and M58's ordinary
query, write and retained-storage implementations remain byte-identical.
The [M58 native answer study](../M58/README.md#native-answer-continuity)
provides the previous query-engine regression evidence. This study uses
bounded, independent invoice/customer fixtures and measures the new
explanation functionality.

## Endpoint scenarios and verification

The fixture starts with one invoice per sale ID, up to eight invoices
per customer, cardinality-one amounts and references, and overlapping
tags and customer regions. Wide cases add many values to one invoice.
The independent model constructs the result, multiplicities, minimum
winners, groups and per-root proof multisets directly from those facts.
The benchmark independently expands each changed expression into its
tiny proof-term multiset (at most two proofs per basis in these fixtures)
and checks it against that model. The measured implementation works on
factorized expressions.

The following table shows the independent expected output at 1,024
invoices. The same endpoint oracle drives both history settings and
retained representations. Rows added/removed, group summaries, basis
count changes, proofs and actual fact changes are compared separately
in every explanation arm.

| Scenario | Answer changed | Changed roots | Changed root/basis entries | Global basis changes | Group changes | Changed facts add/retract | Contributors enter/leave |
|---|---|---:|---:|---:|---:|---:|---:|
| upstream | yes | 8 | 16 | 16 | 2 | 1 / 1 | 1 / 1 |
| dense | yes | 1024 | 2048 | 2048 | 2 | 128 / 128 | 128 / 128 |
| swap | no | 2 | 4 | 4 | 0 | 2 / 2 | 2 / 2 |
| membership | yes | 16 | 16 | 16 | 16 | 1 / 1 | 9 / 9 |
| support | no | 1 | 1 | 1 | 1 | 0 / 1 | 0 / 1 |
| proof | no | 1 | 1 | 0 | 0 | 1 / 1 | 1 / 1 |
| ties | no | 1 | 2 | 2 | 1 | 1 / 1 | 1 / 1 |
| last-winner | yes | 4 | 8 | 8 | 1 | 4 / 4 | 4 / 4 |
| wide | yes | 1 | 2048 | 2048 | 2 | 1 / 1 | 1 / 1 |
| roundtrip | no | 0 | 0 | 0 | 0 | 0 / 0 | 0 / 0 |
| same-revision | no | 0 | 0 | 0 | 0 | 0 / 0 | 0 / 0 |
| gap | yes | 8 | 16 | 16 | 2 | 1 / 1 | 1 / 1 |

- **Upstream and gap** move customer 1 from East to West. Eight invoices
  retain their amounts and customer links. The only reported fact
  retraction/addition is the customer's region. In gap, 32 unrelated
  writes follow that relevant change, producing a 33-publication interval.
- **Dense** exchanges all customer regions, affecting every invoice.
  **Wide** moves one invoice with 1,024 distinct values. Its changed
  reference is a single retract/add pair with 2,048 root/basis changes.
- **Swap** exchanges two same-group invoice amounts, preserving the
  count, sum and group summary. Four basis rows and two root proofs change.
- **Membership** exchanges the East membership of two customers. Eight
  rows enter and eight leave. Nine contributors enter and nine leave,
  including invoice links that still exist in the database. One entered
  and one departed region fact are actually new/retracted within the
  query's contributing facts.
- **Support** retracts a tag that overlaps the customer-region union
  arm. One multiplicity goes from two to one, keeping the row present.
  **Proof** moves an invoice to another customer in the same region.
  The root expression changes while the projected row and its positive
  multiplicity remain equal.
- **Ties** changes the amount of one of four invoices tied for the
  minimum. Three winners remain. **Last-winner** starts with the same
  four invoices and changes all four amounts in one batch.
- **Roundtrip** changes a customer's region and restores it in two real
  committed transactions. Its endpoint diff is empty, as is the
  same-revision case. The gap still reports the earlier region change
  even after its history entry expires.

The endpoint definition limits facts to contributors to this query.
An unchanged EAV can enter or leave a derivation. The returned
explanation includes both contributing-set changes and endpoint truth
changes. The roundtrip proves that the output concerns the available
endpoints even when exact history happens to be present.

All 156 timing processes pass, with four arms per process (624 timed
calls, including 468 full explanations). There are 5,928 result,
proof-bag, retained support and snapshot-fact equality checks in those
processes, plus route, history and scenario assertions. Both old and
new DBs are independently read back in each process and all original
facts stay accessible. Separate footprint processes apply the same
oracle checks.

## Cost of producing an explanation

The [driver](tools/m59_bench.jank) creates both immutable in-memory
snapshots and retains them for one process. It rotates four matched
arms over four process rounds, each arm appearing in each position.
Transactions, endpoint model evaluation and verification are outside
the clocks. Each provenance arm compiles its own plan and includes
any first logical materialization in the subsequent action's clock.
The explanation call returns an eager result map with factorized proof
expressions. The independent validation traverses those expressions
after timing.

| Arm | Clocked comparison | Separate setup |
|---|---|---|
| Fresh | `diff/compare` on the two immutable values | plan compilation |
| Pre-retained | `diff/compare-states` on two complete states | compilation and both retained builds |
| Advance + compare | `retained/advance` of the old state, then `diff/compare-states` | compilation and the old retained build |
| Answer-only | two ordinary `d/q` calls returning endpoint results | none |

The retained setups are performed against the pinned immutable
snapshots. The measured comparison costs assume those states are
already available when stated. End-to-end clocks sum setup and
comparison in the same observation, with all preparation and refresh
components in the raw data.

Without exact tracking, the ordinary writer still maintains bounded row
summaries. There are zero exact-history bytes in every untracked case.
The two comparisons themselves never request history. The advance arm
explicitly invokes the existing M58 refresh policy, which rebuilds
when exact coverage is unavailable or its root budget is exceeded.
The tracked matrix adds a temporary exact tracker before the fixture
edits, and the 33-publication gap deliberately exceeds coverage.

### Untracked, two available snapshots

The following comparison clocks are median ms over four fresh processes
per case. The answer pair returns endpoint results. The other arms
return the fully checked differential explanation. Plan and retained
build costs are shown separately below.

| Scenario | 128 fresh | 128 pre-retained | 128 advance + compare | 128 answer pair | 1024 fresh | 1024 pre-retained | 1024 advance + compare | 1024 answer pair |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| upstream | 6.914 | 3.793 | 4.730 | 2.826 | 57.930 | 30.640 | 44.712 | 25.104 |
| dense | 6.785 | 4.306 | 5.822 | 3.932 | 66.731 | 39.410 | 53.111 | 25.239 |
| swap | 6.463 | 3.026 | 5.151 | 2.841 | 58.562 | 31.154 | 44.815 | 24.680 |
| membership | 3.964 | 1.182 | 3.257 | 0.857 | 26.451 | 11.495 | 19.023 | 5.509 |
| support | 14.197 | 7.622 | 10.772 | 8.664 | 144.649 | 81.961 | 115.822 | 63.227 |
| proof | 5.649 | 2.825 | 3.369 | 1.946 | 49.035 | 28.037 | 40.276 | 12.296 |
| ties | 3.485 | 1.698 | 3.102 | 0.803 | 26.023 | 14.619 | 20.695 | 7.535 |
| last-winner | 3.483 | 1.147 | 3.027 | 0.814 | 24.329 | 13.470 | 20.718 | 7.512 |
| wide | 10.931 | 5.644 | 7.478 | 5.174 | 101.375 | 57.754 | 80.590 | 35.443 |
| roundtrip | 6.806 | 3.839 | 4.157 | 3.414 | 58.724 | 30.411 | 44.307 | 24.860 |
| same-revision | 6.446 | 3.637 | 1.619 | 4.032 | 58.878 | 29.918 | 17.087 | 25.108 |
| gap | 6.308 | 3.183 | 5.279 | 2.872 | 61.130 | 31.666 | 45.810 | 25.031 |

The untracked fresh path works for all scenarios, including the earlier
change across expiry and the two-transaction roundtrip. At 1,024
invoices the cost to explain ranges from 24.329 ms (last winner) to
144.649 ms (overlapping-union support change). The two-query answer
controls cost 7.512 and 63.227 ms respectively on those cases.
Pre-retained DAG comparison lowers the measured comparison clock
across this matrix, but the two builds also cost time.
A no-tracker advance of an already retained old state rebuilds its
target, with the same-revision exception returning the shared roots.
The complete costs are preserved separately from comparison clocks.

### Covered and expired history

The table below compares full fresh, two pre-retained states and
advance-plus-compare costs at 1,024 invoices with tracking enabled.
The fresh and pre-retained comparisons continue to use only the two
snapshot values. Work counters are from the advance-plus-compare
explanation after its target state is prepared.

| Scenario | Representation | Fresh ms | Pre-retained ms | Advance + compare ms | Answer pair ms | Advance target | Shared roots | Basis compares | Fact probes |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| upstream | dag | 59.843 | 30.720 | 16.088 | 24.602 | incremental / covered | 1016 | 16 | 2 |
| dense | dag | 68.145 | 37.938 | 56.322 | 26.280 | build / dense | 0 | 2048 | 256 |
| swap | dag | 59.251 | 30.922 | 16.419 | 25.062 | incremental / covered | 1022 | 4 | 4 |
| membership | dag | 26.532 | 11.525 | 9.261 | 4.364 | incremental / covered | 512 | 16 | 18 |
| support | dag | 144.547 | 79.841 | 50.149 | 64.192 | incremental / covered | 1023 | 2 | 1 |
| proof | dag | 51.207 | 29.309 | 18.866 | 11.579 | incremental / covered | 1023 | 1 | 2 |
| ties | dag | 25.707 | 14.263 | 10.316 | 6.407 | incremental / covered | 1023 | 2 | 2 |
| last-winner | dag | 25.239 | 14.204 | 10.357 | 8.105 | incremental / covered | 1020 | 8 | 8 |
| wide | dag | 102.392 | 56.099 | 47.739 | 34.809 | incremental / covered | 1023 | 2048 | 2 |
| roundtrip | dag | 59.173 | 30.570 | 17.407 | 25.773 | incremental / covered | 1024 | 0 | 0 |
| same-revision | dag | 60.755 | 30.915 | 16.974 | 26.741 | incremental / same-revision | 1024 | 0 | 0 |
| gap | dag | 57.852 | 30.857 | 46.029 | 25.259 | build / coverage | 0 | 1032 | 2 |
| upstream | packed | 59.236 | 181.055 | 94.653 | 24.608 | incremental / covered | 1016 | 16 | 2 |
| wide | packed | 97.647 | 228.174 | 146.601 | 34.206 | incremental / covered | 1023 | 2048 | 2 |

Sparse covered region edits benefit from package sharing. In the
1,024-invoice upstream DAG run, the advance arm only compares
16 basis expressions instead of the 1,032 of a fresh comparison,
and it rebuilds eight root packages. It reduces the comparison
from 59.843 ms to 16.09 ms when the original retained state is
already in hand. The covered dense route chooses a full root rebuild
and saves much less. The wide move revisits one root but compares
2,048 changed basis expressions. A 33-publication gap with exact tracking
still forces a safe coverage rebuild, and the original region edit
appears correctly in its explanation.

Fact probes count only the contributors entering or leaving the
global contributor set, tested against the opposite database value.
The membership example has 18 probes to report two actual fact changes.
Even when fact probes and expression comparisons drop to zero,
the implementation still walks all endpoint contributors and
compares global support and group summaries. The roundtrip and
same-revision covered advance clocks are approximately 17 ms despite
zero net changes. The current sparse path scales with total proof
and support size as well as changed roots.

Packed proofs took longer to compare. With both packed states
prepared, upstream and wide took 181.06 and 228.17 ms,
respectively, versus 59.24 and 97.65 ms for the fresh paths. A
covered advance shares most packages, but contributor collection
still decodes both endpoints. Its packed 94.653 and 146.601 ms costs
also exceed the corresponding cold explanation. The packed format
continues to support exact proof semantics.

### Separate preparation and complete cost

Representative 1,024-invoice runs below show median component clocks in
ms. Independent medians of components can differ slightly from the
median sum for a complete call. The latter is measured as a sum per
observation. The fresh comparison must materialize its logical plan
and both complete graphs. The retained cases pay for their preparation
up front.

| Scenario | History, representation | Fresh compile / total | Pre-retained compile / old build / new build / total | Advance compile / old build / refresh / explain / total |
|---|---|---:|---:|---:|
| upstream | none, dag | 0.087 / 58.019 | 0.080 / 13.469 / 14.497 / 58.887 | 0.082 / 13.680 / 13.991 / 30.721 / 59.165 |
| upstream | tracked, dag | 0.086 / 59.930 | 0.074 / 13.413 / 13.828 / 58.058 | 0.082 / 13.755 / 0.192 / 15.916 / 30.338 |
| dense | tracked, dag | 0.088 / 68.232 | 0.090 / 14.359 / 15.172 / 66.574 | 0.087 / 15.190 / 18.831 / 37.721 / 70.788 |
| wide | tracked, dag | 0.093 / 102.493 | 0.086 / 22.968 / 21.878 / 100.900 | 0.090 / 23.273 / 6.583 / 40.099 / 70.630 |
| support | tracked, dag | 0.190 / 144.776 | 0.197 / 30.980 / 31.669 / 141.586 | 0.194 / 28.743 / 0.086 / 50.067 / 79.032 |
| gap | tracked, dag | 0.085 / 57.926 | 0.075 / 13.573 / 13.971 / 58.714 | 0.082 / 13.629 / 14.466 / 31.082 / 59.380 |
| upstream | tracked, packed | 0.086 / 59.322 | 0.080 / 28.706 / 27.233 / 235.691 | 0.081 / 27.620 / 0.289 / 93.672 / 122.385 |
| wide | tracked, packed | 0.088 / 97.733 | 0.088 / 40.498 / 41.214 / 309.939 | 0.080 / 39.096 / 11.335 / 135.650 / 185.407 |

For a new one-off comparison, the full fresh path is competitive with
building both retained states just for that comparison. The advantage
of retention comes from having prior materialized state and reusing
matching packages. In the covered upstream DAG control even charging
old-state construction gives a 30.338 ms complete advance workflow,
compared with 59.930 ms for a fresh explanation. When all regions
changed or the exact records expired, both approaches cost about
the same.

## Process footprint and larger dense control

The isolated memory series uses three fresh processes per arm and
fixture (36 processes). It samples Darwin physical footprint via
`proc_pid_rusage` about every 20 ms, with a retained plateau after
the fully materialized, verified explanation. All processes pin both
endpoint values and the independent fixture/model. Retained arms keep
the corresponding prepared states live as well as the explanation.
GC heap is measured before work, after setup and after outcome
validation. GC collection and sampling pauses are outside the clocks.
The table gives median process footprint and the observed range in MiB,
and median heap delta relative to the pre-work checkpoint. The elapsed
comparison clocks in this series include any internal runtime GC and
are separate from the primary timing series.

| Case | Arm | Retained footprint median MiB (range) | Peak footprint median MiB | Setup heap delta MiB | Final heap delta MiB | Comparison ms |
|---|---|---:|---:|---:|---:|---:|
| upstream 1024, dag | answer-only | 69.78 (69.69–69.83) | 69.78 | 0.00 | 0.98 | 44.31 |
| upstream 1024, dag | fresh | 87.02 (86.97–87.06) | 87.02 | -0.00 | 2.72 | 80.93 |
| upstream 1024, dag | retained | 87.13 (87.06–87.17) | 87.13 | 11.09 | 13.23 | 56.43 |
| upstream 1024, dag | advance | 86.14 (86.03–86.53) | 86.14 | 5.43 | 6.25 | 36.41 |
| dense 4096, dag | answer-only | 170.56 (170.52–187.58) | 170.56 | 0.00 | 6.87 | 158.17 |
| dense 4096, dag | fresh | 276.22 (257.69–278.08) | 276.24 | -0.01 | 51.33 | 411.96 |
| dense 4096, dag | retained | 277.16 (276.42–291.72) | 277.16 | 42.91 | 60.77 | 232.46 |
| dense 4096, dag | advance | 275.98 (256.42–276.02) | 275.98 | 25.19 | 60.08 | 307.54 |
| wide 1024, packed | answer-only | 104.00 (87.88–104.27) | 104.00 | 0.00 | 1.79 | 55.62 |
| wide 1024, packed | fresh | 104.97 (104.95–121.23) | 104.97 | -0.01 | 10.91 | 124.68 |
| wide 1024, packed | retained | 140.45 (140.30–140.70) | 140.45 | 11.41 | 27.12 | 246.95 |
| wide 1024, packed | advance | 139.05 (122.84–141.03) | 139.05 | 7.58 | 21.00 | 175.58 |

The dense 4,096-invoice control with 512 region retractions and 512
additions needs a complete explanation of 4,096 changed roots and
8,192 changed root/basis entries. Its fresh materialized explanation
has a median process footprint of 276.22 MiB versus 170.56 MiB for the
answer pair. Retaining both endpoint states adds live support/index and
proof packages. The isolated DAG covered upstream advance has a lower
final GC heap delta than retaining two separately built states
(6.25 vs 13.23 MiB), but their process footprint medians nearly overlap.

Packed wide retention also shows increased physical footprint during the
comparison. The sampled process footprint includes decoded graphs,
retained states, allocator state, both DB snapshots and the independent
reference data. A compressed package's encoded size is a separate
measure from the cost of decoding it to explain a change. The small
negative fresh setup deltas reflect GC checkpoint variation around
plan compilation. These process-level costs quantify a bounded
workload, with allocator variation and without isolated per-proof
allocation or long-run memory estimates.

## Reproduction and evidence

Measurements use Jank at `-O 3` on macOS, Apple M4 Pro with 24 GB RAM.
The scored build reused 107 unchanged M58 engine objects. The build
record checks M58's original full source manifest, the final M59
manifest, and fingerprints the executable and objects. The fixture is
generated deterministically from the linked source and needs no
external corpus. Its independent model is deliberately simple enough
to check complete proofs.

Build from final M59 source in an empty scratch destination, using the
DLMDB build provided by the repository (see
[M58 reproduction](../M58/README.md#reproduction-and-archived-evidence)).
The memory sampler is Darwin-specific. The following clean build and
measurements require no cached objects.

```sh
scratch=target/jank/m59/reproduce
tools=benchmarks/provenance/M59/tools
mkdir -p "$scratch/source"
cp -R src "$scratch/source/"
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" m59-bench
python3 -B "$tools/score.py" "$scratch/build/m59-bench" "$scratch/timings"
python3 -B "$tools/memory_score.py" "$scratch/build/m59-bench" "$scratch/memory"
```

[pack.py](tools/pack.py) additionally verifies the measured machine's
original M58 source snapshot and seed manifest when creating its
evidence. Raw samples include the expected counts, route and work
counters, individual clocks and successful process markers. Full
proof objects are checked in the driver against the independent model.

- [All 624 primary arm samples](evidence/timings.json.gz) and [median clocks](evidence/timings-medians.json.gz)
- [Isolated physical and heap measurements](evidence/memory.json.gz)
- [Raw process logs and footprint samples](evidence/raw.tar.gz)
- [Build](evidence/build.json), [M58 source](evidence/source-m58.sha256), [M59 source](evidence/source-m59.sha256), [tool fingerprints](evidence/tools.sha256), [objects](evidence/objects.json) and [seed record](evidence/cache-seed.json)

M59 establishes correct net explanations without exact history and
a useful covered DAG reuse opportunity. Its implementation still
scans global contributors, support and groups during explanation,
and packed comparisons are costly for this workload. Measurements
cover the endpoint explanation feature in this generated corpus.
