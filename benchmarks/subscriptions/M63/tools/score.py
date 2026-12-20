#!/usr/bin/env python3
"""Matched M62/M63 pull subscription traces and lifecycle samples."""
import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location('m62', ROOT/'benchmarks/subscriptions/M62/tools/score.py')
m62 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m62)
m53, sampler = m62.m53, m62.sampler
ARMS = (('m62','sub'), ('m63','sub'), ('m63','direct'), ('m63','prepared'))
TIMING_CASES = [('memory',128,'pull',12), ('memory',1024,'pull',12),
                ('memory',1024,'mixed',12), ('disk',1024,'pull',6)]
MEMORY_CASES = [('memory',1024,k,12) for k in ('pull','mixed')]


def validate(rows, mode, kind, cycles, protocol):
    done = m53.stage(rows, 'done')
    assert len(done) == 1
    done = done[0]
    reader_kinds = ['union', 'count', 'pull', 'union'] if kind == 'mixed' else [kind]
    n = len(reader_kinds)
    assert done['steps'] == 15 * cycles and done['readers'] == n
    assert done['mode'] == mode and done['protocol'] == protocol
    startup, writes, polls, steps, history, memory = [m53.stage(rows, name) for name in
                                                       ('startup', 'write', 'poll', 'step', 'history', 'memory')]
    assert len(startup) == n and len(polls) == n * len(steps) and len(steps) == 15 * cycles
    assert [x['kind'] for x in startup] == reader_kinds
    assert [x['step'] for x in steps] == list(range(len(steps)))
    before = done['initial-revision']
    for step in steps:
        i = step['step']
        p = [r for r in polls if r['step'] == i]
        w = [r for r in writes if r['step'] == i]
        assert len(w) == step['commits'] and [r['reader'] for r in p] == list(range(n))
        assert [r['kind'] for r in p] == reader_kinds
        assert step['from'] == before
        for ordinal, row in enumerate(w):
            assert row['ordinal'] == ordinal and row['from'] == before
            assert row['to'] >= before and row['write-ns'] > 0
            before = row['to']
        assert step['to'] == before
        assert all(r['phase'] == step['phase'] and r['from'] == step['from'] and r['to'] == before for r in p)
        assert sum(r['write-ns'] for r in w) == step['write-ns']
        assert sum(r['poll-ns'] for r in p) == step['read-ns']
        assert sum(r['poll-ns'] + r['report-ns'] for r in p) == step['report-ns']
        assert sum(r['cache-ns'] for r in p) == step['cache-ns']
        assert step['service-ns'] == step['write-ns'] + step['read-ns']
        assert step['report-service-ns'] == step['write-ns'] + step['report-ns']
        if mode == 'sub':
            assert all(r['cache-ns'] > 0 and r['cache-reads'] == 256 and r['report-ns'] == 0 and r['mode'] for r in p)
    if mode == 'sub':
        for r in startup:
            assert (r['mode'], r['reason']) == ('build', 'initial'), r
            if r['kind'] == 'pull':
                assert r['revisited'] == done['posts'], r
        for r in polls:
            if r['from'] == r['to']:
                assert r['mode'] == 'same-revision', r
            elif r['phase'] == 'gap-33':
                assert (r['mode'], r['reason']) == ('build', 'coverage'), r
            elif r['phase'] == 'dense':
                assert (r['mode'], r['reason']) == ('build', 'dense'), r
            elif r['phase'] == 'gap-32':
                assert r['reason'] != 'coverage', r
        for reader, q in enumerate(reader_kinds):
            samples = [r for r in polls if r['reader'] == reader]
            assert any(r['mode'] == 'incremental' and r['revisited'] > 0 for r in samples), samples
            assert any(r['mode'] == 'build' and r['reason'] == 'dense' for r in samples), samples
            if q == 'pull':
                assert all(r['mode'] != 'query' for r in samples), samples
                assert all(r['revisited'] == 0 for r in samples if r['phase'] in ('idle','unrelated','support-only','net-zero','repeated-fact')), samples
                assert all(r['revisited'] == 1 for r in samples if r['phase'] in ('owner-remove','owner-restore')), samples
                assert any(r['phase'] in ('category','simultaneous','gap-32') and 0 < r['revisited'] < done['posts'] for r in samples), samples
    assert before == done['final-revision']
    assert m53.stage(rows, 'retained')[0]['checks'] == n * 3
    assert [r for r in history if r['phase'] == 'closed'][0]['bytes'] == 0
    if mode != 'sub' or kind == 'pull':
        assert all(r['bytes'] == 0 and not r['exact?'] for r in history), history
    else:
        assert all(r['bytes'] > 0 for r in history if r['phase'] != 'closed'), history
    assert len(m53.stage(rows, 'close')) == (1 if mode == 'sub' else 0)
    if protocol == 'memory':
        assert memory and memory[-1]['phase'] == 'released-gc'
        assert all(r['physical-bytes'] > 0 and r['heap-size'] >= r['heap-in-use'] for r in memory)
        assert [r['allocated-total'] for r in memory] == sorted(r['allocated-total'] for r in memory)
    else:
        assert not memory
    return dict(done=done, startup=startup, writes=writes, polls=polls, steps=steps, history=history, memory=memory)


