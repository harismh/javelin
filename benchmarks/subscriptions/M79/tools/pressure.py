#!/usr/bin/env python3
"""Actual broad-query pressure and extra writer-only sensitivity."""
import argparse
import json
from pathlib import Path
import score


def broad(binary,out,engine):
    prefix=out/engine;score.common.m67.m62.sampler.run(prefix,[binary.resolve(),8192,32])
    sampled=score.common.m67.m62.sampler.validate_memory(prefix)
    stage=lambda k:score.common.m53.stage(score.common.m67.read_rows(prefix.with_suffix('.ednl')),k)
    done,=stage('done');startup,=stage('startup');cache=stage('cache');writes=stage('write');refresh=stage('refresh');history,=stage('history')
    assert done['posts']==8192 and done['readers']==32 and len(refresh)==32 and len(writes)==1
    assert [x['phase'] for x in cache]==['active','final','closed'] and cache[-1]['entries']==0 and history['bytes']==0
    assert cache[0]['entries']==32 if engine=='m78-pressure' else 0<cache[0]['entries']<32
    if engine=='m79-pressure':assert 0<cache[0]['logical-weight']<=1048576 and cache[-1]['logical-weight']==0
    print(engine,'cache entries',cache[0]['entries'],'weight',cache[0]['logical-weight'],'peak',sampled['peak_physical_footprint_bytes'],flush=True)
    return dict(engine=engine,done=done,startup=startup,cache=cache,writes=writes,refresh=refresh,history=history,memory=stage('memory'),sampled=sampled)


def main():
    p=argparse.ArgumentParser()
    for k in ('baseline','candidate','output'):p.add_argument(k,type=Path)
    p.add_argument('--idle',action='store_true');a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    binaries={'m78':a.baseline,'m79':a.candidate} if a.idle else {'m78-pressure':a.baseline,'m79-pressure':a.candidate}
    runs=[]
    if a.idle:
        for r in range(4):
            for e in score.common.m67.m62.rotate(tuple(binaries),r):
                runs.append(score.measure(binaries[e],a.output,e,'plain',8192,0,16,'timing',r))
    else:
        for e,b in binaries.items():runs.append(broad(b,a.output,e))
    (a.output/'summary.json').write_text(json.dumps(dict(suite='idle-sensitivity' if a.idle else 'broad-pressure',
                                                binaries={k:score.common.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')
if __name__=='__main__':main()
