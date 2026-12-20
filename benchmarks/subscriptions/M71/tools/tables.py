#!/usr/bin/env python3
"""Render aligned clocks, burst observations and idle memory samples."""
import argparse
import json
import math
import statistics as st
from pathlib import Path


def ms(x):return f'{x/1e6:.3f}'
def mib(x):return f'{x/2**20:.2f}'
def p99(xs):return sorted(xs)[math.ceil(.99*len(xs))-1]
def load(directory):return json.loads((directory/'summary.json').read_text())['runs']


def aligned(runs):
    print('| Listeners | Engine | Processes | Scored steps/process | Service median (ms) | First entry median (ms) | Median reader entry (ms) | Last entry median/p99 (ms) | Writer median/p99 (ms) | Startup median (ms) | Close median (ms) | Active threads |')
    print('| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for n in sorted({r['readers'] for r in runs}):
        for engine in ('m70','m71'):
            batch=[r for r in runs if r['readers']==n and r['engine']==engine]
            if not batch:continue
            ps=[p for r in batch for p in r['steps'] if p['scored?']]
            svc=[sum(p['service-ns'] for p in r['steps'] if p['scored?']) for r in batch]
            stat=lambda k:f"{ms(st.median(p[k] for p in ps))} / {ms(p99([p[k] for p in ps]))}"
            print('|',n,'|',engine,'|',len(batch),'|',len(ps)//len(batch),'|',ms(st.median(svc)),'|',ms(st.median(p['first-answer-ns'] for p in ps)),'|',ms(st.median(p['median-answer-ns'] for p in ps)),'|',stat('last-answer-ns'),'|',stat('write-ns'),'|',ms(st.median(r['startup']['wall-ns'] for r in batch)),'|',ms(st.median(r['close']['close-ns'] for r in batch)),'|',','.join(str(r['threads']['active']) for r in batch),'|')
    print('\n| Listeners | Engine | Service by process (ms) | Last entry max by process (ms) |')
    print('| ---: | --- | --- | --- |')
    for n in sorted({r['readers'] for r in runs}):
        for engine in ('m70','m71'):
            batch=[r for r in runs if r['readers']==n and r['engine']==engine]
            if not batch:continue
            print('|',n,'|',engine,'|',', '.join(ms(sum(p['service-ns'] for p in r['steps'] if p['scored?'])) for r in batch),'|',', '.join(ms(max(p['last-answer-ns'] for p in r['steps'] if p['scored?'])) for r in batch),'|')


def burst(runs):
    print('| Listeners | Engine | Round | Writes | Callbacks | Writer total (ms) | Write p99 (ms) | Last commit to last peer (ms) | Release to last (ms) | First write to last (ms) |')
    print('| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for r in sorted(runs,key=lambda r:(r['readers'],r['engine'],r['round'])):
        b,=r['burst']
        print('|',r['readers'],'|',r['engine'],'|',r['round'],'|',b['writes'],'|',b['callback-total'],'|',ms(b['write-total-ns']),'|',ms(p99([w['write-ns'] for w in r['writes'] if w['phase']=='burst'])),'|',ms(b['peer-final-lag-ns']),'|',ms(b['release-to-last-ns']),'|',ms(b['first-write-to-last-ns']),'|')


def memory(runs):
    print('| Listeners | Engine | Physical peak (MiB) | Collected heap loaded / active / closed / released (MiB) | Threads loaded / active / closed / restart / restart-closed / released | Restart entry (ms) | Startup / close (ms) |')
    print('| ---: | --- | ---: | ---: | --- | ---: | ---: |')
    for r in runs:
        points={p['phase']:p for p in r['memory']}
        peak=max(r['sampled']['peak_physical_footprint_bytes'],max(p['physical-bytes'] for p in r['memory']))
        threads=' / '.join(str(r['threads'][p]) for p in ('loaded','active','closed','restart-active','restart-closed','released'))
        heap=' / '.join(mib(points[p+'-gc']['heap-in-use']) for p in ('loaded','active','closed','released'))
        print('|',r['readers'],'|',r['engine'],'|',mib(peak),'|',heap,'|',threads,'|',ms(r['restart'][0]['delivery-ns']),'|',ms(r['startup']['wall-ns']),'/',ms(r['close']['close-ns']),'|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);a=p.parse_args()
    print('\n### Aligned\n');aligned(load(a.scratch/'aligned')+load(a.scratch/'scale'))
    print('\n### Blocked\n');burst(load(a.scratch/'blocked')+load(a.scratch/'scale-blocked'))
    print('\n### Idle and release\n');memory(load(a.scratch/'idle')+load(a.scratch/'scale-idle'))


if __name__=='__main__':main()
