#!/usr/bin/env python3
import argparse,json,math,statistics as st
from pathlib import Path
def ms(x):return f'{x/1e6:.3f}'
def kib(x):return f'{x/1024:.1f}'
def mib(x):return f'{x/2**20:.2f}'
def p99(xs):return sorted(xs)[math.ceil(.99*len(xs))-1]
def main():
    p=argparse.ArgumentParser();p.add_argument('summary',type=Path);a=p.parse_args()
    runs=json.loads(a.summary.read_text())['runs']
    print('| Storage / scope | Engine | Processes | Service (ms) | Startup (ms) | Startup allocated (MiB) | Fresh q total (ms) | Whole checked trace (ms) | Writer median/p99 (ms) | File size (MiB) |')
    print('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for k in ('memory-plain','disk-plain','memory-filtered','disk-filtered'):
        for e in ('m77','m78'):
            rs=[r for r in runs if (r['kind'],r['engine'])==(k,e)]
            if not rs:continue
            med=lambda f:st.median(f(r) for r in rs)
            ps=[p for r in rs for p in r['polls'] if p['scored?']];ws=[p['write-ns'] for p in ps]
            print('|',k,'|',e,'|',len(rs),'|',ms(med(lambda r:sum(p['service-ns'] for p in r['polls'] if p['scored?']))),'|',
                  ms(med(lambda r:r['startup']['startup-ns'])),'|',mib(med(lambda r:r['startup']['allocated-bytes'])),'|',
                  ms(med(lambda r:sum(p['fresh-ns'] for p in r['polls'] if p['scored?']))),'|',ms(med(lambda r:r['done']['elapsed-ns'])),'|',
                  ms(st.median(ws)),'/',ms(p99(ws)),'|',mib(med(lambda r:r['disk_bytes'])),'|')
    print('\n| Storage / scope | Engine | Phase | Refresh (ms) | Allocation (KiB) | Fresh q (ms) | Mode |')
    print('| --- | --- | --- | ---: | ---: | ---: | --- |')
    for k in ('memory-plain','disk-plain','memory-filtered','disk-filtered'):
        for e in ('m77','m78'):
            ps=[p for r in runs if (r['kind'],r['engine'])==(k,e) for p in r['polls'] if p['scored?']]
            for phase in dict.fromkeys(p['phase'] for p in ps):
                qs=[p for p in ps if p['phase']==phase]
                print('|',k,'|',e,'|',phase,'|',ms(st.median(p['refresh-ns'] for p in qs)),'|',kib(st.median(p['refresh-bytes'] for p in qs)),'|',ms(st.median(p['fresh-ns'] for p in qs)),'|',', '.join(sorted({str(p['mode']) for p in qs})),'|')
if __name__=='__main__':main()
