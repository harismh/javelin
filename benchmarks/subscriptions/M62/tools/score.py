#!/usr/bin/env python3
"""Matched polling traces, outcome validation and independent memory controls."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import statistics as st
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[4]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

m53 = load('m53', 'benchmarks/provenance/M53/tools/score.py')
sampler = load('sample', 'benchmarks/JOB-bench/results/M40/tools/sample.py')
sampler.INTERVAL = .02
MODES = ('direct', 'prepared', 'sub')
TIMING_CASES = [('memory', 128, 'union', 12), ('memory', 1024, 'union', 12),
                ('memory', 1024, 'count', 12), ('memory', 1024, 'pull', 12),
                ('memory', 1024, 'mixed', 12), ('disk', 128, 'union', 6)]
MEMORY_CASES = [('memory', 1024, kind, 12) for kind in ('union', 'mixed')]
SPARSE = {'support-only', 'category', 'simultaneous', 'owner-remove', 'owner-restore',
          'repeated-fact', 'net-zero', 'unrelated'}


def rotate(xs, shift):
    i = shift % len(xs)
    return xs[i:] + xs[:i]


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
            assert r['mode'] == ('query' if r['kind'] == 'pull' else 'build'), r
        for r in polls:
            if r['from'] == r['to']:
                assert r['mode'] == 'same-revision', r
            elif r['kind'] == 'pull':
                assert r['mode'] == 'query', r
            elif r['phase'] == 'gap-33':
                assert (r['mode'], r['reason']) == ('build', 'coverage'), r
            elif r['phase'] == 'dense':
                assert (r['mode'], r['reason']) == ('build', 'dense'), r
            elif r['phase'] == 'gap-32':
                assert r['reason'] != 'coverage', r
        for reader, q in enumerate(reader_kinds):
            if q != 'pull':
                samples = [r for r in polls if r['reader'] == reader]
                assert any(r['mode'] == 'incremental' and r['revisited'] > 0 for r in samples), samples
                assert any(r['mode'] == 'build' and r['reason'] == 'dense' for r in samples), samples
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


def measure(args, case, mode, protocol, round_):
    storage, n, kind, cycles = case
    label = f'{storage}-{n}-{kind}-{mode}-{protocol}-{round_}'
    prefix = args.output / label
    with tempfile.TemporaryDirectory(prefix='store-', dir=args.output) as directory:
        cmd = [args.binary.resolve(), mode, kind, n, cycles, protocol,
               directory if storage == 'disk' else 'memory']
        if protocol == 'memory':
            sampler.run(prefix, cmd)
            sampled = sampler.validate_memory(prefix)
            rows = m53.rows(prefix.with_suffix('.ednl'))
        else:
            sampled = None
            rows = m53.run_native(prefix, cmd, timeout=180)
    result = validate(rows, mode, kind, cycles, protocol)
    result.update(storage=storage, posts=n, kind=kind, mode=mode, protocol=protocol, round=round_, sampled=sampled)
    print(label, 'verified', len(result['writes']), 'writes', len(result['polls']), 'polls', flush=True)
    return result


def metrics(values):
    x = sorted(values)
    assert x
    q = lambda p: x[math.ceil(len(x)*p)-1] / 1e3
    return dict(samples=len(x), sum_ns=sum(x), median_us=st.median(x)/1e3,
                p95_us=q(.95), p99_us=q(.99), max_us=x[-1]/1e3,
                effective_calls_per_s=len(x)*1e9/sum(x) if sum(x) else None)


def summary(runs):
    result = []
    for case in sorted({(r['storage'], r['posts'], r['kind'], r['mode']) for r in runs}):
        selected = [r for r in runs if (r['storage'], r['posts'], r['kind'], r['mode']) == case]
        row = dict(zip(('storage', 'posts', 'kind', 'mode'), case))
        row['setup_us'] = [sum(x['setup-ns'] + x['first-ns'] for x in r['startup'])/1e3 for r in selected]
        row['setup_only_us'] = [sum(x['setup-ns'] for x in r['startup'])/1e3 for r in selected]
        steps = [x for r in selected for x in r['steps']]
        polls = [x for r in selected for x in r['polls']]
        writes = [x for r in selected for x in r['writes']]
        row['poll'] = metrics([x['poll-ns'] for x in polls])
        row['cache_batch'] = metrics([x['cache-ns'] for x in polls])
        row['cache_batch_reads'] = polls[0]['cache-reads']
        row['report'] = metrics([x['poll-ns']+x['report-ns'] for x in polls])
        row['write'] = metrics([x['write-ns'] for x in writes])
        row['write_effective'] = metrics([x['write-ns'] for x in writes if x['net-facts']])
        row['write_sparse_effective'] = metrics([w['write-ns'] for r in selected for w in r['writes']
            if w['net-facts'] and r['steps'][w['step']]['phase'] in SPARSE])
        row['step_service'] = metrics([x['service-ns'] for x in steps])
        row['report_service'] = metrics([x['report-service-ns'] for x in steps])
        row['per_process'] = [dict(round=r['round'], poll=metrics([x['poll-ns'] for x in r['polls']]),
                                   write=metrics([x['write-ns'] for x in r['writes']]),
                                   service_ns=sum(x['service-ns'] for x in r['steps']),
                                   report_service_ns=sum(x['report-service-ns'] for x in r['steps'])) for r in selected]
        row['phases'] = {}
        for phase in sorted({x['phase'] for x in steps} | {'sparse'}):
            ps = [x for x in polls if x['phase'] == phase or (phase == 'sparse' and x['phase'] in SPARSE)]
            ss = [x for x in steps if x['phase'] == phase or (phase == 'sparse' and x['phase'] in SPARSE)]
            row['phases'][phase] = {'poll': metrics([x['poll-ns'] for x in ps]),
                'report': metrics([x['poll-ns']+x['report-ns'] for x in ps]),
                'service': metrics([x['service-ns'] for x in ss]),
                'changed': sum(x['changed?'] for x in ps),
                'routes': {f'{m}/{reason}': sum(x['mode'] == m and x['reason'] == reason for x in ps)
                           for m, reason in sorted({(x['mode'], x['reason']) for x in ps}, key=str)}}
        row['reader_kinds'] = {k: metrics([x['poll-ns'] for x in polls if x['kind'] == k]) for k in sorted({x['kind'] for x in polls})}
        if selected[0]['memory']:
            row['memory'] = {p: {field: st.median(x[field] for r in selected for x in r['memory'] if x['phase'] == p)
                                 for field in ('physical-bytes', 'heap-in-use', 'heap-size', 'allocated-total')}
                             for p in [x['phase'] for x in selected[0]['memory']]}
        result.append(row)
    return result


def amortization(runs):
    cases = {(r['storage'], r['posts'], r['kind'], r['round']) for r in runs}
    out = []
    for case in sorted(cases):
        arms = {r['mode']: r for r in runs if (r['storage'], r['posts'], r['kind'], r['round']) == case}
        for baseline in ('direct', 'prepared'):
            for clock in ('service-ns', 'report-service-ns', 'read-ns', 'report-ns'):
                a, b = arms['sub'], arms[baseline]
                saving = sum(x['setup-ns'] + x['first-ns'] for x in b['startup']) - sum(x['setup-ns'] + x['first-ns'] for x in a['startup'])
                savings = [saving]
                for x, y in zip(a['steps'], b['steps']):
                    savings.append(savings[-1] + y[clock] - x[clock])
                positive = [i for i, d in enumerate(savings) if d >= 0]
                last_loss = max((i for i, d in enumerate(savings) if d < 0), default=-1)
                out.append(dict(storage=case[0], posts=case[1], kind=case[2], round=case[3], baseline=baseline, clock=clock,
                     first_crossing=min(positive) if positive else None,
                     sustained_crossing=last_loss+1 if last_loss+1<len(savings) else None,
                     final_saving_us=savings[-1]/1e3))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('binary', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--suite', choices=('timing', 'memory', 'smoke'), default='timing')
    ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--legacy-full', type=Path, help='Previous full-set report algorithm, 1024 union only')
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    protocol = 'memory' if args.suite == 'memory' else 'timing'
    cases = MEMORY_CASES if protocol == 'memory' else TIMING_CASES
    if args.suite == 'smoke':
        cases = [('memory', 128, 'mixed', 1)]
    runs = []
    legacy_runs = []
    if args.legacy_full:
        assert args.suite == 'timing'
        legacy = SimpleNamespace(binary=args.legacy_full, output=args.output/'legacy-full')
        legacy.output.mkdir(exist_ok=False)
    for i in range(args.rounds):
        for case in cases if i % 2 == 0 else reversed(cases):
            modes = MODES + ('legacy-full',) if args.legacy_full and case == ('memory', 1024, 'union', 12) else MODES
            for mode in rotate(modes, i + cases.index(case)):
                if mode == 'legacy-full':
                    legacy_runs.append(measure(legacy, case, 'sub', protocol, i))
                else:
                    runs.append(measure(args, case, mode, protocol, i))
        (args.output/'round.json').write_text(json.dumps(runs, indent=2)+'\n')
    # Compare independently verified receipts, endpoint observables and publication sequence across modes.
    seen = {}
    for r in runs + legacy_runs:
        key = (r['storage'], r['posts'], r['kind'])
        token = ([{k:x[k] for k in ('step', 'ordinal','facts','net-facts','edits','from','to')} for x in r['writes']],
                 [{k:x[k] for k in ('step','reader','kind','phase','from','to','changed?','added-count','removed-count')} for x in r['polls']])
        assert seen.setdefault(key,token) == token, key
    (args.output/'summary.json').write_text(json.dumps({'binary':m53.sha(args.binary),'suite':args.suite,'runs':runs}, indent=2)+'\n')
    (args.output/'medians.json').write_text(json.dumps(summary(runs), indent=2)+'\n')
    (args.output/'amortization.json').write_text(json.dumps(amortization(runs), indent=2)+'\n')
    if legacy_runs:
        (legacy.output/'summary.json').write_text(json.dumps({'binary':m53.sha(legacy.binary), 'runs':legacy_runs}, indent=2)+'\n')
        (legacy.output/'medians.json').write_text(json.dumps(summary(legacy_runs), indent=2)+'\n')


if __name__ == '__main__':
    main()
