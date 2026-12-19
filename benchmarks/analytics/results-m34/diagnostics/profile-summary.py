from pathlib import Path
import sys, re, statistics
from collections import defaultdict

for p in map(Path, sys.argv[1:]):
    data = defaultdict(lambda: defaultdict(list))
    for line in p.read_text().splitlines():
        if ':phase :profile' not in line or ':source :sealed' not in line:
            continue
        shape = re.search(r':shape :([\w-]+)', line)[1]
        duration = int(re.search(r':ns (\d+)', line)[1])
        stages = {name: int(ns) for name, ns in re.findall(r':([\w-]+) (\d+)', line.split(':stages ')[1])}
        data[shape]['total'].append(duration / 1e6)
        for k, v in stages.items():
            data[shape][k].append(v / 1e6)
    print(p.name)
    names = ['total', 'search-candidates', 'query-fields', 'borrow-checked-base',
             'collect-replacements', 'derive-patches', 'prepare-pages', 'plan',
             'branch-leaves', 'access-plan', 'aggregate']
    for stage in sorted(set().union(*(set(r) for r in data.values())) - set(names)):
        names.append(stage)
    print('| Shape | ' + ' | '.join(names) + ' |')
    print('|---' + '|---:' * len(names) + '|')
    for shape, stages in sorted(data.items()):
        vals = [f'{statistics.median(stages[k]):.3f}' if k in stages else '—' for k in names]
        print('| ' + ' | '.join([shape, *vals]) + ' |')
