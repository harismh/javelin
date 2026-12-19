# ADR-0043 · Document index allocation

**[M31](../../ROADMAP.md#m31-reduce-document-index-allocation)** · [Decision records](README.md)

## Decision

Walk document arrays with a shared structural prefix. The index stores one
marker per array level, so positional paths need no intermediate allocation.
Keep canonical reverse terms for unchanged leaves and change the structural
path directory only when a path enters or leaves the index. Ordinary path
lookups use that directory directly.

Search bindings that ignore both the attribute and document can consume
entity IDs directly. The query still binds or checks the entity term.
Document projections and correlated matches retain their existing fetch and
verification behavior. The durable JID1 format and immutable snapshot
contract remain unchanged.

During saving, collect numeric tree entries in order into a transient vector
and reuse a native buffer to sort entity IDs. During loading, use temporary
construction collections and make them persistent before publication.
Immutable snapshots never share mutable construction state.

## Validation

The [index tests](../../test/jank/idoc_index.jank) cover shared postings,
array depths, removal and retained snapshots. The [query tests](../../test/jank/idoc_query.jank)
cover bound IDs, attribute bindings, repeated variables and fetch counts.
The [mixed search persistence tests](../../test/jank/search_persistence.jank)
cover restoration and replay, including a fixed JID1 byte sequence.
The [M31 study](../../benchmarks/idoc/M31.md) reports the measured costs.

## Results

The study ran two trials per configuration across 20 processes. All passed
the result and trace checks. At 10,000 documents, the saved-arm medians
changed from 1,782 to 1,458 ms for load and from 4.98 to 3.15 ms for array
matching. Sealed process footprint fell from 907 to 769 MiB. Both operations
were measured before saving.

Save time fell from 851 to 27 ms for the same 963,649 encoded bytes.
Sampled save footprint fell from 1,046 to 771 MiB and saved reopen from
912 to 758 ms. Patch and replacement medians fell from 0.427 to 0.385 ms
and 0.589 to 0.512 ms respectively. Physical disk after exit increased from
17.28 to 17.51 MiB in the saved arm.

Correlated conjunctions still require verification. Their 10,000-document
medians varied from 1.46 to 1.48 ms in the unsaved arm and from 1.54 to
1.52 ms in the saved arm. Original Datalevin measured 848 ms for load,
1.18 ms for array matching and 67 ms for reopen. Its patch and replacement
medians were 0.695 and 1.277 ms.
