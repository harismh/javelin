# M52 positive query maintenance

For a query with 1,024 post roots and overlapping tag and owner-category
witnesses, the median fresh query spends **35.767 ms** per sparse publication.
The maintained result spends **0.244 ms**, or **0.648 ms** when the change
revisits eight or nine roots. The other three query shapes also benefit from
sparse updates on this fixture. Rechecking all 1,024 roots is more expensive
than a fresh query for every shape. A 33-revision gap takes the build path.
All 7,368 scored correctness and route checks pass.

## Matched fixture and reference

The [driver](tools/maintenance_bench.jank) constructs an ordinary local in-memory
row database at 128 and 1,024 posts, with one owner per eight posts. Four owner
categories repeat across the owners. Each post starts with a tag matching its
owner's category and a common `"shared"` tag. Every post initially has two
projected rows in the union, one of which has two supporting derivations.

| Query | Output | Initial basis keys at 1,024 posts | Initial support weight |
|---|---|---:|---:|
| Union | Post and label, from the tag or owner's category | 2,048 | 3,072 |
| Join | Post and owner's category | 1,024 | 1,024 |
| Count | Scalar count of distinct category labels | 4 | 1,024 |
| Count with `:with ?p` | Scalar count over label and post combinations | 1,024 | 1,024 |

The independent oracle applies the known transaction forms to a separate entity
map and enumerates the support of each projected row or aggregate-basis key.
It does not read the database to derive those expectations. The native driver
checks three query results (fresh `d/q`, `d/execute-prepared` on the new database
value, and the maintained result) and the complete positive support map against
that oracle at every scored publication. The ordinary prepared and fresh paths
use the same final engine as the maintenance implementation, preserving the
normal query algorithms and answer contracts.

Each process begins with a fresh connection, runs one ordinary query, prepares
and executes the ordinary operation, acquires an exact-change tracking lease
and builds the maintained state. Then six cycles each exercise nine sparse
publication types in this order.

1. Toggle the category-matching post tag while another witness still supports
   the same union row.
2. Change one owner's category.
3. Move a post to another owner and change that new owner's category in the
   same transaction.
4. Retract the post's owner reference.
5. Restore the owner reference.
6. Repeat an existing owner fact.
7. Add and retract a temporary tag in one transaction.
8. Change an unrelated noise attribute.
9. Change the owner's category, then skip three committed unrelated edits
   before advancing to the newest snapshot.

The resulting 54 sparse publications include all three of the zero-root,
point-edit and shared-owner fan-out cases. Each category or gap-four edit
revisits eight roots, while the simultaneous move revisits nine. The ordinary
and maintained execution order rotates per publication. All comparisons use
identical snapshots and validation is outside the query clocks. The sparse trace
also excludes the subsequent dense density sweep and 33-revision overflow
control. Each shape and size is scored in three independent processes with
alternating process order, for 162 sparse observations per shape and size.

After restoring all owner links, the density sweep changes the categories of
increasing numbers of owners in one commit. It is measured at exactly 16, 32,
64 and 128 affected roots for the 128-post fixture, and additionally at 256 and
1,024 for the larger fixture. The overflow control makes one visible category
edit before 32 subsequent unrelated committed edits. It exceeds the 32-revision
history bound, forces a full maintained-state build and validates that result.
The first immutable maintained result and the first prepared database are
checked again at the end. The driver releases the tracking lease on completion.

The [build record](evidence/build.json) identifies the final source and native
binary. The compared paths use Jank `-O 3` on an Apple M4 Pro with 14 cores and
24 GB of memory, on macOS 27.0.1. The build reuses 101 verified identical,
unaffected native objects and compiles the changed maintenance module and
benchmark driver. No other engine source differs from the measured M51 build.

## Initial construction and sparse updates

Startup measurements use the fixed order described above. The direct first
query includes any ordinary first-use planner work. Prepare is application-level
`d/prepare-q`, and the initial maintained build materializes every root's
support and the total basis support. Each displayed number is a median from
three processes.

