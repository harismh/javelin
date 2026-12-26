# ADR-0063 · Refresh readers across several committed revisions

**[M51](../../ROADMAP.md#m51-track-committed-changes)** · [Decision records](README.md)

## What did a reader miss?

The [M79 resource policy](0092-subscription-resources.md) makes the
summary window demand-driven. A commit without an active consumer
creates a gap. The coverage checks below still apply.

Jo opens a sales report. One transaction changes an order total and
another moves an order to a different branch. Jo runs the report again.
Both changes matter, even if the two requests shared a native commit.
The report must use Jo's permissions and the orders at the same revision.

The [M49 reader](0061-policy-reuse.md) could update a selection after
one transaction. After two transactions it had to rebuild the visible
database unless a different reader had already done that work. The
[wide selection](../../benchmarks/authorization/M49/README.md#revision-maintenance-skipped-commits-and-fresh-readers)
contained 22,784 facts. Rebuilding it took 70.44 ms in that experiment.

## Separate logical changes from recovery

Keep a bounded window of committed changes in the live store. Each
successful request advances the logical revision. A [journal frame](0007-journal-and-group-commit.md)
can cover several such requests, and a physical rewrite can leave the
logical facts unchanged. Counting journal frames would give a reader
the wrong set of edits.

Readers need two different levels of detail.

* A live filter can revisit the entities touched since its last read.
  It needs the affected attributes too, since a change to a principal
  or a relationship can affect orders that nobody edited.
* A maintained join can need both the old and new value. Moving an order
  between branches removes a match in one group and adds one in the
  other. A consumer can request the effective retractions and assertions
  while it is active.

Keep the authoritative database value independent of that window. A
reader that loses coverage can still run a complete query at its own
revision. Retaining an ordinary database value does not promise access
to every intermediate transaction.

## Publish a complete interval

The [store](../../src/javelin/store.jank) gives each live store an
identity and each candidate revision a token. A reader walks the
committed entries back from its target revision. The sequence numbers
must be consecutive and each token must match the previous link. A
transaction that aborts can leave a caller holding a provisional value.
Another transaction can reuse the same revision number. The tokens
keep those two values distinct.

Stage the entries during a native write. Install them only when the
write succeeds. Discard the staged entries if the write aborts or
restarts to grow the map. A simulated edit with `d/db-with` cannot
contribute an entry. A retraction included only for transaction
reporting cannot remove support for a fact. Within one logical
transaction, opposite changes to a fact cancel in the exact record.

Keep up to 32 revisions and 16,384 entity IDs across the window.
A transaction affecting more than 4,096 entities or changing the
schema breaks coverage. An external writer can also leave a gap.
After a gap, a reader can start again from a fresh snapshot.

Exact records have a separate limit of 8,192 edits and a 1 MiB
accounting budget. The budget estimates the size of encoded changes.
It does not measure process footprint. Evicting exact values can
leave the row summary available to filtered readers. Releasing the
last exact consumer discards its payloads. Closing the store clears
the window.

## Refresh a visible selection

The [live reader](../../src/javelin/core.jank) checks the principal at
the requested revision. A matching shared selection can satisfy the
request immediately. Otherwise, when coverage and policy dependencies
permit, the [policy evaluator](../../src/javelin/filter/policy.jank)
rechecks the affected entities against the final snapshot. Revisiting
each entity once suffices even when several transactions changed it.

An entity that becomes hidden can still have incoming references from
unchanged rows. Revisit those rows through VAE before publishing the
new selection. If a rule depends on data outside the covered rows and
that dependency changed, rebuild the selection. Retain the old view
for readers already executing against it.

## Checks

The [history tests](../../test/jank/committed_changes.jank) exercise
multiple consumers, retained values, nested transactions, expiry and
aborts. The [group commit tests](../../test/jank/datalog_batch.jank)
inject a persistence error after a request has staged changes, then
reuse the same revision numbers in a successful batch. They also
introduce an external write that the local window cannot cover.

In the [refresh experiment](../../benchmarks/authorization/M51/README.md),
the first transaction changed a visible amount. Each later transaction
changed the same hidden item. After 32 transactions, revisiting the
two entities took 1.54 ms at the median. Rebuilding on the previous
build took 96.75 ms. At 33 transactions every trial rebuilt. A change
to group membership required ten rows, including rows with incoming
references. Revoking a principal's role produced an empty selection.

Retaining summaries reduced median throughput from 4,455 to 4,083
transactions per second in the plain single-writer control. Tracking
exact changes reduced it further to 3,958. With an idle wide reader,
the reduction relative to the previous build varied from 8.9% to 26.8%
across two schedules. Check write latency and throughput again before
increasing retention or doing more work on the writer.
