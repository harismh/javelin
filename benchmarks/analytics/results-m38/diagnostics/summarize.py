#!/usr/bin/env python3
"""Verify and summarize nested load stage profiles of the original fixture."""
import argparse
from collections import defaultdict
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def field(line, key):
    match = re.search(rf':{key} ([^, }}\]]+)', line)
    return match.group(1) if match else None


def read(path, size):
    lines = path.read_text().splitlines()
    assert lines[-1] == f'{{:phase :passed, :rows {size}}}', path
    events = defaultdict(list)
    graph = []
    for line in lines[:-1]:
        if field(line, 'phase') == ':graph-work':
            graph.append((field(line, 'method'), int(field(line, 'inserted')), int(field(line, 'reused'))))
        else:
            stage = field(line, 'stage')
            scope = field(line, 'scope')
            events[scope, stage].append((int(field(line, 'ns')), line))
    expected_credits = sum(1 + e % 4 for e in range(1, size + 1))
    assert len(events[':typed-rows', ':transact']) == (size + expected_credits + 16 + 499) // 500
    assert len(events[':search-rows', ':transact']) == size // 500
    assert len(events[':export', ':columns-export']) == len(events[':fill', ':columns-fill']) == 1
    compactions = [line for _, line in events[':search-rows', ':vector-compact']]
    vector_updates = [line for _, line in events[':search-rows', ':vector-update']]
    nodes = [int(field(line, 'after-nodes')) for line in compactions]
    assert nodes == ([500, 1000] if size == 1000 else [500, 1000, 1500, 2000, 3000, 4000])
    overlay = int(field(vector_updates[-1], 'after-overlay'))
    assert int(field(vector_updates[-1], 'after-nodes')) + overlay == size
    if graph:
        nonempty = [entry for entry in graph if entry[1]]
        assert [inserted + reused for _, inserted, reused in nonempty] == nodes
        assert all(method == ':append-suffix' for method, _, _ in nonempty)
        inserted = sum(n for _, n, _ in graph)
        reused = sum(n for _, _, n in graph)
    else:
        inserted = sum(nodes)
        reused = 0
    load = events[None, ':load']
    assert len(load) == 1
    result = {(scope, stage): sum(ns for ns, _ in values)/1e6 for (scope, stage), values in events.items()}
    result['graph'] = (len(compactions), inserted, reused, nodes[-1], overlay)
    result['residual'] = result[None, ':load'] - sum(result[k] for k in (
        (':typed-rows', ':transact'), (':export', ':columns-export'),
        (':fill', ':columns-fill'), (':search-rows', ':transact')))
    assert result['residual'] >= 0
    return result


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--directory', type=Path, default=HERE)
args = parser.parse_args()
for size in (1000, 5000):
    labels = ('m37', 'search-only', 'm38')
    arms = [read(args.directory / f'{name}-load-{size}.edn', size) for name in labels]
    print(f'\n{size:,} films, one nested profile per arm')
    print('| Stage | M37 ms | Search-only ms | M38 ms |')
    print('|---|---:|---:|---:|')
    stages = (
        ('Total load', (None, ':load')),
        ('Temporary typed transactions', (':typed-rows', ':transact')),
        ('↳ transaction logic', (':typed-rows', ':apply-tx')),
        ('↳ title index updates', (':typed-rows', ':text-update')),
        ('↳ row and index writes', (':typed-rows', ':persist-rows')),
        ('Column export', (':export', ':columns-export')),
        ('↳ public datoms traversal', (':export', ':datoms')),
        ('↳ column formatting', (':export', ':export-format')),
        ('Transactional typed fill', (':fill', ':columns-fill')),
        ('↳ stage typed files', (':fill', ':typed-stage')),
        ('↳ materialization', (':fill', ':materialize')),
        ('    ↳ title index build', (':fill', ':text-build')),
        ('Search-field transactions', (':search-rows', ':transact')),
        ('↳ document updates', (':search-rows', ':idoc-update')),
        ('↳ vector update', (':search-rows', ':vector-update')),
        ('    ↳ graph compaction', (':search-rows', ':vector-compact')),
        ('↳ transaction logic', (':search-rows', ':apply-tx')),
        ('↳ row and delta writes', (':search-rows', ':persist-rows')),
        ('↳ WAL enclosing duration', (':search-rows', ':wal-growing')),
        ('Other load work', 'residual'),
    )
    for label, key in stages:
        print('| ' + ' | '.join([label, *(f'{a.get(key, 0):.3f}' for a in arms)]) + ' |')
    print('\n| Graph work | M37 | Search-only | M38 |')
    print('|---|---:|---:|---:|')
    for i, label in enumerate(('Compactions', 'Inserted nodes', 'Reused nodes', 'Final graph nodes', 'Final exact overlay')):
        print('| ' + ' | '.join([label, *(str(a['graph'][i]) for a in arms)]) + ' |')
