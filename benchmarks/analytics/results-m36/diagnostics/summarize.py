#!/usr/bin/env python3
"""Verify the alternating typed-candidate controls and summarize timings."""
from collections import defaultdict
import argparse
from pathlib import Path
import re
from statistics import median

HERE = Path(__file__).resolve().parent
SHAPES = (
    'doc-small', 'doc-broad', 'doc-small-forward', 'doc-broad-forward',
    'text-control', 'vector-control', 'text-forward', 'text-doc-broad',
    'text-doc-forward', 'vector-doc-verify', 'vector-doc-small',
)
POINTS = {'doc-small-forward', 'text-forward', 'text-doc-forward'}


def field(line, key):
    match = re.search(rf':{key} ([^, }}\]]+)', line)
    return match.group(1) if match else None


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--directory', type=Path, default=HERE)
args = parser.parse_args()
for size in (1000, 5000):
    lines = (args.directory / f'typed-candidates-{size}.edn').read_text().splitlines()
    timings = defaultdict(list)
    traces = {}
    matches = defaultdict(set)
    assert lines[-1] == f'{{:phase :passed, :rows {size}}}'
    for line in lines[:-1]:
        phase, shape, route = (field(line, key)[1:] for key in ('phase', 'shape', 'route'))
        key = phase, shape, route
        if field(line, 'iteration') is not None:
            timings[key].append((int(field(line, 'iteration')), int(field(line, 'query-ns'))))
            matches[phase, shape].add(int(field(line, 'matches')))
        else:
            assert key not in traces
            traces[key] = line

    expected = {(phase, shape, route)
                for phase in ('sealed', 'updated')
                for shape in SHAPES
                for route in (('typed', 'bindings', 'points') if shape == 'doc-broad-forward'
                              else ('typed', 'bindings'))}
    assert set(timings) == set(traces) == expected
    print(f'\n{size:,} films, {sum(map(len, timings.values()))} checked timing observations')
    print('| Phase | Query | Typed ms | Bindings ms | Forced points ms |')
    print('|---|---|---:|---:|---:|')
    for phase in ('sealed', 'updated'):
        for shape in SHAPES:
            assert len(matches[phase, shape]) == 1
            preferred = traces[phase, shape, 'typed']
            method = 'dense-forward' if shape == 'doc-broad-forward' else (
                'point-forward' if shape in POINTS else 'candidate-relation')
            assert f':actual {{:method :{method}' in preferred and ':projection :typed-slots' in preferred
            if method == 'point-forward':
                assert ':pushed 0' in preferred
            assert ':actual nil' in traces[phase, shape, 'bindings']
            if shape == 'doc-broad-forward':
                assert ':minimum-candidates 513' in preferred and ':pushed 1' in preferred
                assert ':selection {:method :dense-forward' in traces[phase, shape, 'bindings']
                assert ':actual {:method :point-forward' in traces[phase, shape, 'points']
                assert ':pushed 0' in traces[phase, shape, 'points']
            medians = []
            for route in ('typed', 'bindings', 'points'):
                if (phase, shape, route) in expected:
                    rows = timings[phase, shape, route]
                    assert sorted(i for i, _ in rows) == list(range(12))
                    assert all(ns > 0 for _, ns in rows)
                    medians.append(f'{median(ns for _, ns in rows) / 1e6:.3f}')
                else:
                    medians.append('—')
            print('| ' + ' | '.join([phase, shape, *medians]) + ' |')