| Posts | Query | First direct ms | Prepare ms | First prepared execution ms | Maintained build ms |
|---:|---|---:|---:|---:|---:|
| 128 | Union | 4.851 | 0.094 | 5.181 | 5.939 |
| 128 | Join | 0.767 | 0.035 | 0.592 | 0.939 |
| 128 | Count | 0.720 | 0.036 | 0.529 | 0.916 |
| 128 | Count with `:with` | 0.741 | 0.028 | 0.595 | 0.909 |
| 1,024 | Union | 39.001 | 0.093 | 39.413 | 51.057 |
| 1,024 | Join | 7.180 | 0.058 | 6.574 | 8.862 |
| 1,024 | Count | 3.458 | 0.037 | 4.844 | 8.150 |
| 1,024 | Count with `:with` | 6.275 | 0.051 | 6.010 | 8.182 |

The following medians use the sparse trace alone. The fresh, prepared and
maintained clocks are labeled F, P and M. The single-root columns cover actual
edits, and the fan-out column has 54 observations for each query and size. This
separates the benefit of skipping irrelevant and net-zero edits from the benefit
of rechecking relevant roots. For the non-union shapes, tag changes are among
the zero-root observations. They are the extra single-root observations in the
union.

| Posts | Query | All sparse F / P / M, ms | Zero-root M, ms | One-root F / P / M, ms | 8–9-root F / P / M, ms |
|---:|---|---:|---:|---:|---:|
| 128 | Union | 5.093 / 5.136 / 0.222 | 0.010 | 5.080 / 5.067 / 0.222 | 5.138 / 5.104 / 0.587 |
| 128 | Join | 0.647 / 0.644 / 0.070 | 0.006 | 0.636 / 0.637 / 0.075 | 0.654 / 0.647 / 0.229 |
| 128 | Count | 0.515 / 0.501 / 0.068 | 0.006 | 0.516 / 0.503 / 0.072 | 0.513 / 0.507 / 0.222 |
| 128 | Count with `:with` | 0.656 / 0.652 / 0.071 | 0.006 | 0.634 / 0.666 / 0.079 | 0.664 / 0.658 / 0.232 |
| 1,024 | Union | 35.767 / 36.487 / 0.244 | 0.015 | 35.577 / 36.297 / 0.244 | 35.834 / 36.647 / 0.648 |
| 1,024 | Join | 6.596 / 6.633 / 0.116 | 0.013 | 6.589 / 6.555 / 0.127 | 6.588 / 6.689 / 0.289 |
| 1,024 | Count | 5.095 / 5.088 / 0.107 | 0.011 | 5.099 / 5.119 / 0.122 | 5.125 / 5.060 / 0.262 |
| 1,024 | Count with `:with` | 6.729 / 6.681 / 0.117 | 0.013 | 6.774 / 6.604 / 0.126 | 6.640 / 6.715 / 0.280 |

The cumulative timings below add each path's own startup to its 54 sparse
clocks. For the prepared path this includes prepare and its first execution.
The amortization crossover is the number of publications after which maintained
execution stays ahead for the remainder of this particular sparse trace. The
summary reports the median of that crossover across the three processes. It
measures computation of a result after each publication and excludes commit
and independent reference computation time.

| Posts | Query | Cumulative F / P / M, ms | Crossover vs F / P, publications |
|---:|---|---:|---:|
| 128 | Union | 280.270 / 282.701 / 25.266 | 1 / 1 |
| 128 | Join | 52.705 / 48.895 / 8.119 | 1 / 4 |
| 128 | Count | 40.324 / 40.478 / 6.525 | 1 / 1 |
| 128 | Count with `:with` | 50.874 / 53.195 / 9.066 | 1 / 1 |
| 1,024 | Union | 2,019.477 / 2,070.294 / 70.015 | 1 / 1 |
| 1,024 | Join | 360.965 / 366.531 / 16.621 | 1 / 1 |
| 1,024 | Count | 263.642 / 262.443 / 16.277 | 2 / 1 |
| 1,024 | Count with `:with` | 369.677 / 369.324 / 17.523 | 1 / 1 |

