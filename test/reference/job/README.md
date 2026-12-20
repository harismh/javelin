# JOB reference checks

Run `script/test-jank --focus job` to check all 113 Join Order Benchmark
queries against the [original fixtures](fixtures.edn) and
[stored Datalevin results](expected.edn). The test needs neither a JVM
nor the IMDb download.

The original data produces rows for 26 queries in 11 families. A
[second fixture](witness-fixture.edn) adds [nonempty answers](witness-answers.edn)
for 28 more queries, bringing the total to 54 across all 33 families.
The same test removes the voice note from entity 31. Query 10a loses
its match while 10b keeps it.

Run `script/test-jank --focus provenance_job` to check the experimental
compiler against the same answers. The [test](../../jank/provenance_job.jank)
evaluates each query with Boolean matches, support counts and symbolic
proofs. It also follows [query 13a](../../../doc/adr/0068-minimum-witnesses.md)
through a rating tie and a retraction. Those edits have explicit expected
winners for each column, independently of the JVM result files.

## Regenerating the additional answers

Use a compiled Datalevin checkout at `cf77b26e` and run these commands
from the Javelin repository root.

```sh
work=$(mktemp -d)
python3 test/jank/job_witness.py --jvm-root ../datalevin --output "$work/witness.edn"
diff -u test/reference/job/witness-answers.edn "$work/witness.edn"
```

Review any differences before updating the fixture. Use `--jvm-cp` to
supply a saved `clojure -Spath -M:dev` classpath. The [original corpus
has a separate generator](../../../examples/jank/README.md#tests).
