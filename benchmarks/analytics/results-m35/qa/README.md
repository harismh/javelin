# M35 regression evidence

The frozen-source regression ran 119 calls over 113 Jank files,
including the new reference patch and attribute coverage tests. The six-case
and 100-case all-disk property sweeps and the recovery driver also passed.
The columns and checkpoints shards were rerun after updating obsolete
expectations for attribute-scoped coverage. The vector shard was rerun after adding the parent directories required by
the search tests to the test runner and shard. The missing directories caused
an open-env failure. Final test-only
additions for dense routing and v1 migration were verified separately in
dense-forward-final.log and coverage-legacy-v1.log. Production source stayed
frozen across the passing runs.

commands.txt lists the shard calls. $REPO denotes the repository root and
SCRATCH denotes the temporary test directory. The full suite is available through
script/test-jank, with --recovery-binary pointing to a compiled
test/jank/recovery-driver.jank. The extended sweep uses
script/jank run test/jank/compiler_properties.jank -- "$scratch" all-disk 5000 100 "$scratch/failure-all.edn".

raw-qa.tar.gz contains the shard logs, expected inventories, extended output
and verifier. Extract it into an empty directory and run
python3 verify-qa.py there to verify the recorded results. The source and
test manifests identify the tested working tree. The QA used isolated O3
caches seeded with matching compiled M35 modules.
