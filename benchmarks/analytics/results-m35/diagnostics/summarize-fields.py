"""Recompute field-lease and end-to-end diagnostic medians."""
from collections import defaultdict
from pathlib import Path
import re
from statistics import median
import sys

for path in map(Path, sys.argv[1:]):
    text = path.read_text()
    assert ':phase :passed' in text
    data = defaultdict(list)
    for line in text.splitlines():
        if ':lease-ns' not in line:
            continue
        phase, shape, route = (re.search(rf':{key} :([\w-]+)', line)[1] for key in ('phase', 'shape', 'route'))
        for metric in ('lease-ns', 'query-ns'):
            data[phase, shape, route, metric].append(int(re.search(rf':{metric} (\d+)', line)[1]) / 1e6)
    print(path.name)
    print('| Phase | Shape | Scoped lease ms | Legacy lease ms | Scoped query ms | Legacy query ms |')
    print('|---|---|---:|---:|---:|---:|')
    for phase in ('sealed', 'updated'):
        for shape in ('forward', 'group'):
            series = [data[phase, shape, route, metric] for metric in ('lease-ns', 'query-ns') for route in ('scoped', 'legacy')]
            assert all(len(samples) == 12 for samples in series)
            print('| ' + ' | '.join([phase, shape, *(f'{median(samples):.3f}' for samples in series)]) + ' |')
