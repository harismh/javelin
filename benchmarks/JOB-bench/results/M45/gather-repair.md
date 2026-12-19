# Post-qualification correction · encoded fused-row and forward gather

Broad regression testing after the initial M45 and M46 measurements exposed
an interaction between the encoded scalar representation and the shared
fused-row planner. Its explicit encoded-column decline also prevented
typed ID and dense forward gathers, even when their cost model selected
those routes. The repair supplies a checked native integer descriptor to
the shared row engine, retains physical row bounds and bitmap checks, and
uses the existing integer decoder when the physical piece is encoded.

The [repair patch](gather-repair.patch) applies to the earlier scored
[final M45 source](m45-final-source.sha256). It changes exactly one
production file, `src/javelin/query/fused_rows.jank`. The full
[repaired source manifest](m45-gather-source.sha256) is verified by applying
the patch to a separate copy of the initial final snapshot and checking
all 99 source hashes. **The published M43–M46 AOT timings preceded this
gather-specific follow-up.** Those observations retain their exact
measured source revisions and separate evidence.

## Focused measurement design

This diagnostic uses two independent `-O 3` Jank JIT processes loading
their respective frozen source trees and separate caches. The native M38
deterministic fixture supplies 5,000 films for a frame-encoded rating
column. A second fixture uses 1,000 films with four widely separated signed
ratings (including the signed 64-bit extrema) to exercise dictionary
encoding. The original fixture oracle supplies exact document, text,
forward-join, grouping and projection results. An additional forward
shape projects all ratings, including negative values and extrema.

Each engine runs the same original matched edit and checks the retained
sealed view. The focused driver records execution routes in independent
`d/explain` calls, then performs two warm query passes and six oppositely
ordered plain timings. The plain query clock includes public `d/q` and
result set materialization, with oracle comparison outside the clock. The
full process memory sampler additionally includes the JIT startup and
fixture setup. These measurements form a separate diagnostic from the
previous milestone's native AOT scores.

The driver also observes the actual persisted integer kind, exercises
direct typed row production and native row batches where available,
checks a small weighted-sum control on encoded scalar columns, and runs
the same existing 146-query read-only STATS-CEB oracle three times.

## Observed query routes and correctness

The sealed 5,000-film rating column is a 7-bit frame. The sealed 1,000-film
rating column is a 2-bit dictionary with four entries, including signed
minimum and maximum values. All physical layout observations agree
between the two engines. The original matched edit exposes a raw rating
piece in each small fixture, with the encoded base still in the column
overlay. Each engine checks 58 query/state/policy groups, 348 scored and
116 warm observations, 58 separate execution traces and 29 retained-view
checks against the same exact oracle answers.

| Direct typed row source | Prior fused plan | Repaired fused plan | Repaired checked native batches |
|---|---|---|---|
| Frame sealed | Declines | Selected | 4,096 + 904 |
| Frame edited | Declines | Selected | 4,096 + 904 |
| Dictionary sealed | Declines | Selected | 1,000 |
| Dictionary edited | Declines | Selected | 1,000 |

Every native batch result agrees with the independently derived full
entity, rating, studio ID and label rows, including signed extrema in
the dictionary fixture. The row-source fallback produces those same
complete rows in the predecessor. In the repaired engine, dense and
typed-ID forward gathers accept the same validated physical descriptor.
Every forced broad dense/typed-ID trace selects its requested route in
both sealed and updated views. The predecessor plans those routes and
then retries through point-forward with `:typed-source-retry`.

| Fixture and query, sealed | Policy | Prior executed route | Repaired executed route | Exact rows |
|---|---|---|---|---:|
| Frame, broad document-forward | Auto | Point-forward | Dense-forward | 3,229 |
| Frame, broad document-forward | Forced dense | Point-forward | Dense-forward | 3,229 |
| Frame, broad document-forward | Forced typed ID | Point-forward | Typed-ID-forward | 3,229 |
| Frame, selective document-forward | Auto | Point-forward | Typed-ID-forward | 271 |
| Dictionary, broad document-forward | Auto | Point-forward | Dense-forward | 462 |
| Dictionary, all-ratings forward | Forced dense | Point-forward | Dense-forward | 924 |
| Dictionary, all-ratings forward | Forced typed ID | Point-forward | Typed-ID-forward | 924 |

The all-ratings query verifies returned negative and positive values,
including dictionary extrema. The original candidate-only and grouped
controls retain their execution routes (`:candidate-relation` and
`:fused-dense-block`). The ordinary forward projection's public planner
reports the pipeline route in both versions, and its separately verified
direct typed-source plan establishes actual fused eligibility.

