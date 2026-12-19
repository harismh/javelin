# M42 regression evidence

The complete frozen-source run covers 130 calls over 124 Jank files, including
segmented storage, scan access and query checks, recovery, and the six-case and 100-case
all-disk compiler sweeps. The QA used isolated O3 caches built from the final
source.
../m42-source.sha256 identifies that source, and
test-drivers.SHA256SUMS identifies the regression drivers.

commands.txt lists the shard calls. $REPO denotes the repository root and
SCRATCH the temporary test directory. Run script/test-jank with
--recovery-binary pointing to a compiled test/jank/recovery-driver.jank for the
complete suite. The 100-case sweep uses script/jank run
test/jank/compiler_properties.jank -- SCRATCH all-disk 5000 100 SCRATCH/failure.edn.

Extract raw-qa.tar.gz into an empty directory and run python3 verify-qa.py
there to verify the recorded logs. The standalone verifier also appears here.
