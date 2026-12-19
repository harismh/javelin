#!/usr/bin/env python3
"""Verify the costed-access crossover inventory and summarize all forced arms."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
from statistics import median

HERE = Path(__file__).resolve().parent
FORWARD = r'^\{:phase :(\S+), :case \[:(\S+) (\d+) (\d+)\], :route :(\S+),'
GROUP = r'^\{:phase :(\S+), :candidates (\d+), :filtered\? (true|false), :route :(\S+),'


def top_fields(line, key):
    """Read top-level EDN map fields from a named trace map."""
    offset = line.index(f':{key} {{') + len(key) + 3 if key else 1
    depth = 0
    quoted = False
    escaped = False
    start = offset
    fields = {}
    for i, char in enumerate(line[offset:], offset):
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '{[(':
            depth += 1
        elif char in '}])':
            if depth == 0:
                part = line[start:i].strip()
                if part:
                    name, value = part.split(' ', 1)
                    fields[name] = value
                return fields
            depth -= 1
        elif char == ',' and depth == 0:
            name, value = line[start:i].strip().split(' ', 1)
            fields[name] = value
            start = i + 1
    raise ValueError(f'Unterminated {key}')


def alternatives(trace):
    options = []
    for item in re.findall(r'\{([^{}]+)\}', trace[':alternatives']):
        route = re.search(r':route :(\S+?)(?:,|$)', item)[1]
        work = re.search(r':estimated-work (\d+)', item)
        if ':reason ' not in item and work:
            options.append((int(work[1]), route))
    return options


def read(path, group, mixed=False):
    pattern = GROUP if group else FORWARD
    traces, times, matches = {}, defaultdict(list), defaultdict(set)
    lines = path.read_text().splitlines()
    assert lines[-1] == '{:phase :passed}', path
    for line in lines[:-1]:
        m = re.match(pattern, line)
        if mixed and not m:
            assert re.match(FORWARD if group else GROUP, line), line
            continue
        assert m, line
        assert m.groups()[-1] in ('auto', 'point', 'fields' if group else 'typed-id', 'dense')
        key, route = m.groups()[:-1], m.groups()[-1]
        full = (*key, route)
        if ':iteration ' in line:
            i = int(re.search(r':iteration (\d+)', line)[1])
            ns = int(re.search(r':ns (\d+)', line)[1])
            times[full].append((i, ns))
            if not group:
                matches[key].add(int(re.search(r':matches (\d+)', line)[1]))
        else:
            assert full not in traces
            trace = top_fields(line, 'outer-access' if group else 'trace')
            actual = trace[':route'][1:]
            planned = trace[':planned-route'][1:]
            assert int(trace[':actual-rows']) >= 0
            assert 0 <= int(trace[':setup-ns']) <= int(trace[':elapsed-ns'])
            if not group and route != 'auto':
                expected = {'point': 'point-forward', 'typed-id': 'typed-id-forward', 'dense': 'dense-forward'}
                assert actual == expected[route], trace
            if route == 'auto':
                legal = alternatives(trace)
                assert legal
                assert planned == min(legal, key=lambda option: option[0])[1], trace
                if not group:
                    assert actual == planned, trace
            traces[full] = (actual, planned)
    assert set(times) == set(traces)
    for rows in times.values():
        assert sorted(i for i, _ in rows) == list(range(12))
        assert all(ns > 0 for _, ns in rows)
    for key, n in matches.items():
        assert len(n) == 1, key
    return times, traces


def summarize(path, group, followup=False):
    times, traces = read(path, group, followup)
    cases = {key[:-1] for key in times}
    phases = ('sealed', 'child-edit', 'root-edit', 'high-fanout') if group else (
        'sealed', 'fixed-edit', 'pooled-edit', 'many-edits')
    if followup:
        expected = {('root-edit', '384', 'true'), ('high-fanout', '384', 'true')} if group else {
            ('fixed-edit', 'compact', '5000', '30'),
            ('fixed-edit', 'scattered', '1024', '30'),
            ('pooled-edit', 'compact', '384', '30'),
        }
        assert cases == expected
    else:
        assert len(cases) == (48 if group else 100)
        assert {k[0] for k in cases} == set(phases)
    print(f'\n{path.name} — {sum(map(len, times.values()))} checked observations')
    forced = ('point', 'fields') if group else ('point', 'typed-id', 'dense')
    print('| Phase | Case | ' + ' | '.join(r + ' ms' for r in forced) + ' | Auto ms | Auto route | Auto/best |')
    print('|---|---|' + '---:|' * (len(forced) + 1) + '---|---:|')
    ratios, misses = [], []
    for phase in phases:
        for key in sorted((k for k in cases if k[0] == phase),
                          key=lambda k: (int(k[1]), k[2]) if group else (k[1], int(k[2]), int(k[3]))):
            required = set(forced) | {'auto'}
            if not group and key[1] == 'scattered' and int(key[2]) < 625:
                required.remove('dense')
            assert {k[-1] for k in times if k[:-1] == key} == required
            values = {r: median(ns for _, ns in times[(*key, r)]) / 1e6 for r in required}
            fastest = min((r for r in required if r != 'auto'), key=values.get)
            ratio = values['auto'] / values[fastest]
            actual = traces[(*key, 'auto')][0]
            ratios.append(ratio)
            if ratio > 1.20:
                misses.append((ratio, key, actual, traces[(*key, fastest)][0], values))
            label = (' '.join(key[1:])).replace(' true', ' filtered').replace(' false', ' count-only')
            data = [f'{values[r]:.3f}' if r in values else '—' for r in forced]
            print('| ' + ' | '.join([phase, label, *data, f'{values["auto"]:.3f}', actual, f'{ratio:.2f}×']) + ' |')
    print(f'\nAuto within 20% of best forced median in {sum(r <= 1.2 for r in ratios)}/{len(ratios)} cases.')
    for ratio, key, actual, best, values in sorted(misses, reverse=True):
        print(f'{ratio:.2f}× {key}, auto {actual}, fastest {best}, '
              + ', '.join(f'{r}={v:.3f}ms' for r, v in values.items()))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--directory', type=Path, default=HERE)
args = parser.parse_args()
summarize(args.directory / 'forward-crossover.edn', False)
summarize(args.directory / 'group-crossover.edn', True)
followup = args.directory / 'idle-followup.edn'
if followup.exists():
    summarize(followup, False, True)
    summarize(followup, True, True)
original = args.directory / 'original-routes.edn'
if original.exists():
    lines = original.read_text().splitlines()
    assert lines[-1] == '{:phase :passed, :rows 5000}'
    records = [top_fields(line, None) for line in lines[:-1]]
    assert len(records) == 38
    shapes = {r[':shape'] for r in records}
    assert len(shapes) == 19
    print('\nOriginal fixture — 38 measured oracle checks')
    for phase in (':sealed', ':updated'):
        phase_records = {r[':shape']: r for r in records if r[':phase'] == phase}
        assert set(phase_records) == shapes
        print(f'\n{phase[1:]} routes')
        for shape, row in sorted(phase_records.items()):
            assert int(row[':result-size']) >= 0
            assert int(row[':elapsed-ns']) > 0
            print(f"{shape[1:]} {row[':route'][1:]} {row[':result-size']} rows")
        assert phase_records[':doc-small-forward'][':route'] == ':typed-id-forward'
group_control = args.directory / 'original-group-control.edn'
if group_control.exists():
    lines = group_control.read_text().splitlines()
    assert lines[-1] == '{:phase :passed, :rows 5000}'
    traces, times = {}, defaultdict(list)
    for line in lines[:-1]:
        row = top_fields(line, None)
        key = row[':phase'], row[':shape'], row[':route']
        if ':iteration' in row:
            times[key].append((int(row[':iteration']), int(row[':ns'])))
        else:
            leaf = re.search(r':method :(point-probe|fused-dense-block|index-probe|block-scan)', row[':trace'])
            assert leaf
            traces[key] = leaf[1]
    expected = {(p, s, r) for p in (':sealed', ':updated') for s in (':doc-small-group', ':doc-broad-group')
                for r in (':auto', ':probe', ':scan')}
    assert set(traces) == set(times) == expected
    print('\nOriginal group access — 144 checked observations')
    for key in sorted(expected):
        assert sorted(i for i, _ in times[key]) == list(range(12))
        assert all(ns > 0 for _, ns in times[key])
        p, s, r = key
        assert traces[key] == ({':probe': 'index-probe', ':scan': 'block-scan'}.get(r)
                               or ('fused-dense-block' if s == ':doc-broad-group' else 'point-probe'))
        print(*(k[1:] for k in key), traces[key], f'{median(ns for _, ns in times[key])/1e6:.3f}ms')