## Warm JIT diagnostic timings

The following medians use six plain checked timings per arm and shape
after separate traces and two warm passes. Both arms execute the same
query forms against freshly built copies of the respective fixture.

| Fixture / state / query | Policy | Prior ms | Repaired ms | Wall ratio |
|---|---|---:|---:|---:|
| Frame sealed, broad forward | Auto | 15.275 | 3.676 | 4.15× |
| Frame sealed, broad forward | Dense | 22.744 | 3.959 | 5.74× |
| Frame sealed, broad forward | Typed ID | 15.530 | 3.815 | 4.07× |
| Frame sealed, broad forward | Point | 14.101 | 14.337 | 0.98× |
| Frame sealed, selective forward | Auto | 3.610 | 1.530 | 2.36× |
| Frame edited, broad forward | Auto | 211.960 | 4.106 | 51.62× |
| Frame edited, broad forward | Dense | 228.130 | 4.122 | 55.34× |
| Frame edited, broad forward | Typed ID | 213.668 | 3.969 | 53.83× |
| Frame edited, broad forward | Point | 212.565 | 206.940 | 1.03× |
| Dictionary sealed, broad forward | Auto | 4.825 | 1.655 | 2.91× |
| Dictionary sealed, all ratings | Dense | 11.818 | 1.794 | 6.59× |
| Dictionary sealed, all ratings | Typed ID | 4.813 | 1.758 | 2.74× |
| Dictionary edited, broad forward | Auto | 39.819 | 1.831 | 21.75× |
| Frame sealed, ordinary projection | Auto | 8.916 | 2.159 | 4.13× |
| Dictionary sealed, ordinary projection | Auto | 2.502 | 1.371 | 1.83× |

The large edited-view ratios coincide with eliminating the point fallback
on those dirty snapshots. The deliberately forced point control remains
near its previous elapsed clock. Candidate-only and group routes remain
available. Some small controls vary modestly between the two serial JIT
processes; for example, the sealed frame group median moves from 9.316 to
9.880 ms, and the sealed dictionary group from 2.757 to 2.886 ms.

## Filtered sum and STATS-CEB controls

The small typed weighted-sum query exercises the route used by the prior
M46 sustained workload. Both engines report `:filtered-sum` as their
executed route and `:masked-long-arithmetic` as the preferred kernel in
the sealed and edited views. The sealed median is 0.602 versus 0.523 ms;
the edited median is 0.706 versus 0.656 ms. All retained sum checks pass.
The original M46 mixed trial also reports this dedicated route, while its
point and candidate-only text queries exercise the shared row-store and
search operations. This focused comparison validates route compatibility
for the later fused-row change; the original 60-second trials and their
exact source provenance remain in the M46 report.

Each arm executes one unscored prime and two scored passes over all
146 STATS-CEB forms. All 438 answers per arm agree with the archived raw
oracle and each other. The prior scored suite median is 553.429 ms; the
repaired median is 550.623 ms (−0.51%). The initial JIT warmup totals
18.274 and 19.549 seconds respectively, outside the scored passes.

The [compact paired results](evidence/gather-followup.json) include every
query median and actual/planned route, integer layouts, native row
batches and STATS medians. The [full observation summary](evidence/gather-followup-full.json.gz)
preserves each separate trace, warm and timed pass, retained check and
individual STATS answer. The [raw event archive](evidence/gather-followup-raw.tar.gz)
preserves native output and process memory series. Extraction followed by
the runner's parser independently reproduces the original summaries for
both arms. The [toolchain and input record](evidence/gather-followup-build.json)
identifies the frozen source manifests, JIT version and benchmark driver
hashes. The whole-process sample elapsed times (including JIT compilation
and fixture setup) are 294.85 and 283.91 seconds, respectively.

Reproduce from the two source manifests using separate new scratch paths.

```sh
bench=benchmarks/JOB-bench/results/M45
mkdir "$scratch/repaired"
cp -R "$prior/src" "$scratch/repaired/src"
patch -p1 -d "$scratch/repaired" < "$bench/gather-repair.patch"
(cd "$scratch/repaired" && shasum -a 256 -c "$repo/$bench/m45-gather-source.sha256")
python3 -B "$bench/tools/forward_followup.py" "$scratch/gather-results" \
  --arm prior "$prior" --arm repaired "$scratch/repaired" \
  --stats target/jank/stats-ceb --iterations 6
```
