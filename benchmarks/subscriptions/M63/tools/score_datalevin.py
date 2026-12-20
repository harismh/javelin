#!/usr/bin/env python3
"""Optional ordinary-query control using the same disk ordered pull trace."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from score import ROOT, m53, m62
metrics = m62.metrics


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('binary', type=Path)
    ap.add_argument('datalevin', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--rounds', type=int, default=3)
    a = ap.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    checkout = a.datalevin.resolve()
    replay = (a.output/'replay.ednl').resolve()
    with replay.open('x') as out:
        subprocess.run([str(a.binary.resolve()), 'replay', 'pull', '1024', '6', 'timing', 'memory'],
                       stdout=out, check=True, timeout=60)
    driver = ROOT / 'benchmarks/subscriptions/M62/tools/poll_datalevin.clj'
    records = []
    for i in range(a.rounds):
        label = f'datalevin-disk-1024-pull-{i}'
        prefix = a.output / label
        with tempfile.TemporaryDirectory(prefix='dlv-', dir=a.output) as directory:
            cmd = ['/bin/sh', '-c', 'cd "$1"; shift; exec "$@"', 'm63-dlv', checkout,
                   'clojure', '-J-Xmx5g', '-M:dev', driver, replay, Path(directory).resolve()]
            rows = m53.run_native(prefix, cmd, timeout=180)
        done = m53.stage(rows, 'done')[0]
        polls, writes = m53.stage(rows, 'poll'), m53.stage(rows, 'write')
        assert done['steps'] == len(polls) == 90 and done['writes'] == len(writes)
        assert [p['i'] for p in polls] == list(range(90))
        assert all(p['write-ns'] == sum(w['write-ns'] for w in writes if p['i'] == w['i']) for p in polls)
        records.append({'round': i, 'done': done, 'startup': m53.stage(rows, 'startup'), 'writes': writes, 'polls': polls})
        print(label, 'verified', len(writes), 'writes', len(polls), 'polls', flush=True)
    commit = subprocess.check_output(['git', '-C', checkout, 'rev-parse', 'HEAD'], text=True).strip()
    dirty = subprocess.check_output(['git', '-C', checkout, 'diff', '--stat', '--', 'src'], text=True).strip()
    assert not dirty
    result = {'commit': commit, 'java': subprocess.check_output(['java', '-version'], stderr=subprocess.STDOUT, text=True).strip(),
              'driver-sha256': m53.sha(driver), 'replay-sha256': m53.sha(replay), 'binary-sha256': m53.sha(a.binary),
              'runs': records, 'poll': metrics([p['poll-ns'] for r in records for p in r['polls']]),
              'write': metrics([w['write-ns'] for r in records for w in r['writes']])}
    (a.output/'summary.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    main()