## Density crossover and rebuild control

These are separate controls after the sparse trace. Each density has three
observations. Cells contain the maintained, fresh and prepared query medians
in that order, in milliseconds. The affected-root count is verified rather
than inferred from the number of changed owner facts.

### 128 posts (M / F / P, ms)

| Query | 16 roots | 32 roots | 64 roots | 128 roots |
|---|---:|---:|---:|---:|
| Union | 0.920 / 5.125 / 5.120 | 2.704 / 4.905 / 5.121 | 4.862 / 5.372 / 5.389 | 9.694 / 6.132 / 6.018 |
| Join | 0.395 / 0.673 / 0.666 | 2.185 / 0.617 / 0.713 | 1.265 / 0.710 / 1.939 | 3.715 / 0.672 / 0.680 |
| Count | 0.342 / 0.518 / 0.479 | 0.694 / 0.662 / 0.510 | 1.220 / 0.535 / 0.522 | 2.399 / 0.528 / 0.496 |
| Count with `:with` | 0.352 / 0.602 / 0.614 | 0.638 / 0.649 / 0.685 | 1.271 / 2.116 / 0.608 | 4.009 / 0.636 / 0.644 |

### 1,024 posts (M / F / P, ms)

| Query | 16 roots | 32 roots | 64 roots | 128 roots | 256 roots | 1,024 roots |
|---|---:|---:|---:|---:|---:|---:|
| Union | 1.037 / 36.901 / 36.877 | 1.966 / 34.969 / 35.774 | 6.026 / 35.727 / 35.623 | 6.138 / 35.662 / 39.858 | 15.223 / 39.091 / 36.989 | 67.961 / 47.638 / 48.336 |
| Join | 0.444 / 6.396 / 6.509 | 0.714 / 6.388 / 6.242 | 1.263 / 6.329 / 6.508 | 2.635 / 6.507 / 6.272 | 6.677 / 6.499 / 6.190 | 27.410 / 6.715 / 7.132 |
| Count | 0.404 / 5.335 / 5.306 | 0.654 / 3.553 / 5.544 | 2.859 / 3.409 / 5.025 | 3.818 / 5.102 / 3.473 | 4.719 / 5.116 / 5.495 | 24.940 / 3.384 / 5.320 |
| Count with `:with` | 0.449 / 6.686 / 6.996 | 0.713 / 6.479 / 6.361 | 1.304 / 6.841 / 7.034 | 3.960 / 6.605 / 6.319 | 6.239 / 6.123 / 6.515 | 25.876 / 6.564 / 6.687 |

By the observed fresh-query medians, the crossover between cheaper incremental
work and cheaper full query execution is bracketed by 64–128 changed roots for
the 128-post union, 16–32 for its join and count, and 64–128 for its count with
`:with`. At 1,024 posts the brackets are 256–1,024 for union and count, and
128–256 for join and count with `:with`. Some prepared and direct observations
are noisy and nonmonotonic at intermediate densities. For example, the
128-post count with `:with` crosses its prepared path between 32 and 64 roots.
These are empirical brackets at sampled densities, rather than universal or
exact thresholds.

The separate overflow control advances past retained exact-change coverage.
It runs a full maintained-state build, including reconstructing the by-root
and total support maps. Every overflow observation takes this route and agrees
with the independent oracle.

| Posts | Query | Fresh ms | Prepared ms | Overflow rebuild ms |
|---:|---|---:|---:|---:|
| 128 | Union | 7.018 | 5.954 | 6.543 |
| 128 | Join | 0.615 | 0.679 | 0.969 |
| 128 | Count | 0.527 | 0.547 | 0.890 |
| 128 | Count with `:with` | 0.655 | 0.708 | 2.388 |
| 1,024 | Union | 48.012 | 47.419 | 51.681 |
| 1,024 | Join | 6.523 | 6.442 | 9.095 |
| 1,024 | Count | 5.315 | 5.442 | 8.759 |
| 1,024 | Count with `:with` | 6.577 | 6.571 | 9.153 |

