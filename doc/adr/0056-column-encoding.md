# ADR-0056 · Choose an integer encoding per segment

**[M44](../../ROADMAP.md#m44-adaptive-column-compression)** · [Decision records](README.md)

## What is worth compressing?

The [large join](../../benchmarks/JOB-bench/results/M42/README.md#combined-query-and-measured-process-footprint)
tests 64 payload columns. Each stores signed 64-bit integers, but
the generator produces values between 0 and 1,023. Ten bits can
represent any one of them. A timestamp, a status code and a random
identifier can have the same declared type and very different costs.

Make the choice when publishing an immutable physical column in
DLMDB. Keep one logical type for planning, comparison and results.
The same query can then cross older raw segments, compressed segments
and replacements from a more recent transaction.

## Compare the bytes needed for each representation

| Representation | Example | How to read position `i` |
| --- | --- | --- |
| Frame of reference | Nearby timestamps | Unpack the offset at `i` and add the minimum. |
| Dictionary | A few codes spread across the signed range | Unpack the index at `i` and fetch its entry. |
| Raw | Unrelated 64-bit identifiers | Load the original integer at `i`. |

The [encoder](../../src/javelin/columns/integer_codec.jank) considers
single-valued signed integers in physical spans of 16 through 8,388,608
positions. That bounds the raw input to 64 MiB of values per attempt.
Track up to 256 distinct values and stop building the dictionary when
the next distinct value appears. Include the 32-byte header, rounding
and dictionary in the comparison. Keep raw storage unless encoding
saves at least 10% of the value bytes.

Keep the presence bitmap separate. A missing value has no effect
on the minimum, and an actual zero remains a searchable value.
Use unsigned arithmetic for the distance between signed endpoints
so that a column can contain both extremes.

## The snapshot owns the bytes

A point lookup must be able to read one value without expanding
earlier values. A scan can consume the same encoding in a native
loop. The [scan planner](0055-adaptive-scans.md) budgets logical
values. A request to read ahead must refer to the physical bytes
that contain them.

The [importer](../../src/javelin/columns/transactional.jank) leaves
the input files alone. Each group lists its encoded value blobs in
`integer-codecs.edn`. An absent catalog means the group uses the
original layout. Readers check the header and physical length before
using the payload. A kernel that only knows the original layout must
decline the plan if any of its value inputs use an encoding.

The [fused row producer](../../src/javelin/query/fused_rows.jank)
also serves queries that start with a set of search hits. Declining
every encoded score forced those queries to look up each hit
individually. Instead, the producer opens a decoder for each physical
piece under the existing read lease. It bounds the cursor by the
number of logical positions in that piece. Dividing compressed bytes
by eight would miss valid rows near the end. The [row tests](../../test/jank/fused_rows.jank)
exercise raw and encoded values through the same producer.

The [filtered minimum](../../src/javelin/query/minimum.jank) selects
the appropriate value reader before entering the loop. A dense input
can still skip the presence check. For a sparse input, the kernel
tests the bitmap before loading either value. Both versions evaluate
the predicate and reduce the matching values in one pass.

## Filter packed integers directly

A frame stores the distance from its smallest value. If that value
is 1900, the predicate `(>= ?year 2000)` selects offsets of 100 or
more. The [numeric filter](../../src/javelin/query/masks.jank) can
translate the bounds once per physical piece and compare offsets
without reconstructing a signed year for every candidate.

For widths of one through eight bits, the vector loop unpacks 16
offsets at a time and intersects the result with the current selection.
It handles the leading and trailing rows individually when a query
reads only part of a piece. Wider frames use scalar comparisons.
An offset must be safe to add to the base throughout the entire code
range. Otherwise the filter uses the checked decoder. Dictionary
codes also need the decoder because their order can differ from the
order of the values.

## Edit a page without changing earlier revisions

Edits can introduce values outside the original range or dictionary.
Keep the [overlay](0005-column-overlays.md) independent of the
encoding below it. For in-range fixed-width edits, the
[page builder](../../src/javelin/columns/overlay.jank) decodes only
the affected slice into the private page and applies the pending
edits there. A native delta must run before the page can be published.
It cannot be interpreted as a map of individual row replacements.
When [compaction](../../src/javelin/columns/compact.jank) writes a
replacement, choose its representation from the new values. A reader
of the previous revision keeps using the representation it acquired.

## How to check the decision

The [codec tests](../../test/jank/integer_codec.jank) vary the number
of bits per position, leave holes in the bitmap, exercise both signed
extremes, and reject truncated payloads and malformed headers. A
transactional test compares a sum, minima, a reference join and
individual entities with the ordinary database. An early version
skipped an edit when it encountered a compressed base. The sum after
compaction exposed the omission even though the row count was correct.

On the 152-million-entity-per-side fixture, 1,314 physical segments
used offsets and 80 stayed raw. The 64 payload columns alone occupied
77.824 GB of value bytes before encoding and 12.160 GB afterward.
Including all other columns, bitmaps and database overhead, the file
shrank from 85.10 GiB to 21.76 GiB. Reopening preserved all
10,783,058,824 facts and the segment statistics.

The [M44 study](../../benchmarks/JOB-bench/results/M44/README.md)
compares identical logical inputs with the M43 reader. The wide join
went from 56.50 s to 39.15 s in one pair, with physical reads falling
from 78.47 GB to 12.81 GB. The encoded database is close to the
machine's 24 GiB of RAM, so file cache state matters.

On [eight other distributions](../../benchmarks/JOB-bench/results/M44/README.md#matched-held-out-integer-distributions),
the encoder chose a three-bit dictionary for five widely separated
values and kept all 64 million random value bytes raw. The aggregate
import cost rose from 339 ms to 469 ms. With data already in memory,
some single-threaded range scans took two to three times as long.

The IMDb import tests a different mix of values. Both builds
preserved 277,878,454 facts and all 113 JOB answers. Encoding reduced
file size by 8.0%, while median query time across two warmed passes
rose from 3.85 s to 4.34 s. The selection rule optimizes storage.
It cannot guarantee a faster query for every distribution.

Running both builds against the same raw IMDb file narrowed the
difference to 1.1%. That control points to the encoded read path.
The driver opens the column view once for the whole suite.

The [follow-up](0057-parallel-scans.md) also changes the reader.
It loads a machine word when the payload has enough bytes left,
copies only the available bytes at the end and returns a constant
directly for a zero-bit frame. It uses the same stored format.

The [JOB investigation](../../benchmarks/JOB-bench/results/job-encoding/README.md)
traced most of the remaining cost to comparisons on production years.
Those segments use seven or eight bits per value. Comparing packed
offsets directly cut the median for all 113 queries from 4.251 s to
3.816 s on the same compressed database. On the raw database, the
corresponding times were 3.912 s and 3.908 s. Each build read both
layouts in six alternating rounds. The [bounds test](../../benchmarks/JOB-bench/results/job-encoding/tools/frame_mask_oracle.cpp)
compares each mask with signed integer comparisons and places an
unreadable page immediately after the payload to catch overreads.

The [search and join check](../../benchmarks/JOB-bench/results/M45/gather-repair.md)
compares the fused reader with the earlier point lookup fallback.
On 5,000 films, a document filter joined to ratings and studio names
returned the same 3,229 rows in both builds. Median elapsed time fell
from 15.28 ms to 3.68 ms. After edits, the query returned 3,228 rows
and went from 211.96 ms to 4.11 ms. Each median covers six warmed
calls. These runs used the JIT after the original native trials.
