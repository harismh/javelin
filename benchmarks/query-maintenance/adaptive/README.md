# Adaptive positive-query maintenance

When a change to the owners affected all 1,024 posts, Javelin rebuilt
the join in **9.844 ms**. Updating it incrementally took **27.689 ms**.
A change to a single post still uses incremental maintenance.

Across the complete mix of edits to 1,024 posts, automatic selection
saved 28.0% for the join and 31.4% for the count. The union was more
sensitive to the cutoff. It ran 4.8% slower than forced incremental
maintenance with 128 posts and 0.9% slower when one owner held half of
640 posts. All 34,716 correctness checks passed.

## Matched strategy controls

The [M52 study](../M52/README.md) measures incremental advances against fresh
and prepared answers. The present study adds a full maintained-state rebuild
as the cost comparator. A rebuild reconstructs the by-root and total positive
support maps required by future maintenance. Ordinary fresh and prepared
query answers have a different state contract and remain useful read baselines.

The [native driver](tools/adaptive_bench.jank) reuses M52's independently
modeled data and four query forms. After each publication, all five
executions read the same immutable database revision.

- Adaptive maintenance (`:auto`).
- Forced incremental maintenance on covered histories (`:incremental`).
- Forced maintained-state rebuild on covered histories (`:rebuild`).
- Fresh ordinary `d/q`.
- Ordinary prepared query execution against the new database.

The three maintained states are initialized independently on the same source,
using their corresponding strategy. All strategies use the same frozen
implementation and its coverage/lineage safety gates. Every advance is timed
from entry to the complete returned state, including history lookup, route
selection, bounded discovery and the selected execution work. Data edits,
independent reference computation, checks and diagnostic printing are outside
all five execution clocks. All clocks are from one native process with five
arms rotated cyclically per step and an additional offset by process round.

The primary fixture has 128 or 1,024 posts, one owner per eight posts and four
repeated category labels. Each post has one category-matching tag and a shared
tag. The held-out 640-post datasets use either that balanced layout or a
skewed layout with a single owner linked to 320 posts and 40 further owners
linked to eight posts each. The cost rule was fixed before scoring the
640-post fixtures. The schema, union, join and distinct count with and without
`:with` are those of M52. The two union derivations have independently modeled
weights, and the scalar counts aggregate over the appropriate distinct basis.

The trace has four cycles of the M52 nine-step sparse sequence, split before
and after a density sweep. The cycles exercise support-only tag toggles,
category edits, simultaneous owner/category edits, owner removal/restoration,
repeated facts, net-zero changes in one commit, unrelated edits and a
four-commit covered gap. The balanced sweep changes successive groups of
owners from 16 affected roots up to the whole post population, including new
intermediate densities since M52. The skew sweep includes low-fan-out owners,
the single hot owner and increasingly dense combinations. After each density
publication a one-post owner removal and restoration immediately exercise
sparse recovery. Two extra equally large transaction controls change noise or
add a tag to every post. Finally a 32-revision gap, a 33-revision gap, a
one-root removal/restoration and a same-revision probe exercise the coverage
boundary and state reuse. Both gaps contain one earlier relevant category edit
followed by unrelated commits and each affects exactly eight roots.

For every publication the independent entity model checks five answer values,
three total support maps and three complete by-root support maps. The driver
and scorer independently check the affected-root cardinality, route reasons,
coverage boundary and all-root selection. The initial three states stay pinned.
The state immediately before and after the first dense and coverage rebuilds
also stays pinned, and each retained support map and result is checked after
all later advances. The ordinary prepared read on the original database is
checked again. All 40 scored processes complete, including these retained
values. The primary 24 processes pass 20,196 counted checks and the held-out
16 pass another 14,520. The driver also checks the selected routes.
Across 3,036 steps the selector chose 2,748 sparse advances, 208 cost-driven builds,
40 coverage builds and 40 same-revision reuses. The 184 cost builds in the
density and tag controls are followed by 368 successful one-root incremental
advances. All 40 coverage builds also recover via two one-root advances.

The driver reverses process order on alternate rounds. There are three
rounds per primary combination and two per held-out combination. Each primary 128-post
process has 69 publications and each primary 1,024-post process has 78. The
held-out balanced and skew processes have 78 and 81 respectively.

## Mixed trace costs

