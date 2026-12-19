import re
from pathlib import Path
base = Path(__file__).resolve().parent
shards = ('front', 'queries', 'vector', 'columns', 'columns-late', 'checkpoints', 'recovery')
all_tests = []
for shard in shards:
    d = base / f'qa-{shard}'
    log = (d/'result.log').read_text()
    assert not re.search(r'uncaught-exception|AssertionError|#error|Segmentation fault|analyze/unresolved-symbol|Traceback \(most recent|unexpected-closing-character', log), shard
    actual = [re.sub(r'/[^ ]+/javelin-jank-[^ /]+','SCRATCH',line[2:]) for line in log.splitlines() if line.startswith('+ ')]
    if shard == 'front':
        assert ':aot-signed-bounds-passed' in log
        actual[0] = 'signed_bounds SCRATCH'
    expected = (d/'expected.txt').read_text().splitlines()
    assert actual == expected, (shard, set(actual)-set(expected), set(expected)-set(actual))
    all_tests.extend(actual)
assert len(all_tests) == 130
assert len({line.split(' ')[2] for line in all_tests if line.startswith('script/jank run test/jank/')}) == 124
for file, n in ((base/'qa-columns/result.log',6),(base/'extended.log',100)):
    s = file.read_text()
    assert 'compiler properties passed' in s
    assert ':jit? true' in s and f':cases {n}' in s
    assert ':branch-scope #{:many-overlap}' in s
    fam = re.search(r':families #\{([^}]*)\}',s).group(1).split()
    assert len(fam) == 37, (n, len(fam))
    events = set(re.findall(r'\[:disk-(before|after|compact) (:or-[a-z-]+) :(direct|prepared) :(compiled-aggregate|fused-aggregate|fused)\]',s))
    proofs = set(re.findall(r'\[:disk-(before|after|compact) (:or-[a-z-]+) :(direct|prepared) :(compiled-aggregate|fused-aggregate|fused) (\d+)\]',s))
    widths = set(re.findall(r'\[:disk-(before|after|compact) (:or-[a-z-]+) :(direct|prepared) \[(\d+) (\d+)\]\]',s))
    for phase in ('before','after','compact'):
        for mode in ('direct','prepared'):
            for case in ('output','local-dependency','labels','sum','hidden','with-label','shared-score','owner','scope','pair'):
                sink = {'sum':'fused-aggregate','hidden':'fused-aggregate','with-label':'fused-aggregate','shared-score':'fused-aggregate'}.get(case,'fused')
                assert (phase,':or-'+case,mode,sink) in events
            for case,sink,deps in (('mixed','fused-aggregate',0),('different','fused-aggregate',0),('page','fused',0),('cardinality','fused-aggregate',0),('many','fused-aggregate',0),('cardinality-live','fused-aggregate',1),('many-live','fused-aggregate',0)):
                if n == 6 and case in ('cardinality','many','cardinality-live','many-live'): continue
                assert (phase, ':or-'+case, mode, sink, str(deps)) in proofs,(n,case)
            for case, live, dead in (('hidden',0,1),('shared-score',0,1),('with-label',1,0),('different',0,1),('page',0,1),('mixed',1,1)):
                assert (phase, ':or-'+case, mode, str(live), str(dead)) in widths, (n,case)
    if n == 100:
        for phase in ('before','after','compact'):
            for mode in ('direct','prepared'):
                for case in ('distinct-measures','distinct-computed'):
                    assert f'[:disk-{phase} :{case} :{mode}]' in s,(phase,case,mode)
    if n == 100:
        assert ':extension-seed-count 100' in s
    print(n,'cases',len(fam),'families',len(events),'extension paths',len(proofs),'dependency paths',len(widths),'liveness paths')
assert 'compiler plans and execution passed' in (base/'qa-columns/result.log').read_text()
assert 'branch dependency checks passed' in (base/'qa-columns/result.log').read_text()
assert 'branch liveness checks passed' in (base/'qa-columns/result.log').read_text()
assert ':jank-fused-aggregate-passed' in (base/'qa-queries/result.log').read_text()
assert ':jank-typed-spill-passed' in (base/'qa-queries/result.log').read_text()
assert ':large-typed-spill #{:direct :prepared}' in (base/'extended.log').read_text() or ':large-typed-spill #{:prepared :direct}' in (base/'extended.log').read_text()
assert 'JANK-IDOC-QUERY-PASSED' in (base/'qa-queries/result.log').read_text()
assert 'JANK-UNIFIED-SEARCH-PASSED' in (base/'qa-vector/result.log').read_text()
assert 'JANK-IDOC-INDEX-PASSED' in (base/'qa-vector/result.log').read_text()
assert ':search-persistence-passed' in (base/'qa-vector/result.log').read_text()
assert 'Verified 96 abrupt exits' in (base/'qa-recovery/result.log').read_text()
assert ':jank-pipeline-passed' in (base/'qa-columns/result.log').read_text()
assert 'composable branch checks passed' in (base/'qa-columns/result.log').read_text()
print('All 130 calls, 124 Jank tests, plans and all-disk properties verified')
print('96 abrupt exits, damaged segments and repeated restores verified')
print('Document generation lifecycle and mixed search persistence verified')
assert ':reference-patches-passed' in (base/'qa-columns-late/result.log').read_text()
assert 'JANK-ATTRIBUTE-COVERAGE-PASSED' in (base/'qa-columns-late/result.log').read_text()

assert ':measured-explain-passed' in (base/'qa-columns/result.log').read_text()
assert ':costed-access-passed' in (base/'qa-columns/result.log').read_text()

assert ':segmented-columns-passed' in (base/'qa-columns-late/result.log').read_text()
assert 'segmented query checks passed' in (base/'qa-columns-late/result.log').read_text()

assert ':segment-stats-passed' in (base/'qa-columns-late/result.log').read_text()
assert 'packed local join checks passed' in (base/'qa-columns-late/result.log').read_text()
assert ':scan-access-passed' in (base/'qa-columns-late/result.log').read_text()
print('Segment statistics, packed joins and scan access verified')
