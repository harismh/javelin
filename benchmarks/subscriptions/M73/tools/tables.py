#!/usr/bin/env python3
"""Render paired native service, per-phase refresh and collected heap tables."""
import argparse
import json
import math
import statistics as st
from pathlib import Path


def ms(x):return f'{x/1e6:.3f}'
def kib(x):return f'{x/1024:.1f}'
def mib(x):return f'{x/2**20:.2f}'
def p99(xs):return sorted(xs)[math.ceil(.99*len(xs))-1]
def scored(r):return [p for p in r['polls'] if p['scored?']]


def read(path):
    return json.loads(path.read_text())


def groups(runs,engine_order):
    for key in sorted({(r.get('kind',r.get('shape')),r['posts']) for r in runs}):
        yield key,[[r for r in runs if (r.get('kind',r.get('shape')),r['posts'])==key and r['engine']==e] for e in engine_order]


def pair(g,f,fmt=ms):return ' / '.join(fmt(st.median(f(r) for r in rs)) for rs in g)


def table(data):
    runs=data['runs'];engines=sorted(data['binaries']);assert len(engines)==2;mode=runs[0]['mode']
    print(f"Values are {' / '.join(engines).upper()}.\n")
    print('| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for (kind,n),g in groups(runs,engines):
        write=[]
        for rs in g:
            ps=[p['write-ns'] for r in rs for p in scored(r)]
            write.append(f'{ms(st.median(ps))} / {ms(p99(ps))}')
        print('|',kind,'|',n,'|',len(g[0]),'|',sum(len(scored(r)) for r in g[0]),'|',
              pair(g,lambda r:sum(p['service-ns'] for p in scored(r))),'|',
              pair(g,lambda r:sum(p['fresh-ns'] for p in scored(r))),'|',
              pair(g,lambda r:r['startup'].get('startup-ns',r['startup'].get('setup-ns'))+r['startup']['listen-ns']),'|',
              pair(g,lambda r:r['startup'].get('allocated-bytes',r['startup'].get('setup-bytes')),mib),'|',
              pair(g,lambda r:r.get('whole_ns',r['done'].get('elapsed-ns'))),'|',', '.join(write),'|')
    print('\n| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |')
    print('| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |')
    for (kind,n),g in groups(runs,engines):
        for phase in dict.fromkeys(p['phase'] for p in scored(g[0][0])):
            if mode=='push' and not any(p['delivery-ns']>0 for r in g[0] for p in scored(r) if p['phase']==phase):continue
            ps=[[p for r in rs for p in scored(r) if p['phase']==phase] for rs in g]
            clock='refresh-ns' if mode=='manual' else 'delivery-ns';allocation='refresh-bytes' if mode=='manual' else 'interaction-bytes'
            col=lambda k,fmt:' / '.join(fmt(st.median(p[k] for p in xs)) for xs in ps)
            print('|',kind,'|',n,'|',phase,'|',col(clock,ms),'|',' / '.join(ms(p99([p[clock] for p in xs])) for xs in ps),'|',
                  col(allocation,kib),'|',col('fresh-ns',ms),'|',' / '.join(','.join(sorted({str(p['mode']) for p in xs})) for xs in ps),'|')
    print('\n| Workload | Size | First engine process service (ms) | Second engine process service (ms) |')
    print('| --- | ---: | --- | --- |')
    for (kind,n),g in groups(runs,engines):
        print('|',kind,'|',n,'|',' | '.join(', '.join(ms(sum(p['service-ns'] for p in scored(r))) for r in sorted(rs,key=lambda r:r['round'])) for rs in g),'|')
    if any(r['memory'] for r in runs):
        print('\nAll heap and physical numbers are MiB.\n')
        print('| Workload | Size | Loaded heap | Active heap | Active minus loaded | Final heap | Released heap | Peak physical |')
        print('| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
        for (kind,n),g in groups(runs,engines):
            heap=lambda r,p:next(x['heap-in-use'] for x in r['memory'] if x['phase']==p+'-gc')
            peak=lambda r:max(r['sampled']['peak_physical_footprint_bytes'],max(p['physical-bytes'] for p in r['memory']))
            metrics=[lambda r:heap(r,'loaded'),lambda r:heap(r,'active'),lambda r:heap(r,'active')-heap(r,'loaded'),
                     lambda r:heap(r,'final'),lambda r:heap(r,'released'),peak]
            print('|',kind,'|',n,'|',' | '.join(pair(g,f,mib) for f in metrics),'|')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('summaries',nargs='+',type=Path);a=p.parse_args()
    for path in a.summaries:
        data=read(path);print(f"\n### {data['suite']}\n");table(data)


if __name__=='__main__':main()