The first experimental maintenance implementation ran a root-specific query
for each affected root. Its [retained exploratory measurements](evidence/unbatched-results.json.gz)
passed the correctness checks but showed avoidable repeat query work. The final
implementation evaluates a collection of multiple roots together per branch.
The earlier density trace contained only the quarter and all-owner control,
so the intervening category history differs from the expanded final trace.
These observations show the magnitude of the dense-update cost before batching.

| Query, 1,024 posts | Unbatched 256 roots, ms | Batched 256 roots, ms | Unbatched 1,024 roots, ms | Batched 1,024 roots, ms |
|---|---:|---:|---:|---:|
| Union | 48.091 | 15.223 | 200.085 | 67.961 |
| Join | 22.356 | 6.677 | 83.857 | 27.410 |
| Count | 21.020 | 4.719 | 86.617 | 24.940 |
| Count with `:with` | 20.010 | 6.239 | 84.414 | 25.876 |

## Retained state and limits

The initial maintained state holds one support map per contributing root plus
the total support map. For the 1,024-root union, there are 1,024 root maps,
2,048 total basis keys and weight 3,072. For the count without `:with`, there are
still 1,024 root maps, even though only four total basis keys are needed. This
is the retained state that supports first/last-derivation decisions and distinct
aggregation. The by-root maps for join and count with `:with` each contribute
one basis key per root. These logical counts are recorded at every publication.

The driver collects the Boehm heap estimate (heap size minus free bytes) after
an explicit collection before and after the initial maintained build. The
median measured changes at 1,024 posts are −632, 20, 1,164 and 1,064 KiB for
union, join, count and count with `:with`, respectively. The variation includes
temporary query allocations and conservative GC occupancy, making the negative
value unsuitable as an estimate of retained state bytes. At the end of the
trace, while holding both the initial and final maintained states and their
immutable source snapshots, the corresponding median changes relative to the
same before-build measurement are 256, 436, 1,552 and 1,552 KiB. The support-map
counts give a more direct measure of what the maintained result retains.

This experiment implements positive connected queries over a local row
snapshot. It tests overlapping derivations, simultaneous join edits, distinct
count with and without `:with`, repeated and net-zero changes, unrelated edits,
coverage loss and retained state. It measures synchronous explicit advancement
and does not include a subscription worker, concurrent delivery or a policy
handle. M51 supplies the separate committed-history and live authorization
benchmarks. The previous Javelin ordinary query path is available in the same
build. Datalevin does not expose an equivalent maintained-support result in this
experiment. The fixed fan-out, modest fixture size, single-thread writer,
cache order and tested query shapes limit generalization of the speedups and
density brackets.

## Reproduction

This driver expects incremental execution for every covered edit.
Use the original M52 engine from `f257d159` to reproduce these timings.
The [adaptive selection study](../adaptive/README.md) compares both
ways of producing the next maintained state on the newer engine.

The [complete observations](evidence/results.json.gz) include the individual
latencies, memory estimates, affected-root counts, routes, and validation
counts. The [raw native transcripts](evidence/final-raw.tar.gz) preserve all 24
scored processes. The [source manifest](evidence/source.sha256), [object
manifest](evidence/objects.json) and [build record](evidence/build.json) identify
the measured implementation. Run from the checkout root after building the
local DLMDB library according to the [Javelin build guide](../../../examples/jank/README.md#build-and-run).

```sh
scratch=$(mktemp -d)
mkdir -p "$scratch/source"
git archive f257d159 src | tar -x -C "$scratch/source"
tools=benchmarks/query-maintenance/M52/tools
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build"
python3 -B "$tools/score.py" "$scratch/build/maintenance-bench" "$scratch/results" \
  --sizes 128 1024 --rounds 3 --cycles 6
```

The native executable creates all data in memory from the deterministic fixture,
so no downloaded data or previous benchmark database is required.
