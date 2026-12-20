#!/usr/bin/env python3
"""Derive report medians, selected routes and rotation diagnostics from scored JSON."""
import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

ARMS = ('auto', 'incremental', 'rebuild', 'direct', 'prepared')


def load(path):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt') as inp:
        return json.load(inp)


def timing(steps):
    if not steps:
        return None
    return {arm: median(s['samples'][arm]['elapsed-ns'] for s in steps) / 1e6 for arm in ARMS}


def position(round_id, step, arm):
    return (ARMS.index(arm) - (step['round'] + round_id) % len(ARMS)) % len(ARMS)


def point_order(rows):
    points = [(r['round'], s) for r in rows for s in r['steps']
              if s['affected'] == 1 and s['revision-gap'] > 0]
    def delta(step):
        return (step['samples']['auto']['elapsed-ns'] - step['samples']['incremental']['elapsed-ns']) / 1000
    order = {}
    for first, second in [('auto', 'incremental'), ('incremental', 'auto')]:
        values = [delta(s) for r, s in points if position(r, s, first) < position(r, s, second)]
        order[first + '-first'] = {'count': len(values), 'delta-us': median(values)}
    same = []
    for p in range(len(ARMS)):
        a = [s['samples']['auto']['elapsed-ns'] / 1000 for r, s in points if position(r, s, 'auto') == p]
        i = [s['samples']['incremental']['elapsed-ns'] / 1000 for r, s in points if position(r, s, 'incremental') == p]
        same.append({'position': p, 'auto-n': len(a), 'incremental-n': len(i),
                     'delta-us': median(a) - median(i)})
    return {'paired-delta-us': median(delta(s) for _, s in points), **order, 'same-position': same}


def group(rows):
    steps = [s for r in rows for s in r['steps']]
    total = {arm: median(sum(s['samples'][arm]['elapsed-ns'] for s in r['steps']) for r in rows) / 1e6
             for arm in ARMS}
    ratio = median(sum(s['samples']['auto']['elapsed-ns'] for s in r['steps']) /
                   sum(s['samples']['incremental']['elapsed-ns'] for s in r['steps']) for r in rows)
    variants = {
        'point': [s for s in steps if s['affected'] == 1 and s['revision-gap'] > 0],
        'fanout': [s for s in steps if s['affected'] in (8, 9) and s['phase'] in ('category', 'simultaneous', 'gap-four')],
        'zero': [s for s in steps if s['affected'] == 0 and s['revision-gap'] > 0 and s['phase'] not in ('unrelated-bulk', 'tag-bulk')],
        'all-roots': [s for s in steps if s['phase'].startswith('density') and s['affected'] == rows[0]['size']],
        **{phase: [s for s in steps if s['phase'] == phase] for phase in ('unrelated-bulk', 'tag-bulk', 'gap-32', 'gap-33', 'same-revision')}
    }
    cycle_phases = {'support-only', 'category', 'simultaneous', 'owner-remove', 'owner-restore',
                    'repeated-fact', 'net-zero', 'unrelated', 'gap-four'}
    cycle = [s for s in steps if s['phase'] in cycle_phases]
    density = {}
    for step in steps:
        if step['phase'].startswith('density'):
            density.setdefault(step['phase'], []).append(step)
    def details(ss):
        tc = timing(ss)
        work = {arm: median(s['samples'][arm]['discovery'] for s in ss if 'discovery' in s['samples'][arm])
                for arm in ARMS[:2] if any('discovery' in s['samples'][arm] for s in ss)}
        reason = ss[0]['samples']['auto']['reason']
        return {'count': len(ss), 'affected': ss[0]['affected'], 'reason': reason, 'ms': tc,
                'discovery': work,
                'control-miss': (reason == 'sparse' and tc['incremental'] > tc['rebuild']) or
                                (reason == 'dense' and tc['rebuild'] > tc['incremental'])}
    return {'size': rows[0]['size'], 'layout': rows[0]['layout'], 'query': rows[0]['query'],
            'processes': len(rows), 'checks': sum(r['checks'] for r in rows), 'total-ms': total,
            'paired-auto-incremental-ratio': ratio, 'point-order': point_order(rows),
            'routes': Counter(s['samples']['auto']['reason'] for s in steps),
            'variants': {**{k: details(v) for k, v in variants.items() if v},
                         'small-edit': {'count': len(cycle), 'ms': timing(cycle),
                                        'affected-min': min(s['affected'] for s in cycle),
                                        'affected-max': max(s['affected'] for s in cycle),
                                        'routes': Counter(s['samples']['auto']['reason'] for s in cycle)}},
            'density': {k: details(v) for k, v in density.items()},
            'startup-ms': {arm: median(r['startup'][arm + '-ns'] for r in rows) / 1e6 for arm in ARMS},
            'heap-delta-kib': median((r['memory'][1]['heap-in-use'] - r['memory'][0]['heap-in-use']) / 1024 for r in rows)}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('observations', nargs='+', type=Path)
    args = p.parse_args()
    groups = []
    for path in args.observations:
        data = load(path)
        for size, layout in data['fixtures']:
            for query in data['queries']:
                groups.append(group([r for r in data['observations']
                                     if r['size'] == size and r['layout'] == layout and r['query'] == query]))
    print(json.dumps(groups, indent=2))