The table reports the median of per-process sums of all advance or execution
clocks, in milliseconds. Startup and commits are separate. The paired change
is the median per-process ratio of auto to forced incremental, minus one.
It need not equal the ratio of the displayed time medians. The full trace
includes both covered and overflow publications and the same-revision probe.

| Posts / layout | Query | Auto ms | Incremental ms | Rebuild ms | Fresh ms | Prepared ms | Paired auto change |
|---|---|---:|---:|---:|---:|---:|---:|
| 128 balanced | Union | 58.407 | 56.798 | 400.878 | 369.089 | 365.464 | +4.8% |
| 128 balanced | Join | 15.186 | 18.675 | 68.706 | 55.808 | 55.467 | −22.7% |
| 128 balanced | Count | 13.461 | 19.665 | 75.771 | 46.796 | 40.378 | −31.5% |
| 128 balanced | Count with `:with` | 14.957 | 16.334 | 69.941 | 55.948 | 54.674 | −15.5% |
| 1,024 balanced | Union | 398.262 | 423.674 | 3,994.437 | 3,631.329 | 3,634.057 | −4.8% |
| 1,024 balanced | Join | 86.691 | 120.240 | 656.462 | 474.393 | 466.593 | −28.0% |
| 1,024 balanced | Count | 73.444 | 105.280 | 630.156 | 378.959 | 367.189 | −31.4% |
| 1,024 balanced | Count with `:with` | 80.961 | 114.103 | 655.274 | 507.687 | 492.721 | −29.0% |
| 640 balanced | Union | 252.975 | 273.003 | 2,455.494 | 2,223.619 | 2,248.073 | −7.4% |
| 640 balanced | Join | 57.914 | 70.617 | 406.041 | 296.224 | 298.291 | −18.0% |
| 640 balanced | Count | 51.861 | 75.439 | 375.180 | 233.245 | 221.295 | −31.2% |
| 640 balanced | Count with `:with` | 55.407 | 69.436 | 387.433 | 293.944 | 293.690 | −20.0% |
| 640 skew | Union | 376.514 | 373.332 | 2,650.508 | 2,263.680 | 2,272.795 | +0.9% |
| 640 skew | Join | 76.404 | 109.171 | 397.947 | 282.572 | 288.135 | −30.0% |
| 640 skew | Count | 75.314 | 109.031 | 375.204 | 215.317 | 206.496 | −30.9% |
| 640 skew | Count with `:with` | 72.239 | 108.225 | 382.951 | 286.958 | 270.719 | −33.2% |

Adaptive wins on 14 of the 16 fixture/query combinations by this measure.
Rebuilding unconditionally is particularly expensive on this deliberately
mixed trace. Fresh answer-only evaluation stays substantially cheaper than
maintained-state rebuilding for the one-branch queries, especially count, but
would require the query to run again at every publication. These totals assume
one requested query result per publication. They exclude startup. At 1,024
posts median adaptive/forced-incremental/rebuild initial state construction was
45.504/41.723/45.882 ms for union, 8.536/8.558/8.116 ms for join,
7.754/7.274/7.553 ms for count, and 7.987/8.095/7.703 ms for count with `:with`.
The initial state is a full build for each strategy.

## Sparse overhead and order effects

These are pooled medians over the 128- and 1,024-post primary processes for
actual one-root edits and the eight-to-nine-root category and simultaneous
cases (including the four-commit gap). One-root edits include the interleaved
removal/restoration controls. In the table, each cell gives the time in ms for
auto, forced incremental, forced rebuild, fresh and prepared in that order.

| Posts | Query | One root (A / I / R / F / P) | 8–9 roots (A / I / R / F / P) |
|---:|---|---|---|
| 128 | Union | .175 / .142 / 5.447 / 4.864 / 4.809 | .570 / .515 / 6.614 / 5.673 / 5.604 |
| 128 | Join | .070 / .060 / .821 / .598 / .595 | .196 / .183 / .816 / .582 / .571 |
| 128 | Count | .066 / .059 / .790 / .465 / .462 | .193 / .187 / .781 / .469 / .459 |
| 128 | Count with `:with` | .066 / .059 / .774 / .594 / .582 | .195 / .183 / .779 / .587 / .574 |
| 1,024 | Union | .214 / .156 / 47.313 / 40.423 / 39.965 | .648 / .585 / 54.504 / 48.634 / 49.254 |
| 1,024 | Join | .111 / .069 / 8.710 / 6.327 / 6.543 | .268 / .218 / 8.653 / 6.127 / 5.577 |
| 1,024 | Count | .104 / .066 / 8.319 / 5.240 / 4.912 | .250 / .210 / 8.466 / 5.109 / 5.010 |
| 1,024 | Count with `:with` | .112 / .069 / 8.634 / 6.665 / 6.561 | .260 / .209 / 8.947 / 6.809 / 6.776 |

