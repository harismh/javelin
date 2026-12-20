#!/usr/bin/env python3
"""Paired M63/M64 service, physical-memory and repeated release experiments."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import statistics as st
import subprocess
import time

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location('m63', ROOT / 'benchmarks/subscriptions/M63/tools/score.py')
m63 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m63)
m62, m53, sampler = m63.m62, m63.m53, m63.sampler
M63 = ROOT / 'benchmarks/subscriptions/M63/evidence'
ARMS = (('m63', 'sub'), ('m64', 'sub'))
SIZES = (1024, 8192)
KINDS = ('pull', 'mixed')


def cases_for(suite):
    if suite == 'pilot':
        return [('memory', 1024, k, 3) for k in KINDS]
    if suite == 'timing':
        return [('memory', n, k, 12 if n == 1024 else 3) for n in SIZES for k in KINDS]
    if suite == 'memory':
        return [('memory', n, k, 3) for n in SIZES for k in KINDS]
    if suite == 'disk':
        return [('disk', n, k, 3) for n in SIZES for k in KINDS]
    raise ValueError(suite)


def check_build(binary, rebuilt_source=None):
    old = json.loads((M63 / 'build.json').read_text())
    identical = m53.sha(binary) == old['m63-binary-sha256']
    if not identical:
        assert rebuilt_source is not None, 'M63 baseline binary differs from archived measurement'
        verify_source(rebuilt_source, M63/'source-m63.sha256')
        print('Rebuilt M63 baseline: source manifest verified, binary differs from archived measurement', flush=True)
    assert m53.sha(ROOT / 'target/jank/libdlmdb.dylib') == old['dlmdb-sha256'], 'DLMDB changed'
    assert subprocess.check_output(['jank', 'print-binary-version'], text=True).strip() == old['jank']
    return identical


def verify_source(root, manifest):
    expected = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0]
                for line in manifest.read_text().splitlines()}
    actual = {path.relative_to(root).as_posix(): m53.sha(path) for path in root.rglob('*.jank')}
    assert actual == expected
    return actual


def measure(args, case, arm, protocol, round_):
    start = time.monotonic()
    result = m63.measure(args, case, arm, protocol, round_)
    result['wall-seconds'] = time.monotonic() - start
    return result


def memory_metrics(runs):
    groups = defaultdict(list)
    for run in runs:
        if not run['memory']:
            continue
        points = {x['phase']: x for x in run['memory']}
        groups[(run['engine'], run['posts'], run['kind'])].append(dict(
            peak_bytes=max(run['sampled']['peak_physical_footprint_bytes'],
                           max(x['physical-bytes'] for x in run['memory'])),
            loaded_heap=points['loaded-gc']['heap-in-use'],
            active_heap=points['active-gc']['heap-in-use'],
            final_heap=points['final-gc']['heap-in-use'],
            final_physical=points['final-gc']['physical-bytes'],
            closed_heap=points['closed-gc']['heap-in-use'],
            released_heap=points['released-gc']['heap-in-use'],
            retained_delta=points['released-gc']['heap-in-use'] - points['loaded-gc']['heap-in-use'],
            active_delta=points['active-gc']['heap-in-use'] - points['loaded-gc']['heap-in-use'],
            allocated_bytes=points['final']['allocated-total'] - points['loaded']['allocated-total']))
    return [{'engine': e, 'posts': n, 'kind': k, 'runs': points,
             'medians': {field: st.median(x[field] for x in points) for field in points[0]}}
            for (e, n, k), points in sorted(groups.items())]


def lifecycle_run(binary, output, engine, size, kind, cycles, round_):
    label = f'{engine}-{size}-{kind}-lifecycle-{round_}'
    prefix = output / label
    sampler.run(prefix, [binary.resolve(), 'lifecycle', kind, size, cycles, 'memory', 'memory'])
    memory = sampler.validate_memory(prefix)
    rows = m53.rows(prefix.with_suffix('.ednl'))
    done = m53.stage(rows, 'done')
    kinds = ['union', 'count', 'pull', 'union'] if kind == 'mixed' else [kind]
    assert done == [dict(stage='done', kind=kind, posts=size, cycles=cycles, readers=len(kinds), protocol='lifecycle')], done
    points = m53.stage(rows, 'memory')
    loaded = next(r for r in points if r['phase'] == 'loaded-gc')
    starts = [i for i, r in enumerate(rows) if r['stage'] == 'cycle-start']
    stops = [i for i, r in enumerate(rows) if r['stage'] == 'cycle-done']
    assert len(starts) == len(stops) == cycles
    records = []
    for cycle, (start, stop) in enumerate(zip(starts, stops)):
        assert start < stop and rows[start]['cycle'] == rows[stop]['cycle'] == cycle
        part = rows[start:stop+1]
        startup = m53.stage(part, 'startup')
        polls = m53.stage(part, 'poll')
        writes = m53.stage(part, 'write')
        expected_phase = ('category', 'dense', 'gap-33')[cycle % 3]
        assert [x['kind'] for x in startup] == [x['kind'] for x in polls] == kinds
        assert all(x['allocated-bytes'] >= 0 for x in startup + polls)
        assert all(x['phase'] == expected_phase for x in polls)
        assert any(x['changed?'] for x in polls), polls
        assert len(writes) == (33 if expected_phase == 'gap-33' else 1)
        assert len(m53.stage(part, 'close')) == 1
        closed = [r for r in m53.stage(part, 'history') if r['phase'] == 'closed']
        assert len(closed) == 1 and closed[0]['bytes'] == 0 and not closed[0]['exact?']
        checkpoints = {r['phase']: r for r in m53.stage(part, 'memory')}
        assert set(('active-gc', 'final-gc', 'closed-gc', 'cycle-released-gc')) <= checkpoints.keys()
        records.append(dict(cycle=cycle, phase=expected_phase, startup=startup, polls=polls,
                            writes=writes, memory=checkpoints, history=m53.stage(part, 'history'),
                            released_delta=checkpoints['cycle-released-gc']['heap-in-use'] - loaded['heap-in-use']))
    print(label, 'verified', cycles, 'cycles', flush=True)
    return dict(engine=engine, posts=size, kind=kind, round=round_, done=done[0], loaded=loaded,
                cycles=records, sampled=memory, peak_bytes=max(memory['peak_physical_footprint_bytes'],
                                                               max(r['physical-bytes'] for r in points)))



def check_lifecycle_matched(runs):
    seen = {}
    for run in runs:
        key = (run['posts'], run['kind'])
        token = [(cycle['cycle'], cycle['phase'],
                  [(w['step'], w['ordinal'], w['facts'], w['net-facts'], w['edits'], w['from'], w['to']) for w in cycle['writes']],
                  [(p['reader'], p['kind'], p['from'], p['to'], p['changed?']) for p in cycle['polls']])
                 for cycle in run['cycles']]
        assert seen.setdefault(key, token) == token, key

def lifecycle_summary(runs):
    results = []
    for e, n, kind in sorted({(r['engine'], r['posts'], r['kind']) for r in runs}):
        chosen = [r for r in runs if (r['engine'], r['posts'], r['kind']) == (e, n, kind)]
        row = dict(engine=e, posts=n, kind=kind, peak_bytes=st.median(r['peak_bytes'] for r in chosen),
                   released_delta=[st.median(r['cycles'][i]['released_delta'] for r in chosen)
                                   for i in range(len(chosen[0]['cycles']))],
                   loaded_heap=st.median(r['loaded']['heap-in-use'] for r in chosen))
        row['phase_reader_allocated_bytes'] = {
            f'{phase}/{reader}': st.median(p['allocated-bytes'] for r in chosen for c in r['cycles']
                                           for p in c['polls'] if c['phase'] == phase and p['kind'] == reader)
            for phase in ('category', 'dense', 'gap-33') for reader in sorted({p['kind'] for c in chosen[0]['cycles'] for p in c['polls']})}
        row['startup_allocated_bytes'] = {
            reader: st.median(p['allocated-bytes'] for r in chosen for c in r['cycles'] for p in c['startup'] if p['kind'] == reader)
            for reader in sorted({p['kind'] for c in chosen[0]['cycles'] for p in c['startup']})}
        results.append(row)
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('m63', type=Path)
    p.add_argument('m64', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--suite', choices=('pilot', 'timing', 'memory', 'disk', 'lifecycle'), default='timing')
    p.add_argument('--baseline-helper', type=Path)
    p.add_argument('--rebuilt-baseline-source', type=Path,
                   help='Allow a separately rebuilt M63 binary after verifying this source tree against the archived M63 manifest')
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--large-rounds', type=int, help='Optional smaller round count for 8192-post secondary cases')
    p.add_argument('--sizes', type=int, nargs='+', choices=SIZES, default=SIZES)
    p.add_argument('--kinds', nargs='+', choices=KINDS, default=KINDS)
    p.add_argument('--cycles', type=int)
    a = p.parse_args()
    assert a.rounds > 0 and (a.cycles is None or a.cycles > 0)
    assert a.large_rounds is None or 1 <= a.large_rounds <= a.rounds
    baseline_identical = check_build(a.m63, a.rebuilt_baseline_source)
    a.output.mkdir(parents=True, exist_ok=True)
    a.binaries = {'m63': a.m63, 'm64': a.m64}
    runs = []
    if a.suite == 'lifecycle':
        assert a.baseline_helper, 'lifecycle requires the M64 helper compiled against M63 source'
        assert not a.cycles or a.cycles >= 3
        binaries = {'m63': a.baseline_helper, 'm64': a.m64}
        cases = [(n, k) for n in a.sizes for k in a.kinds]
        for round_ in range(a.rounds):
            for n, k in cases if round_ % 2 == 0 else reversed(cases):
                if n == 8192 and a.large_rounds is not None and round_ >= a.large_rounds:
                    continue
                for e in m62.rotate(tuple(binaries), round_ + cases.index((n, k))):
                    runs.append(lifecycle_run(binaries[e], a.output, e, n, k, a.cycles or 6, round_))
            (a.output / 'round.json').write_text(json.dumps(runs, indent=2)+'\n')
        check_lifecycle_matched(runs)
        medians = lifecycle_summary(runs)
    else:
        binaries = a.binaries
        cases = [(s,n,k,a.cycles or c) for s,n,k,c in cases_for(a.suite) if n in a.sizes and k in a.kinds]
        protocol = 'memory' if a.suite == 'memory' else 'timing'
        for round_ in range(a.rounds):
            for case in cases if round_ % 2 == 0 else reversed(cases):
                if case[1] == 8192 and a.large_rounds is not None and round_ >= a.large_rounds:
                    continue
                for arm in m62.rotate(ARMS, round_ + cases.index(case)):
                    runs.append(measure(a, case, arm, protocol, round_))
            (a.output / 'round.json').write_text(json.dumps(runs, indent=2)+'\n')
        m63.check_matched(runs)
        medians = m63.summary(runs)
        if protocol == 'memory':
            (a.output / 'footprint.json').write_text(json.dumps(memory_metrics(runs), indent=2)+'\n')
    result = dict(suite=a.suite, binaries={k:m53.sha(v) for k,v in binaries.items()},
                  baseline_binary_identical=baseline_identical, runs=runs)
    (a.output / 'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    (a.output / 'medians.json').write_text(json.dumps(medians, indent=2)+'\n')


if __name__ == '__main__':
    main()
