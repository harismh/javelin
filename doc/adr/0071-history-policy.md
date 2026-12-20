# ADR-0071 · Keep durable history optional

**Accepted on December 20, 2026** · [Decision records](README.md)

## The question

A report shows that $12,000 of sales moved from East to West. The
invoices stayed the same. The customer associated with them changed
regions. A reader holding both database values could trace the change
through the join. Finding out who corrected the customer record on
Tuesday requires a different kind of evidence.

Should every write preserve enough information to answer both questions
at any later date?

## Decision

**Keep the current state in the primary indexes.** Keep entity,
attribute and value as the logical fact. Do not add a transaction
dimension to every index or keep every past assertion and retraction
by default. This follows the distinction between current indexes and
explicit annotations in [Datalevin's index architecture, section 1.2](https://datalevin.org/docs/15-index-architecture).

| Capability | What Javelin keeps | Who pays for it |
| --- | --- | --- |
| Immutable reads | An [ordinary database value](0003-immutable-snapshots.md) describes one revision. Older readers can share unchanged data with newer ones. | Keeping a value alive can retain memory or storage pages. |
| Incremental refresh | A [bounded window](0063-committed-changes.md) of row summaries, plus exact changes while a consumer requests them. | Ordinary writers maintain the summaries. Exact tracking adds work while enabled. |
| Query provenance | The [experimental compiler](0065-factorized-provenance.md) can compute support counts or explanations for a supplied snapshot. | A reader requesting explanations pays for construction and any retained proof state. |
| Durable history | Applications can transact source, event, actor and validity facts for the data they choose to preserve. | The application defines the scope, retention period and deletion policy, and pays for those writes and indexes. |

Ordinary `d/q` and `d/prepare-q` calls must remain usable without
retaining proofs, enabling exact tracking or opting into temporal
storage. An immutable database value does not promise that a future
reader can reopen that revision by number or timestamp.

## What two snapshots can prove

Comparing the same query and inputs at two available revisions can
show which contributions entered or left a total and which facts
supported each one. The facts can change even when the total stays
the same. The [witness tests](../../test/jank/provenance_witnesses.jank)
exercise this case by exchanging two drivers' ratings.

If a customer moved from East to West and back between the two reads,
the endpoints alone cannot reveal the trip. A logical fact can also
be retracted and asserted again. Its EAV identity cannot distinguish
those events. Explanations must respect the visibility of both inputs
and must not infer an actor, an intermediate edit or a business reason
from a change in query results.

Exact change records can speed up a comparison when they cover the
whole interval. A missing interval requires evaluating the endpoints
again. The [journal](0007-journal-and-group-commit.md) serves recovery
and replication. Retiring an archive must remain possible without
silently breaking a promise of historical query access.

## When to preserve more

If a report must be reproducible years later, preserve the required
facts, relationships, query definition and inputs. For the sales
example, keeping invoice events alone loses the customer assignment
used by the join. If late corrections matter, record when the database
learned about a change separately from when it took effect in the
business. An application can model both as ordinary facts today.

Revisit a built-in temporal store when a concrete workload needs
arbitrary historical reads. Compare explicit facts with a separately
retained history store. Measure current reads, write latency, disk
growth under repeated updates, recovery and the cost of expiring
records. Compression can save bytes. It cannot remove the work of
recording and retiring changes.

## Evidence

In the [M51 single-writer control](../../benchmarks/authorization/M51/README.md#write-overhead-and-retained-history),
retaining row summaries reduced throughput by 8.4% relative to the
earlier build. In a [separate M58 experiment](../../benchmarks/provenance/M58/README.md#write-study-results),
exact tracking raised median disk write latency from 195 to 205 µs
for one edit and from 677 to 833 µs for 32 edits. These studies
measure different costs. Neither estimates the cost of permanent
history. The [change-window tests](../../test/jank/committed_changes.jank)
cover expiry, rollback and release of the last exact consumer.
