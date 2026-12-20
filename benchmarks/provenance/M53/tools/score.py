#!/usr/bin/env python3
"""Run verified native provenance timings and separate physical-memory controls."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

QUERIES = ('union', 'join', 'count', 'count-with', 'factor')
ARMS = ('ordinary', 'prepared', 'answer', 'support', 'symbolic')
STEP_ARMS = ('ordinary', 'answer', 'm52-advance', 'dag-advance', 'packed-advance', 'dag-build', 'packed-build')
ROOT = Path(__file__).resolve().parents[4]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(line):
    fields = {}
    for key, value in re.findall(r':([\w?-]+) (:[\w-]+|-?\d+|true|false|nil)\b', line):
        if value.startswith(':'):
            fields[key] = value[1:]
        elif value in ('true', 'false'):
            fields[key] = value == 'true'
        elif value == 'nil':
            fields[key] = None
        else:
            fields[key] = int(value)
    return fields


def rows(path):
    output = path.read_text()
    assert not any(l.startswith('#error') for l in output.splitlines()), (path, output[-2000:])
    return [parse(l) for l in output.splitlines() if ':stage' in l]


def run_native(prefix, command, timeout=180):
    with prefix.with_suffix('.ednl').open('x') as out, prefix.with_suffix('.stderr').open('x') as err:
        proc = subprocess.run([str(v) for v in command], stdout=out, stderr=err, timeout=timeout, check=False)
    assert proc.returncode == 0, (prefix, proc.returncode)
    parsed = rows(prefix.with_suffix('.ednl'))
    assert sum(r.get('stage') == 'done' for r in parsed) == 1, prefix
    return parsed


def stage(rows, name):
    return [r for r in rows if r.get('stage') == name]


def synthetic(args):
    observations = []
    cases = [(size, query) for size in args.sizes for query in args.queries]
    for r in range(args.rounds):
        for size, query in cases if r % 2 == 0 else reversed(cases):
            label = f'{query}-{size}-{r}'
            data = run_native(args.output / label, [args.binary.resolve(), 'bench', query, size, args.repeats, r])
            startup = stage(data, 'startup')[0]
            warm = stage(data, 'warm')
            assert len(warm) == args.repeats * len(ARMS)
            assert all(sum(x['arm'] == arm for x in warm) == args.repeats for arm in ARMS)
            steps, samples, sharing = stage(data, 'step'), stage(data, 'sample'), stage(data, 'sharing')
            assert len(steps) == 10 and len(samples) == 10 * len(STEP_ARMS) and len(sharing) == 20
            assert all(s['mode'] == ('build' if s['phase'] == 'gap-33' else 'incremental') for s in steps)
            assert all(s['gap'] == (33 if s['phase'] == 'gap-33' else 4 if s['phase'] == 'gap-four' else 1) for s in steps)
            for s in steps:
                paired = [x for x in samples if x['round'] == s['round']]
                assert set(x['arm'] for x in paired) == set(STEP_ARMS)
                s['samples'] = {x['arm']: x['elapsed-ns'] for x in paired}
                s['sharing'] = [x for x in sharing if x['phase'] == s['phase']]
            assert stage(data, 'retained')[0]['checks'] == 8
            checks = sum(s['checks'] for s in steps) + 8 + 15 + 7 * args.repeats
            observations.append({'query': query, 'size': size, 'round': r, 'checks': checks,
                                 'startup': startup, 'warm': warm, 'steps': steps,
                                 'payload': stage(data, 'payload'), 'flat': stage(data, 'flat-payload')})
            print(label, 'checks', checks, 'warm unified route', [x['lowering'] for x in warm if x['arm'] == 'answer'][0], flush=True)
    return observations


def memory(args):
    sys.path.insert(0, str(ROOT / 'benchmarks/JOB-bench/results/M40/tools'))
    import sample
    sample.INTERVAL = 0.02
    observations = []
    cases = [(size, query, representation) for size in args.sizes for query in args.queries
             for representation in ('ordinary', 'm52', 'dag', 'packed')]
    for r in range(args.rounds):
        for size, query, representation in cases if r % 2 == 0 else reversed(cases):
            label = f'{query}-{size}-{representation}-{r}'
            prefix = args.output / label
            sample.run(prefix, [args.binary.resolve(), 'memory', query, size, representation])
            physical = sample.validate_memory(prefix)
            data = rows(prefix.with_suffix('.ednl'))
            assert len(stage(data, 'done')) == 1 and len(stage(data, 'memory')) == 2
            # The driver holds the retained state alive for at least 150 ms
            # after the second explicit collection. Last samples approximate
            # that retained process plateau, separate from the sampled peak.
            import csv, gzip
            with gzip.open(prefix.with_suffix('.memory.csv.gz'), 'rt') as f:
                raw = list(csv.DictReader(f))
            physical['last-physical-footprint-bytes'] = int(raw[-1]['physical_footprint_bytes'])
            physical['last-resident-bytes'] = int(raw[-1]['resident_bytes'])
            observations.append({'query': query, 'size': size, 'representation': representation, 'round': r,
                                 'heap': stage(data, 'memory'), 'process-memory': physical,
                                 'done': stage(data, 'done')[0]})
            print(label, 'heap', stage(data, 'memory')[-1]['heap-in-use'], 'physical', physical['peak_physical_footprint_bytes'], flush=True)
    return observations


def corpus_cases(args):
    m24 = ROOT / 'benchmarks/relations/composition-workload.edn'
    m27 = ROOT / 'benchmarks/relations/distinct-aggregation-workload.edn'
    job_corpus = ROOT / 'test/reference/job/expected.edn'
    job_fixture = ROOT / 'test/reference/job/fixtures.edn'
    return [('job-slice', 'slice', 'job', job_corpus, job_fixture),
            *[(f'stats-{i}', 'score', 'stats', args.stats, i) for i in (1, 19, 20, 21, 92)],
            ('m24-reading-values', 'score', 'm24', args.m24, m24, 'reading-values'),
            *[(f'm27-{id}', 'score', 'm27', args.m27, m27, id)
              for id in ('region-ranks', 'owner-witnesses', 'north-ranks')]]


def corpus(args):
    observations = []
    cases = corpus_cases(args)
    for r in range(args.rounds):
        for label, *command in cases if r % 2 == 0 else reversed(cases):
            parsed = run_native(args.output / f'{label}-{r}', [args.binary.resolve(), *command, args.repeats, r])
            warm = stage(parsed, 'warm')
            assert len(warm) == 3 * args.repeats
            observations.append({'case': label, 'round': r, 'startup': stage(parsed, 'startup')[0], 'warm': warm})
            print(label, r, stage(parsed, 'startup')[0]['lowering'], flush=True)
    return observations


def inventory(args):
    cases = [('job', 'inventory', 'job', ROOT / 'test/reference/job/expected.edn', ROOT / 'test/reference/job/fixtures.edn'),
             ('stats', 'inventory', 'stats', args.stats, 0),
             ('m24', 'inventory', 'm24', args.m24, ROOT / 'benchmarks/relations/composition-workload.edn', 'none'),
             ('m27', 'inventory', 'm27', args.m27, ROOT / 'benchmarks/relations/distinct-aggregation-workload.edn', 'none')]
    observations = []
    for name, *command in cases:
        parsed = run_native(args.output / name, [args.binary.resolve(), *command, 0, 0])
        records = stage(parsed, 'coverage')
        assert len(records) == {'job': 113, 'stats': 146, 'm24': 3, 'm27': 4}[name]
        observations.extend(records)
        print(name, sum(x['accepted?'] for x in records), 'of', len(records), flush=True)
    # Classify repeated value variables in the exact pinned STATS input.
    from collections import Counter
    classification = {}
    for row in json.loads((args.stats / 'workload.json').read_text()):
        patterns = re.findall(r'\[(\?[^\s\]]+)\s+(:[^\s\]]+)\s+(\?[^\s\]]+)\]', row['query'])
        subjects = {e for e, _, _ in patterns}
        repeated = {v for v, n in Counter(v for _, _, v in patterns).items() if n > 1}
        subject, key = bool(repeated & subjects), bool(repeated - subjects)
        classification[row['id']] = ('both' if subject and key else 'subject-only' if subject else
                                     'non-subject-only' if key else 'none')
    for record in observations:
        if record['suite'] == 'stats':
            record['repeated-value'] = classification[record['id']]
    print('STATS repeated-value classification', dict(Counter(classification.values())), flush=True)
    return observations


def retained_corpus(args):
    observations = []
    for name, dir_, workload, id_ in [('m24', args.m24, 'composition-workload.edn', 'reading-values'),
                                        ('m27', args.m27, 'distinct-aggregation-workload.edn', 'north-ranks')]:
        parsed = run_native(args.output / f'{name}-{id_}', [args.binary.resolve(), 'retained', name, dir_,
                            ROOT / 'benchmarks/relations' / workload, id_, 0, 0])
        observations.append({'case': f'{name}-{id_}', 'build': stage(parsed, 'retained-build')[0],
                             'payload': stage(parsed, 'payload')})
        print(name, id_, 'packed and DAG exact results match', flush=True)
    return observations


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['synthetic', 'memory', 'inventory', 'corpus', 'retained-corpus'])
    p.add_argument('binary', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--sizes', nargs='+', type=int, default=[128, 1024])
    p.add_argument('--queries', nargs='+', choices=QUERIES, default=QUERIES)
    p.add_argument('--rounds', type=int, default=2)
    p.add_argument('--repeats', type=int, default=5)
    p.add_argument('--stats', type=Path, default=ROOT / 'target/jank/stats-ceb')
    p.add_argument('--m24', type=Path, default=ROOT / 'target/jank/m24/sol/data-32768')
    p.add_argument('--m27', type=Path, default=ROOT / 'target/jank/m27/sol/data-32768')
    a = p.parse_args()
    a.output.mkdir(parents=True)
    mode = {'synthetic': synthetic, 'memory': memory, 'inventory': inventory, 'corpus': corpus,
            'retained-corpus': retained_corpus}[a.mode]
    result = mode(a)
    (a.output / 'summary.json').write_text(json.dumps({'binary-sha256': sha(a.binary), 'mode': a.mode,
        'rounds': a.rounds, 'repeats': a.repeats, 'observations': result}, indent=2) + '\n')