def measure(args, case, arm, protocol, round_):
    storage, n, kind, cycles = case
    engine, mode = arm
    label = f'{engine}-{storage}-{n}-{kind}-{mode}-{protocol}-{round_}'
    prefix = args.output / label
    with tempfile.TemporaryDirectory(prefix='store-', dir=args.output) as directory:
        cmd = [args.binaries[engine].resolve(), mode, kind, n, cycles, protocol,
               directory if storage == 'disk' else 'memory']
        if protocol == 'memory':
            sampler.run(prefix, cmd)
            sampled = sampler.validate_memory(prefix)
            rows = m53.rows(prefix.with_suffix('.ednl'))
        else:
            sampled = None
            rows = m53.run_native(prefix, cmd, timeout=180)
    verification = m62.validate if engine == 'm62' else validate
    result = verification(rows, mode, kind, cycles, protocol)
    sharing = m53.stage(rows, 'sharing')
    if protocol == 'sharing':
        assert len(sharing) == cycles * 15 and engine == 'm63' and mode == 'sub'
        assert all(r['shared-rows'] == r['equal-rows'] for r in sharing if r['mode'] in ('incremental','same-revision'))
    else:
        assert not sharing
    result.update(storage=storage, posts=n, kind=kind, mode=mode, protocol=protocol,
                  round=round_, sampled=sampled, engine=engine, sharing=sharing)
    print(label, 'verified', len(result['writes']), 'writes', len(result['polls']), 'polls', flush=True)
    return result


def check_matched(runs):
    seen = {}
    for r in runs:
        key = (r['storage'],r['posts'],r['kind'])
        token = ([{k:x[k] for k in ('step','ordinal','facts','net-facts','edits','from','to')} for x in r['writes']],
                 [{k:x[k] for k in ('step','reader','kind','phase','from','to','changed?','added-count','removed-count')} for x in r['polls']])
        assert seen.setdefault(key,token) == token, key


def summary(runs):
    out = []
    for engine in sorted({r['engine'] for r in runs}):
        for row in m62.summary([r for r in runs if r['engine'] == engine]):
            row['engine'] = engine
            selected = [r for r in runs if all(r[k] == row[k] for k in ('storage','posts','kind','engine','mode'))]
            pulls = [p for r in selected for p in r['polls'] if p['kind'] == 'pull']
            row['pull_changed_sparse'] = m62.metrics([p['poll-ns'] for p in pulls
                if p['phase'] in m62.SPARSE and p['changed?']])
            row['pull_changed_revision'] = m62.metrics([p['poll-ns'] for p in pulls if p['from'] != p['to']])
            row['pull_phases'] = {phase: m62.metrics([p['poll-ns'] for p in pulls
                if p['phase'] == phase or (phase == 'sparse' and p['phase'] in m62.SPARSE)])
                for phase in sorted({p['phase'] for p in pulls} | {'sparse'})}
            row['pull_work'] = {
                'routes': dict(Counter(f"{p['mode']}/{p['reason']}" for p in pulls)),
                'incremental_revisits': sum(p['revisited'] for p in pulls if p['mode'] == 'incremental'),
                'rebuild_revisits': sum(p['revisited'] for p in pulls if p['mode'] == 'build'),
                # The known M62 base query has one projected row per live post.
                'full_query_rows_derived': sum(row['posts'] - (p['phase'] == 'owner-remove')
                    for p in pulls if p['mode'] == 'query' or row['mode'] != 'sub')}
            out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('m62', type=Path)
    ap.add_argument('m63', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--suite', choices=('timing','memory','sharing','smoke'), default='timing')
    ap.add_argument('--rounds', type=int, default=3)
    a = ap.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    a.binaries = {'m62':a.m62,'m63':a.m63}
    protocol = a.suite if a.suite in ('memory','sharing') else 'timing'
    cases = MEMORY_CASES if a.suite == 'memory' else TIMING_CASES
    arms = ARMS
    if a.suite == 'smoke':
        cases = [('memory',128,'pull',1), ('memory',128,'mixed',1)]
    if a.suite == 'sharing':
        cases = [('memory',1024,'pull',1),('memory',1024,'mixed',1)]
        arms = (('m63','sub'),)
    runs = []
    for i in range(a.rounds):
        for case in cases if i%2==0 else reversed(cases):
            for arm in m62.rotate(arms, i + cases.index(case)):
                runs.append(measure(a,case,arm,protocol,i))
        (a.output/'round.json').write_text(json.dumps(runs,indent=2)+'\n')
    check_matched(runs)
    result = {'binaries':{k:m53.sha(v) for k,v in a.binaries.items()},'suite':a.suite,'runs':runs}
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    (a.output/'medians.json').write_text(json.dumps(summary(runs),indent=2)+'\n')
    if a.suite in ('timing','memory','smoke'):
        (a.output/'amortization.json').write_text(json.dumps(m62.amortization([r for r in runs if r['engine']=='m63']),indent=2)+'\n')


if __name__=='__main__':
    main()