Across the four nine-publication small-edit cycles alone (108 observations),
the 1,024-post union has median auto and forced incremental clocks of .228 and
.161 ms. Every one of these publications has at most nine affected roots.
The median paired one-root difference (auto minus forced incremental) is
positive, between 7.5 and 65 microseconds. This comparison should be read with
the ordering caveat. The cyclic order places incremental immediately after auto
in four of five rotations. The remaining rotation runs incremental first and
auto last. Both paths interact with the same query caches, so the first path
may pay work that the next path reuses. The following reconstruction from the
recorded step/round index measures the paired difference separately by order
and compares the two paths' independent medians when they occupy the same
first chronological position. The last column uses the median of the five
same-position median differences. Positive values mean auto appears slower.

| Posts | Query | All paired Δ µs | Auto before I Δ µs | I before auto Δ µs | Both first Δ µs | Median same-position Δ µs |
|---:|---|---:|---:|---:|---:|---:|
| 128 | Union | 36.0 | 40.0 | 3.0 | 7.5 | 41.5 |
| 128 | Join | 8.5 | 10.0 | −9.0 | 1.0 | 9.0 |
| 128 | Count | 7.5 | 9.0 | −6.0 | 0.0 | 6.0 |
| 128 | Count with `:with` | 9.0 | 11.0 | −11.0 | −6.0 | 3.5 |
| 1,024 | Union | 65.0 | 73.0 | 4.0 | 16.0 | 63.0 |
| 1,024 | Join | 42.0 | 45.0 | 6.0 | 2.0 | 44.0 |
| 1,024 | Count | 35.0 | 38.0 | −5.0 | 0.0 | 36.5 |
| 1,024 | Count with `:with` | 42.0 | 48.0 | 3.0 | 4.0 | 41.0 |

Comparing the same chronological position uses different publications from the
same query/size group. It also leaves different predecessor arms for positions
after first. Thus these data quantify the observed cost on sparse edits but do
not isolate the intrinsic cost of the adaptive decision from query caching and
GC/ordering variation. The previously scored M52 1,024-root one-root advance
medians were .244, .127, .122 and .126 ms for union, join, count and count with
`:with`. Changes in measurement order, implementation and the amount of
retained state prevent a direct comparison with that earlier study.

## Density decisions and discovery

The adaptive implementation counts contributing roots from its retained state.
It allows rechecks up to three quarters of that count for the union
and one third for the single-branch shapes. It tests coverage first. The
rule compares incremental maintenance to a maintained-state build and does not
use fresh-query latency. Bounded discovery scans only relevant dependency paths
and stops when its root limit would be exceeded. `:discovery` is the number of
examined changed facts, reverse-posting entries and set-union work units. An
oversized posting can be refused from its count alone. The counters estimate
work. The reported elapsed times include all discovery work.

Observed crossover brackets below compare the medians of the two forced
maintenance strategies at successive owner-density controls. The adaptive
cutoff is inclusive, so exactly the inferred limit still rechecks. There are
three observations per primary density and two per held-out density. This
provides coarse measured brackets, especially where the timings are close or
nonmonotonic.

| Balanced posts | Query | Adaptive root limit | First observed I→R crossover bracket |
|---:|---|---:|---:|
| 128 | Union | 96 | 80–96 |
| 128 | Join | 42 | 48–64 |
| 128 | Count | 42 | 48–64 |
| 128 | Count with `:with` | 42 | 48–64 |
| 1,024 | Union | 768 | 640–768 |
| 1,024 | Join | 341 | 336–408 |
| 1,024 | Count | 341 | 336–408 |
| 1,024 | Count with `:with` | 341 | 336–408 |
| 640 held-out | Union | 480 | 480–640 |
| 640 held-out | Join | 213 | 208–256 |
| 640 held-out | Count | 213 | 208–256 |
| 640 held-out | Count with `:with` | 213 | 208–256 |

All-root changes choose a dense rebuild, and every group has a lower median
auto latency than forced incremental for this control. The primary medians
below show the five timed paths and discovery counter directly. They isolate
the densest owner change from the preceding mixed trace.

