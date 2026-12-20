#!/usr/bin/env python3
"""Score the two native builds serially with reversed pairs and exact answers."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import shutil
from statistics import median
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import run as m47


def read_metrics(prefix, rows, memory, arm, role, repeats):
    if arm == 'm47':
        return m47.verify_read(prefix, rows, memory, role, repeats)
    phases = defaultdict(dict)
    for line in rows:
        if m47.token(line, 'stage') == 'query':
            key = (m47.token(line, 'phase'), m47.integer(line, 'round'))
            query = m47.token(line, 'query')
            assert query not in phases[key], (prefix, key, query)
            phases[key][query] = m47.integer(line, 'elapsed-ns')
    done = [line for line in rows if m47.token(line, 'stage') == 'done']
    assert len(done) == 1 and m47.token(done[0], 'role') == role and m47.integer(done[0], 'repeats') == repeats, prefix
    expected = {('first', 0), ('prime', 0), *(('score', i) for i in range(repeats))}
    if arm == 'live':
        expected.update({('same-grant', 0), ('same-principal', 0)})
    assert set(phases) == expected, prefix
    assert set(phases['first', 0]) == {'point-allowed'}
    count = m47.integer(done[0], 'queries')
    assert len(phases['prime', 0]) == count
    assert all(set(phases['score', i]) == set(phases['prime', 0]) for i in range(repeats))
    metrics = {'bind_ns': {m47.token(line, 'phase'): m47.integer(line, 'elapsed-ns') for line in rows if m47.token(line, 'stage') == 'bind'},
               'scores': [phases['score', i] for i in range(repeats)],
               'first_ns': phases['first', 0]['point-allowed'],
               'prime_ns': sum(phases['prime', 0].values()),
               'answers_verified': sum(len(answers) for answers in phases.values()),
               'memory': memory,
               'heap': {m47.token(line, 'phase'): {name: m47.integer(line, name) for name in ('heap-bytes','free-bytes','heap-in-use-bytes','allocated-total-bytes','collections')}
                        for line in rows if m47.token(line, 'stage') == 'memory'},
               'sharing': [line for line in rows if m47.token(line, 'stage') == 'sharing']}
    if arm == 'live':
        assert set(phases['same-grant', 0]) == {'point-allowed'}
        metrics['same_grant'] = {'first_ns': phases['same-grant', 0]['point-allowed']}
        metrics['same_principal'] = {'first_ns': phases['same-principal', 0]['point-allowed']}
    return metrics


def read(args):
    args.output.mkdir(parents=True)
    observ = defaultdict(list)
    selected = [('physical', 'narrow'), ('m47', 'narrow'), ('predicate', 'narrow'), ('live', 'narrow'),
                ('physical', 'wide'), ('m47', 'wide'), ('predicate', 'wide'), ('live', 'wide'),
                ('physical', 'granular'), ('predicate', 'granular'), ('live', 'granular')]
    if args.roles:
        selected = [(arm,role) for arm,role in selected if f'{arm}-{role}' in args.roles]
    source = args.loaded / 'stores/initial-full'
    exact = args.loaded / 'physical-answers.edn'
    before = {path: m47.fingerprint(path) for path in [source, args.policy, *(args.loaded / 'stores' / ('initial-' + role) for _, role in selected)]}
    for i in range(args.rounds):
        for arm, role in selected if i % 2 == 0 else reversed(selected):
            repeats = args.repeats if role == 'wide' else args.narrow_repeats
            label = f'{arm}-{role}'
            if arm == 'm47':
                command = [args.baseline, 'read', args.input, source, exact, role, str(repeats)]
            else:
                store = args.loaded / 'stores' / ('initial-' + role) if arm == 'physical' else args.policy
                command = [args.binary, 'read', args.input, store, exact, arm, role, str(repeats)]
            prefix = args.output / f'{label}-{i}'
            rows, memory = m47.measure(prefix, command)
            row = read_metrics(prefix, rows, memory, arm, role, repeats)
            row['round'] = i
            observ[label].append(row)
            print(label, i, 'first ms', row['first_ns']/1e6, 'suite median ms', median(sum(q.values()) for q in row['scores'])/1e6, 'checks', row['answers_verified'], flush=True)
    assert all(m47.fingerprint(path) == fp for path, fp in before.items())
    report = {'source-fingerprints': {str(p.name): f for p,f in before.items()}, 'rounds': args.rounds, 'observations': observ}
    (args.output / 'summary.json').write_text(json.dumps(report, indent=2)+'\n')


def maintenance(args):
    args.output.mkdir(parents=True)
    original = m47.fingerprint(args.policy)
    exact = args.loaded / 'physical-answers.edn'
    roles = ['narrow','wide','granular'] if not args.roles else args.roles
    report = {}
    for i in range(args.rounds):
        for role in roles if i % 2 == 0 else reversed(roles):
            clone = args.output / f'db-{role}-{i}'
            shutil.copytree(args.policy, clone, ignore=shutil.ignore_patterns('lock.mdb'))
            assert m47.fingerprint(clone)['sha256'] == original['sha256']
            prefix = args.output / f'{role}-{i}'
            try:
                rows, memory = m47.measure(prefix, [args.binary, 'maintenance', args.input, clone, exact, 'live', role, '0'])
                done = [line for line in rows if m47.token(line,'stage') == 'done']
                assert len(done)==1 and m47.token(done[0],'mode')=='maintenance'
                assert {m47.token(line,'label') for line in rows if m47.token(line,'stage')=='denied'} == {'closed-query','closed-prepared','closed-prepared-implicit'}
                report[f'{role}-{i}'] = {'memory': memory, 'checks': sum(m47.token(line,'stage') in {'prepared','query'} for line in rows),
                                        'commits':[line for line in rows if m47.token(line,'stage')=='commit'],
                                        'probes':[line for line in rows if m47.token(line,'stage')=='query' and m47.integer(line,'round')==0],
                                        'sharing':[line for line in rows if m47.token(line,'stage')=='sharing']}
                assert report[f'{role}-{i}']['checks'] == (122 if role == 'narrow' else 105), prefix
                print(role, i, 'checks', report[f'{role}-{i}']['checks'], flush=True)
            finally:
                shutil.rmtree(clone)
    assert m47.fingerprint(args.policy) == original
    (args.output / 'summary.json').write_text(json.dumps(report, indent=2)+'\n')


def sides(args):
    args.output.mkdir(parents=True)
    exact = args.loaded / 'physical-answers.edn'
    for arm in ('live', 'predicate'):
        for role in ('narrow', 'wide', 'granular'):
            prefix = args.output / f'{arm}-{role}'
            rows, _ = m47.measure(prefix, [args.binary,'sides',args.input,args.policy,exact,arm,role,args.loaded / 'stores' / ('initial-' + role)])
            assert len([line for line in rows if m47.token(line,'stage')=='side-reads']) == 1, prefix
            print(arm, role, 'side-read checks passed', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['read','maintenance','sides'])
    for name in ('input', 'loaded', 'policy', 'binary', 'baseline', 'output'):
        p.add_argument(name, type=Path)
    p.add_argument('--rounds', type=int, default=2)
    p.add_argument('--repeats', type=int, default=3)
    p.add_argument('--narrow-repeats', type=int, default=25)
    p.add_argument('--roles', nargs='+')
    args = p.parse_args()
    globals()[args.mode](args)
