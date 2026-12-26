#!/usr/bin/env python3
import argparse,json,math,statistics as st
from pathlib import Path
def ms(x):return f'{x/1e6:.3f}'
def mib(x):return f'{x/2**20:.2f}'
def p99(xs):return sorted(xs)[math.ceil(.99*len(xs))-1]
def table(data):
    runs=data['runs']
    print('| Scope | Readers | Engine | Processes | Startup (ms) | Write total (ms) | Write median/p99 (ms) | Refresh total (ms) | Max exact history (MiB) | Max summary IDs | Active summary readers | Query cache entries / logical weight | Policy cache entries / logical weight |')
    print('| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |')
    for shape,n in sorted({(r['shape'],r['readers']) for r in runs}):
        for e in ('m78','m79'):
            rs=[r for r in runs if (r['shape'],r['readers'],r['engine'])==(shape,n,e)]
            if not rs:continue
            med=lambda f:st.median(f(r) for r in rs)
            ws=[w['write-ns'] for r in rs for w in r['writes']]
            print('|',shape,'|',n,'|',e,'|',len(rs),'|',ms(med(lambda r:r['startup']['wall-ns'])),'|',ms(med(lambda r:sum(w['write-ns'] for w in r['writes']))),'|',
                  ms(st.median(ws)),'/',ms(p99(ws)),'|',ms(med(lambda r:sum(rf['refresh-ns'] for rf in r['refresh']))),'|',
                  mib(max(h['bytes'] for r in rs for h in r['history'])),'|',max(h['ids'] for r in rs for h in r['history']),'|',
                  ', '.join(str(r['history'][0].get('summary-readers')) for r in rs),'|',
                  ', '.join(f"{r['cache'][0]['entries']} / {r['cache'][0].get('logical-weight')}" for r in rs),'|',
                  ', '.join(f"{r['cache'][0]['policy-entries']} / {r['cache'][0].get('policy-weight')}" for r in rs),'|')
    if any(r['memory'] for r in runs):
        print('\n| Scope | Readers | Engine | Peak physical (MiB) | Loaded / active / final / released collected heap (MiB) | Active above loaded (MiB) |')
        print('| --- | ---: | --- | ---: | --- | ---: |')
        for r in runs:
            pts={p['phase']:p for p in r['memory']};heap=lambda phase:pts[phase+'-gc']['heap-in-use']
            peak=max(r['sampled']['peak_physical_footprint_bytes'],max(p['physical-bytes'] for p in r['memory']))
            print('|',r['shape'],'|',r['readers'],'|',r['engine'],'|',mib(peak),'|',' / '.join(mib(heap(p)) for p in ('loaded','active','final','released')),'|',mib(heap('active')-heap('loaded')),'|')
def main():
    p=argparse.ArgumentParser();p.add_argument('summaries',nargs='+',type=Path);a=p.parse_args()
    for path in a.summaries:
        data=json.loads(path.read_text());print(f"\n### {data['suite']}\n");table(data)
if __name__=='__main__':main()
