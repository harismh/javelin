# M36 focused regression evidence

All 13 suites passed against the final compiled M36 query modules. The
candidate relation suite includes 75 generated projection combinations and
rank-window, snapshot, count, label and binding checks. The all-disk compiler
sweep passed six cases across 37 families.

The source used for QA matches ../m36-source.SHA256SUMS, checked from the
repository's src directory. test-drivers.SHA256SUMS identifies the tested drivers. commands.txt lists
equivalent calls using a fresh SCRATCH directory. Create the named scratch
subdirectories before running those calls. The native runs used isolated O3 build caches.

Extract raw-qa.tar.gz into an empty directory, copy verify.py into it and run
python3 verify.py to verify the recorded logs.
