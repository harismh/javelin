#!/usr/bin/env python3
"""Archive verified frozen source, object and numeric evidence for M70 or M71."""
import argparse
import difflib
import gzip
import importlib.util
import json
import platform
import subprocess
import tarfile
from pathlib import Path
from score import ROOT,m67,m53

COMMIT='2f72a7171a61a67827fa6b1a6f19927697f926d2'
STUDIES={'m70':('timing','push','memory'),'m71':('aligned','blocked','idle','scale','scale-blocked','scale-idle')}


def records(base,paths):return {str(p.relative_to(base)):m53.sha(p) for p in sorted(paths)}
def write_json(path,obj):path.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def manifest(path,rows):path.write_text(''.join(f'{v}  {k}\n' for k,v in sorted(rows.items())))


def build_record(build,evidence,name,module):
    seed=json.loads((build/'seed.json').read_text());root=next((build/'quick').iterdir());objects=records(root,root.rglob('*.o'))
    for module_name,v in seed['reused'].items():assert objects[module_name.replace('.','/').replace('-','_')+'.o']==v['object-sha256'],module_name
    write_json(evidence/f'objects-{name}.json',objects);write_json(evidence/f'seed-{name}.json',seed)
    return dict(binary_sha256=m53.sha(build/module),seeded_objects=len(seed['reused']),changed=seed['changed'],invalidated=seed['invalidated'])


def clean_member(member):
    member.uid=member.gid=member.mtime=0;member.uname=member.gname='';return member


def source_patch(old,new,evidence,tag):
    paths=sorted({p.relative_to(old) for p in old.rglob('*.jank')}|{p.relative_to(new) for p in new.rglob('*.jank')})
    patch=[]
    for p in paths:
        a,b=old/p,new/p
        if a.is_file() and b.is_file() and a.read_bytes()==b.read_bytes():continue
        patch.extend(difflib.unified_diff(a.read_text().splitlines(keepends=True) if a.is_file() else [],
                     b.read_text().splitlines(keepends=True) if b.is_file() else [],
                     fromfile='a/src/'+str(p) if a.is_file() else '/dev/null',tofile='b/src/'+str(p) if b.is_file() else '/dev/null'))
    (evidence/f'{tag}-source.patch.gz').write_bytes(gzip.compress(''.join(patch).encode(),mtime=0))
    manifest(evidence/f'source-{tag}.sha256',records(new,new.rglob('*.jank')))


def archive(scratch,evidence,identities,tag):
    studies=[]
    for name in STUDIES[tag]:
        directory=scratch/name;path=directory/'summary.json'
        raw=path.read_bytes();data=json.loads(raw);assert data['runs'] and data['binaries']==identities
        (evidence/f'{name}.json.gz').write_bytes(gzip.compress(raw,mtime=0));studies.append(directory)
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as out:
        for directory in studies:
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith(('.memory.json','.memory.csv.gz'))):
                    out.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False,filter=clean_member)
    print('Archived',len(studies),'studies')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('tag',choices=tuple(STUDIES));a=p.parse_args()
    tag=a.tag;number=int(tag[1:]);prior=f'm{number-1}';root=ROOT/f'benchmarks/subscriptions/M{number}';scratch=ROOT/f'target/jank/{tag}/sol';evidence=root/'evidence'
    old=ROOT/f'target/jank/{prior}/sol/final-source/src';new=scratch/'final-source/src'
    previous=ROOT/f'benchmarks/subscriptions/M{number-1}/evidence';original=ROOT/'target/jank/m69/sol/baseline-source/src'
    evidence.mkdir(parents=True,exist_ok=True)
    m67.m64.verify_source(old,previous/f'source-{prior}.sha256')
    m67.m64.verify_source(original,ROOT/'benchmarks/subscriptions/M69/evidence/source-m68.sha256')
    freeze=scratch.parent/'coord/final-source.sha256'
    for l in freeze.read_text().splitlines():
        digest,path=l.split(maxsplit=1);assert m53.sha(scratch/'final-source'/path)==digest,path
    source_patch(original,new,evidence,tag)
    prior_meta=json.loads((previous/'build.json').read_text())
    assert m53.sha(ROOT/f'target/jank/{prior}/sol/final-build/{prior}-bench')==prior_meta[prior]['binary_sha256']
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==prior_meta['dlmdb-sha256']
    (evidence/f'source-{prior}.sha256').write_bytes((previous/f'source-{prior}.sha256').read_bytes())
    tools=[p for p in (root/'tools').rglob('*') if p.is_file() and p.suffix in ('.py','.jank','.sh')]
    tools.extend(ROOT/l.split(maxsplit=1)[1] for l in (previous/'tools.sha256').read_text().splitlines())
    manifest(evidence/'tools.sha256',records(ROOT,set(tools)))
    baseline=build_record(scratch/'baseline-build',evidence,prior,f'{tag}-bench')
    candidate=build_record(scratch/'final-build',evidence,tag,f'{tag}-bench')
    meta={'base-commit':COMMIT,'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores, 24 GiB memory','optimization':'-O 3',
          'jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),'dlmdb-sha256':prior_meta['dlmdb-sha256'],
          prior:baseline,tag:candidate,'source-manifests':{e:m53.sha(evidence/f'source-{e}.sha256') for e in (prior,tag)},
          'tools-manifest-sha256':m53.sha(evidence/'tools.sha256')}
    write_json(evidence/'build.json',meta);archive(scratch,evidence,{prior:baseline['binary_sha256'],tag:candidate['binary_sha256']},tag)


if __name__=='__main__':main()
