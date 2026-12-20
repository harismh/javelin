#!/usr/bin/env python3
"""Score each query and size in matched isolated processes, retaining step timings."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


QUERIES = ('union', 'join', 'count', 'count-with')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(line):
    fields = {}
    for key, value in re.findall(r':([\w-]+) (:[\w-]+|-?\d+)\b', line):
        fields[key] = value[1:] if value.startswith(':') else int(value)
    return fields


def run(args):
    args.output.mkdir(parents=True)
    pairs = [(size, query) for size in args.sizes for query in args.queries]
    observations = []
    for round_id in range(args.rounds):
        for size, query in pairs if round_id % 2 == 0 else reversed(pairs):
            label = f'{query}-{size}-{round_id}'
            proc = subprocess.run([str(args.binary.resolve()), query, str(size), str(args.cycles)],
                                  text=True, capture_output=True, check=False)
            (args.output / (label + '.ednl')).write_text(proc.stdout)
            (args.output / (label + '.stderr')).write_text(proc.stderr)
            assert proc.returncode == 0, (label, proc.returncode, proc.stderr[-2000:])
            parsed = [parse(line) for line in proc.stdout.splitlines() if ':stage' in line]
            by_stage = {stage: [r for r in parsed if r.get('stage') == stage] for stage in
                        ('startup', 'step', 'memory', 'retained', 'done')}
            assert len(by_stage['startup']) == len(by_stage['retained']) == len(by_stage['done']) == 1, (label, proc.stdout[-2000:])
            assert len(by_stage['memory']) == 3
            steps = by_stage['step']
            densities = sorted({n for n in (2, 4, 8, 16, size // 32, size // 8) if n <= size // 8})
            assert len(steps) == 9 * args.cycles + len(densities) + 1, (label, len(steps))
            bulk = [r for r in steps if r['phase'].startswith('bulk-') or r['phase'] in ('quarter-owners', 'all-owners')]
            assert [r['revisited'] for r in bulk] == [8 * n for n in densities], (label, bulk)
            assert all(r['route'] == ('build' if r['phase'] == 'overflow' else 'incremental') for r in steps)
            assert sum(r['phase'] == 'overflow' and r['revision-gap'] == 33 for r in steps) == 1
            checks = sum(r.get('checks', 0) for r in parsed)
            assert checks == (9 * args.cycles + len(densities) + 1) * 5 + 7
            observations.append({'query': query, 'size': size, 'round': round_id,
                                 'checks': checks, 'startup': by_stage['startup'][0],
                                 'steps': steps, 'memory': by_stage['memory'], 'retained': by_stage['retained'][0]})
            print(label, f'{checks} checks pass', 'startup maintained ms', by_stage['startup'][0]['build-ns']/1e6, flush=True)
    (args.output / 'summary.json').write_text(json.dumps({'binary-sha256': sha(args.binary), 'rounds': args.rounds,
        'cycles': args.cycles, 'sizes': args.sizes, 'queries': args.queries, 'observations': observations}, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('binary', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--sizes', nargs='+', type=int, default=[128, 1024])
    p.add_argument('--queries', nargs='+', choices=QUERIES, default=QUERIES)
    p.add_argument('--rounds', type=int, default=2)
    p.add_argument('--cycles', type=int, default=6)
    opts = p.parse_args()
    assert all(n >= 32 and n % 32 == 0 for n in opts.sizes)
    run(opts)
