"""Recompute medians and actual grouped/forward access from raw cohort logs."""
from collections import defaultdict
from pathlib import Path
import re
import statistics
import sys

for path in map(Path, sys.argv[1:]):
    data, routes = defaultdict(list), {}
    for line in path.read_text().splitlines():
        if ':phase :sample' in line or ':phase :trace' in line:
            size = re.search(r':size ([^, }]+)', line)[1]
            mode = re.search(r':(?:shape|route) :([\w-]+)', line)[1]
            if ':phase :sample' in line:
                data[size, mode].append(int(re.search(r':ns (\d+)', line)[1]) / 1e6)
            else:
                m = re.search(r':method :([\w-]+)', line)
                routes[size, mode] = m[1] if m else '—'
    assert '{:phase :passed}' in path.read_text(), path
    print(path.name)
    print('| Candidates | Mode | Observations | Median ms | Actual traced method |')
    print('|---:|---|---:|---:|---|')
    for (size, mode), samples in data.items():
        print(f'| {size} | {mode} | {len(samples)} | {statistics.median(samples):.3f} | {routes.get((size, mode), "—")} |')