| Posts | Query | Auto ms | Incremental ms | Rebuild ms | Fresh ms | Prepared ms | Auto / I work |
|---:|---|---:|---:|---:|---:|---:|---:|
| 128 | Union | 5.454 | 6.904 | 5.526 | 5.328 | 5.049 | 409 / 544 |
| 128 | Join | 2.143 | 3.275 | 0.804 | 0.580 | 0.640 | 178 / 544 |
| 128 | Count | 0.818 | 3.361 | 0.814 | 0.486 | 0.475 | 178 / 544 |
| 128 | Count with `:with` | 0.854 | 2.118 | 2.057 | 0.609 | 0.586 | 178 / 544 |
| 1,024 | Union | 47.571 | 65.545 | 49.145 | 48.492 | 42.824 | 3,217 / 4,352 |
| 1,024 | Join | 9.844 | 27.689 | 9.774 | 5.070 | 7.151 | 1,404 / 4,352 |
| 1,024 | Count | 8.963 | 22.373 | 8.243 | 5.809 | 3.579 | 1,404 / 4,352 |
| 1,024 | Count with `:with` | 9.082 | 24.742 | 9.055 | 7.511 | 4.866 | 1,404 / 4,352 |

For the 1,024-root join, bounded discovery costs only 1,404 work units before
dispatching the rebuild, versus 4,352 in the complete incremental discovery.
The measured auto and forced rebuild medians differ by .070 ms in that case.
For count the difference is .720 ms, while the union auto median is slightly
below the forced rebuild median. Timing variability can obscure small
differences in the cost of discovery.

### Held-out fan-out

The 640-root skew fixture has the same total root count for either a single
hot-owner update or a category change to forty small owners. Both affect 320
roots. In the single-branch cases the hot-owner posting is larger than the
cost limit, so auto can reject it after **two discovery work units**. Forced
incremental enumerates and merges the old and new postings, costing 1,282 work
units. The equivalent small-owner edit hits the same route decision after 881
units, versus 1,360 with full discovery. Union allows 480 roots before fallback
and rechecks both 320-root controls.

| Query | 320 roots via one owner, A / I / R ms | 320 roots via forty owners, A / I / R ms | Hot A / I work | Small A / I work |
|---|---|---|---:|---:|
| Union | 18.614 / 19.509 / 31.755 | 20.082 / 19.861 / 30.296 | 1,282 / 1,282 | 1,360 / 1,360 |
| Join | 5.671 / 5.724 / 5.722 | 5.072 / 7.537 / 4.088 | 2 / 1,282 | 881 / 1,360 |
| Count | 5.114 / 7.088 / 5.249 | 5.377 / 7.082 / 5.263 | 2 / 1,282 | 881 / 1,360 |
| Count with `:with` | 3.688 / 7.111 / 4.668 | 5.064 / 7.443 / 3.833 | 2 / 1,282 | 881 / 1,360 |

All-root changes at 640 posts also save work and time with automatic dispatch.
On balanced layouts, union auto/forced incremental/forced rebuild is
29.788/41.498/29.959 ms. For join it is 5.207/14.341/5.336 ms, for count
5.612/15.672/4.684 ms and for count with `:with` 4.891/13.511/4.910 ms.
The skew timings for those shapes are 32.467/39.633/29.836,
3.932/13.220/5.586, 4.499/14.212/5.367 and 4.846/14.193/4.968 ms,
respectively. The skew discovery counters for an all-owner edit are
1,955/2,642 for union and 565/2,642 for the other shapes. Both layouts use
the same thresholds.

### Unrelated changes and coverage

An unrelated bulk noise edit touches all 1,024 entities but affected-root
discovery returns zero. Auto remains incremental for every shape. Times at
1,024 posts for union, join, count and count with `:with`, respectively, are
.250, .258, .222 and .326 ms, against forced incremental .174, .183, .142
and .143 ms. The full maintained-state rebuild costs 46.498, 9.578, 8.171 and
8.816 ms. The unrelated change still scans its exact history facts. A bulk tag
edit affects every root of the union (68.237 ms auto vs 83.641 ms forced
incremental and 71.289 ms forced rebuild), while all three other shapes have
zero affected roots and remain sparse. The skew held-out single-branch bulk
controls contain individual auto timing spikes, despite equivalent zero-root
routes and identical discovery counts. The raw data retain these observations.

