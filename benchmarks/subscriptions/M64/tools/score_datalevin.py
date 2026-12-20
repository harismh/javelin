#!/usr/bin/env python3
"""Replay the identical native/JVM disk fixtures and validate outcomes across engines."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
from score import ROOT, m53, m62, SIZES, KINDS

COMMIT = 'cf77b26ea5c80812fe46612b1606043a3749dd71'


def validate(rows, native, cycles):
    done = m53.stage(rows, 'done')
    polls, writes, steps = [m53.stage(rows, x) for x in ('poll', 'write', 'step')]
    n = native['done']['readers']
    assert done == [dict(stage='done', steps=15*cycles, readers=n, writes=len(writes))]
    assert len(polls) == n * 15 * cycles and len(steps) == 15 * cycles
    assert [(p['i'],p['reader'],p['kind'],p['phase'],p['changed?'],p['added-count'],p['removed-count']) for p in polls] == [
        (p['step'],p['reader'],p['kind'],p['phase'],p['changed?'],p['added-count'],p['removed-count']) for p in native['polls']]
    assert [(w['i'],w['ordinal'],w['facts']) for w in writes] == [(w['step'],w['ordinal'],w['facts']) for w in native['writes']]
    for step in steps:
        ps = [p for p in polls if p['i'] == step['i']]
        ws = [w for w in writes if w['i'] == step['i']]
        assert step['writes'] == len(ws) and len(ps) == n
        assert step['phase'] == native['steps'][step['i']]['phase']
        assert step['write-ns'] == sum(w['write-ns'] for w in ws)
        assert step['read-ns'] == sum(p['poll-ns'] for p in ps)
        assert step['report-ns'] == sum(p['report-ns'] for p in ps)
        assert step['service-ns'] == step['write-ns'] + step['read-ns']
        assert step['report-service-ns'] == step['service-ns'] + step['report-ns']
    return dict(done=done[0], startup=m53.stage(rows,'startup'), polls=polls, writes=writes, steps=steps)



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('binary', type=Path)
    ap.add_argument('datalevin', type=Path)
    ap.add_argument('disk_summary', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--rounds', type=int, default=2)
    ap.add_argument('--sizes', type=int, nargs='+', choices=SIZES, default=SIZES)
    ap.add_argument('--kinds', nargs='+', choices=KINDS, default=KINDS)
    a = ap.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    checkout = a.datalevin.resolve()
    commit = subprocess.check_output(['git','-C',checkout,'rev-parse','HEAD'], text=True).strip()
    assert commit == COMMIT
    assert not subprocess.check_output(['git','-C',checkout,'diff','--stat','--','src'],text=True).strip()
    native = json.loads(a.disk_summary.read_text())['runs']
    cases = [(n,k) for n in a.sizes for k in a.kinds]
    replays = {}
    for n,k in cases:
        match = next(r for r in native if r['posts']==n and r['kind']==k and r['storage']=='disk')
        cycles = match['done']['cycles']
        path = (a.output/f'replay-{n}-{k}.ednl').resolve()
        with path.open('x') as out:
            subprocess.run([str(a.binary.resolve()),'replay',k,str(n),str(cycles),'timing','memory'],
                           stdout=out,check=True,timeout=120)
        replays[(n,k)] = (path,cycles,match)
    driver = Path(__file__).with_name('poll_datalevin.clj').resolve()
    records = []
    for i in range(a.rounds):
        for n,k in cases if i%2==0 else reversed(cases):
            replay,cycles,match = replays[(n,k)]
            label = f'datalevin-disk-{n}-{k}-{i}'
            prefix = a.output/label
            start = time.monotonic()
            with tempfile.TemporaryDirectory(prefix='dlv-',dir=a.output) as directory:
                cmd = ['/bin/sh','-c','cd "$1"; shift; exec "$@"','m64-dlv',checkout,
                       'clojure','-J-Xmx5g','-M:dev',driver,replay,Path(directory).resolve()]
                rows = m53.run_native(prefix,cmd,timeout=360)
            row = validate(rows,match,cycles)
            row.update(posts=n,kind=k,round=i,wall_seconds=time.monotonic()-start)
            records.append(row)
            print(label,'verified',len(row['writes']),'writes',len(row['polls']),'polls',flush=True)
        (a.output/'round.json').write_text(json.dumps(records,indent=2)+'\n')
    result = {'commit':commit,'java':subprocess.check_output(['java','-version'],stderr=subprocess.STDOUT,text=True).strip(),
              'driver-sha256':m53.sha(driver),'replay-sha256':{str(k):m53.sha(v[0]) for k,v in replays.items()},
              'binary-sha256':m53.sha(a.binary),'runs':records}
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    main()
