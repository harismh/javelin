#!/usr/bin/env python3
import argparse,json,math,statistics as st
from pathlib import Path

def ms(x):return f'{x/1e6:.3f}'
def mib(x):return f'{x/2**20:.2f}'
def p99(xs):return sorted(xs)[math.ceil(.99*len(xs))-1]
def main():
    p=argparse.ArgumentParser();p.add_argument('summary',type=Path);a=p.parse_args()
    runs=json.loads(a.summary.read_text())['runs']
    print('| Shape | Listeners | Engine | Pairs | Startup (ms) | Noise writer total (ms) | Noise writer median/p99 (ms) | Paced interval (ms) | Allocated during noise (MiB) | Readers with advanced revision | Visible last entry (ms) | Policy last entry (ms) |')
    print('| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |')
    for shape,n in sorted({(r['shape'],r['readers']) for r in runs}):
        for e in ('m76','m77'):
            rs=[r for r in runs if (r['shape'],r['readers'],r['engine'])==(shape,n,e)]
            med=lambda f:st.median(f(r) for r in rs)
            ws=[w['write-ns'] for r in rs for w in r['writes'] if w['phase']=='noise']
            print('|',shape,'|',n,'|',e,'|',len(rs),'|',ms(med(lambda r:r['done']['startup-ns'])),'|',
                  ms(med(lambda r:sum(w['write-ns'] for w in r['writes'] if w['phase']=='noise'))),'|',ms(st.median(ws)),'/',ms(p99(ws)),'|',
                  ms(med(lambda r:r['noise']['elapsed-ns'])),'|',mib(med(lambda r:r['noise']['allocated-bytes'])),'|',
                  ', '.join(str(r['noise']['advanced-readers']) for r in rs),'|',ms(med(lambda r:r['barriers'][0]['last-ns'])),'|',
                  ms(med(lambda r:r['barriers'][1]['last-ns'])) if shape=='filtered' else '—','|')
if __name__=='__main__':main()
