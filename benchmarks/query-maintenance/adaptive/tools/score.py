#!/usr/bin/env python3
"""Score matched strategy/answer-only arms and retain all step clocks."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

QUERIES = ('union', 'join', 'count', 'count-with')
ARMS = ('auto', 'incremental', 'rebuild', 'direct', 'prepared')
STRATEGIES = ARMS[:3]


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


def verify_steps(steps, samples, size, layout, query, cycles):
    assert len(samples) == len(steps) * len(ARMS)
    step_rows = []
    dense = 0
    coverage = 0
    for step_id, step in enumerate(steps):
        assert step['round'] == step_id
        rows = {r['arm']: r for r in samples if r['round'] == step_id}
        assert set(rows) == set(ARMS)
        assert all(r['phase'] == step['phase'] for r in rows.values())
        phase = step['phase']
        affected = step['affected']
        gap = step['revision-gap']
        auto, inc, rebuild = [rows[arm] for arm in STRATEGIES]
        assert all(r['elapsed-ns'] >= 0 for r in rows.values())
        if phase == 'gap-33':
            assert gap == 33
            assert all(r['route'] == 'build' and r['reason'] == 'coverage' for r in (auto, inc, rebuild))
            coverage += 1
        elif gap == 0:
            assert phase == 'same-revision'
            assert all(r['route'] == 'incremental' and r['reason'] == 'same-revision' and r['revisited'] == 0 for r in (auto, inc, rebuild))
        else:
            assert inc['route'] == 'incremental' and inc['reason'] == 'forced' and inc['roots'] == affected and inc['revisited'] == affected
            assert rebuild['route'] == 'build' and rebuild['reason'] == 'forced'
            expected = 'dense' if affected > auto['limit'] else 'sparse'
            assert auto['reason'] == expected, (step, auto, inc)
            assert auto['route'] == ('build' if expected == 'dense' else 'incremental')
            if expected == 'dense':
                assert auto['roots'] is None and auto['discovery'] <= inc['discovery'], (step, auto, inc)
                dense += 1
            else:
                assert auto['roots'] == auto['revisited'] == affected
        if phase.startswith('density-'):
            if layout == 'balanced' or phase.startswith('density-small-'):
                expected = int(phase.split('-')[-1])
            elif phase.startswith('density-hot'):
                expected = size // 2 + 8 * (int(phase.split('plus')[1]) if 'plus' in phase else 0)
            else:
                expected = size
            assert affected == expected, (step, expected)
            if affected == size:
                assert auto['route'] == 'build' and auto['reason'] == 'dense'
        if phase in ('mixed-remove', 'mixed-restore', 'overflow-remove', 'overflow-restore'):
            assert affected == 1 and auto['route'] == 'incremental'
        if phase in ('unrelated', 'unrelated-bulk', 'repeated-fact', 'net-zero'):
            assert affected == 0 and auto['route'] == 'incremental'
        if phase == 'tag-bulk':
            assert affected == (size if query == 'union' else 0)
        if phase == 'gap-32':
            assert gap == 32 and affected == 8 and auto['route'] == 'incremental'
        step_rows.append({**step, 'samples': rows})
    assert coverage == 1 and dense >= 1
    assert sum(r['phase'] == 'gap-32' for r in steps) == 1
    assert sum(r['phase'] == 'gap-four' for r in steps) == cycles
    assert sum(r['phase'] in ('mixed-remove', 'mixed-restore') for r in steps) >= 4
    return step_rows


def fixture(text):
    size, layout = text.split(':')
    size = int(size)
    assert size >= 128 and size % 16 == 0 and layout in ('balanced', 'skew')
    return size, layout


def run(args):
    args.output.mkdir(parents=True)
    pairs = [(size, layout, query) for size, layout in args.fixtures for query in args.queries]
    observations = []
    for round_id in range(args.rounds):
        for size, layout, query in pairs if round_id % 2 == 0 else reversed(pairs):
            label = f'{query}-{size}-{layout}-{round_id}'
            command = [str(args.binary.resolve()), query, str(size), layout, str(args.cycles), str(round_id)]
            proc = subprocess.run(command, text=True, capture_output=True, check=False)
            (args.output / (label + '.ednl')).write_text(proc.stdout)
            (args.output / (label + '.stderr')).write_text(proc.stderr)
            assert proc.returncode == 0, (label, proc.returncode, proc.stderr[-2000:])
            parsed = [parse(l) for l in proc.stdout.splitlines() if ':stage' in l]
            by_stage = {stage: [r for r in parsed if r.get('stage') == stage] for stage in
                        ('startup', 'step', 'sample', 'memory', 'retained', 'done')}
            assert len(by_stage['startup']) == len(by_stage['retained']) == len(by_stage['done']) == 1, (label, proc.stdout[-2000:])
            assert len(by_stage['memory']) == 3
            retained = by_stage['retained'][0]
            assert retained['pinned'] == 4 and retained['cost-switch-pinned?']
            steps = by_stage['step']
            assert len(steps) == by_stage['done'][0]['steps']
            step_rows = verify_steps(steps, by_stage['sample'], size, layout, query, args.cycles)
            checks = sum(r.get('checks', 0) for r in parsed)
            assert checks == len(steps) * 11 + 11 + retained['checks']
            observations.append({'query': query, 'size': size, 'layout': layout, 'round': round_id,
                                 'checks': checks, 'startup': by_stage['startup'][0],
                                 'steps': step_rows, 'memory': by_stage['memory'], 'retained': retained})
            print(label, f'{checks} correctness checks pass', 'auto builds',
                  sum(s['samples']['auto']['route'] == 'build' for s in step_rows), 'of', len(steps), flush=True)
    (args.output / 'summary.json').write_text(json.dumps({'binary-sha256': sha(args.binary), 'rounds': args.rounds,
        'cycles': args.cycles, 'fixtures': args.fixtures, 'queries': args.queries, 'observations': observations}, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('binary', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--fixtures', nargs='+', type=fixture, default=[(128, 'balanced'), (1024, 'balanced')])
    p.add_argument('--queries', nargs='+', choices=QUERIES, default=QUERIES)
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--cycles', type=int, default=4)
    args = p.parse_args()
    assert args.cycles >= 2
    run(args)