All 40 gap-32 publications remain covered and sparse with eight affected roots.
Gap 33 instead triggers a coverage build for every strategy, irrespective of
the cost model. The table gives median times for 1,024 posts.

| Query | Gap 32 A / I / R, ms | Gap 33 A / I / R, ms |
|---|---|---|
| Union | .707 / .610 / 64.616 | 66.000 / 62.591 / 64.836 |
| Join | .304 / .228 / 9.455 | 6.991 / 9.500 / 8.989 |
| Count | .278 / .210 / 8.176 | 8.579 / 8.525 / 8.489 |
| Count with `:with` | .288 / .230 / 8.964 | 8.951 / 9.274 / 9.552 |

The held-out and primary states recover incrementally after every coverage
rebuild, and every explicit same-revision advance has the same-revision reason
and zero rechecked roots. These are safety transitions, distinct from choosing
a full rebuild for cost while exact history remains available.

### Misses and limits

Seven of 168 density/query/layout groups select a different route from the
faster forced-path median. These are comparisons of two or three observations
at the same density, so timing variation can also change the apparent winner.
The two clearest late switches are the union at 96 of 128 touched roots
(5.845 ms auto and 5.619 ms incremental, versus 4.098 ms rebuild), and at
768 of 1,024 roots (47.758 ms auto and 47.523 ms incremental, versus 44.969 ms
rebuild). Both are exactly at the inclusive 75% root limit. At 48 of 128 roots,
the three single-branch shapes choose rebuild slightly before their first
measured forced-path crossover. Join and count's two controls are within ten
microseconds of each other there. Count with `:with` also has a nonmonotonic
80-root control, where the forced rebuild median is higher but the actual auto
rebuild median is below the forced incremental median. The held-out skew union
at 512 roots has a near-tie between the forced strategies, with the automatic
time lower than both. The measured boundaries are approximate.

The measured 128-post and skew-union total-time regressions are retained in the
main table. They include sparse dispatch overhead, the near-boundary decisions
and ordinary timing variation. The other 14 combinations improve in this trace.
These results are for the connected positive query shapes in M52, specific
in-memory sizes and a single-threaded publication loop. The fixed-shape root
fraction is a simple bounded estimator, and the relative cost can vary with
branch selectivity, model skew, basis distribution and different query forms.
The benchmark retains three maintained strategies and four pinned old/intermediate
auto states to verify immutability. Its heap measurements cover all those
states together. The memory cost for a single consumer remains open. Historical
Datalevin comparisons are outside the internal maintained-state contract tested
here.

## Evidence and reproduction

The [primary](evidence/primary.json.gz) and [held-out](evidence/heldout.json.gz)
per-publication observations include every route, timing, affected-root count,
work diagnostic and correctness count. Original native transcripts are in
[primary raw](evidence/primary-raw.tar.gz) and [held-out raw](evidence/heldout-raw.tar.gz).
The [derived metrics](evidence/metrics.json) are generated by
[the summarizer](tools/summarize.py). The [build record](evidence/build.json)
identifies the exact engine source and binary. The previous committed M52 code
is `f257d159`. Only the maintenance module changes in this adaptive engine
snapshot. An Apple M4 Pro (14 cores, 24 GB memory, macOS 27.0.1) ran the
native driver built with Jank `-O 3`. Unchanged native modules were reused
only after matching source and object fingerprints, and all 101 match their
[seed manifest](evidence/cache-seed.json). The [source manifest](evidence/source.sha256)
identifies the engine measured here.

Build the local DLMDB library using the [Javelin build guide](../../../examples/jank/README.md),
then run these commands from the checkout root.

```sh
scratch=$(mktemp -d)
mkdir -p "$scratch/source"
cp -R src "$scratch/source/src"
tools=benchmarks/query-maintenance/adaptive/tools
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build"
python3 -B "$tools/score.py" "$scratch/build/adaptive-bench" "$scratch/primary" \
  --fixtures 128:balanced 1024:balanced --rounds 3 --cycles 4
python3 -B "$tools/score.py" "$scratch/build/adaptive-bench" "$scratch/heldout" \
  --fixtures 640:balanced 640:skew --rounds 2 --cycles 4
python3 -B "$tools/summarize.py" "$scratch/primary/summary.json" "$scratch/heldout/summary.json" \
  > "$scratch/metrics.json"
```

The fixtures are deterministic and generated entirely by the driver. The
benchmark needs no archived database files.
