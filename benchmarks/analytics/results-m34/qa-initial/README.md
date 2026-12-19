# Initial full regression

This run used the production revision in production.SHA256SUMS. The only
production file changed for the final routing guard was
src/javelin/query/hybrid.jank. Its initial version is preserved as hybrid.jank.
The initial dense-forward test is preserved as dense_forward.jank and matches
its entry in test-drivers.SHA256SUMS. Other test drivers match the working tree.

All 117 calls across 111 Jank test files, the 100-case all-disk property sweep,
and the recovery suite passed. See verification.log and the shard logs.
