# Final routing guard verification

The full regression in ../qa-initial ran before the dirty-view coverage
guard. This run used the final production and test manifests here. Only
src/javelin/query/hybrid.jank and test/jank/dense_forward.jank changed between
the two runs. The earlier versions are preserved in ../qa-initial.

The final hybrid module was compiled at -O 3. Focused native checks passed for
dense forward selection, dense grouping, search hybrid, unified search,
group count, group access and query planning. The forward checks include
coverage boundaries, clean and current-delta views, missing statistics,
actual undercoverage fallback, prepared comparisons and retained snapshots.

The run reused matching frozen M34 O3 objects for the other namespaces.
The full initial suite and all-disk sweep were not repeated after the
routing-only guard.
