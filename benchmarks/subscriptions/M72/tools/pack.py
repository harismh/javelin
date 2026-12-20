#!/usr/bin/env python3
"""Archive verified M72 native sources, build identities and numeric evidence."""
import argparse
import difflib
import gzip
import json
import platform
import subprocess
import tarfile
from pathlib import Path
from score import ROOT,COMMIT,M71,m67,m53


def records(base,paths):return {str(p.relative_to(base)):m53.sha(p) for p in sorted(paths)}
def write_json(path,obj):path.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def manifest(path,rows):path.write_text(''.join(f'{v}  {k}\n' for k,v in sorted(rows.items())))


def source_patch(old,new,evidence):
    paths=sorted({p.relative_to(old) for p in old.rglob('*.jank')}|{p.relative_to(new) for p in new.rglob('*.jank')})
    patch=[]
    for p in paths:
        a,b=old/p,new/p
        if a.is_file() and b.is_file() and a.read_bytes()==b.read_bytes():continue
        patch.extend(difflib.unified_diff(a.read_text().splitlines(keepends=True) if a.is_file() else [],
                     b.read_text().splitlines(keepends=True) if b.is_file() else [],
                     fromfile='a/src/'+str(p) if a.is_file() else '/dev/null',tofile='b/src/'+str(p) if b.is_file() else '/dev/null'))
    (evidence/'m72-source.patch.gz').write_bytes(gzip.compress(''.join(patch).encode(),mtime=0))
    manifest(evidence/'source-m72.sha256',records(new,new.rglob('*.jank')))


def build_record(build,evidence,name):
    seed=json.loads((build/'seed.json').read_text());root=next((build/'quick').iterdir())
    objects=records(root,root.rglob('*.o'))
    for module_name,v in seed['reused'].items():
        assert objects[module_name.replace('.','/').replace('-','_')+'.o']==v['object-sha256'],module_name
    write_json(evidence/f'objects-{name}.json',objects);write_json(evidence/f'seed-{name}.json',seed)
    return dict(binary_sha256=m53.sha(build/'m72-bench'),seeded_objects=len(seed['reused']),
                changed=seed['changed'],invalidated=seed['invalidated'])


def clean_member(member):
    member.uid=member.gid=member.mtime=0;member.uname=member.gname='';return member


def archive(scratch,evidence,identities,names):
    studies=[]
    for name in names:
        directory=scratch/name;raw=(directory/'summary.json').read_bytes()
        data=json.loads(raw)
        assert data['runs'] and data['binaries']==identities and data['baseline_commit']==COMMIT
        (evidence/f'{name}.json.gz').write_bytes(gzip.compress(raw,mtime=0));studies.append(directory)
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as out:
        for directory in studies:
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith(('.memory.json','.memory.csv.gz'))):
                    out.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False,filter=clean_member)
    print('Archived',len(studies),'studies')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path)
    p.add_argument('--studies',nargs='+',default=('timing','push','memory','stress','startup'));a=p.parse_args()
    scratch,evidence=a.scratch,a.evidence;old=scratch/'baseline-source/src';new=scratch/'final-source/src'
    evidence.mkdir(parents=True,exist_ok=True)
    m67.m64.verify_source(old,M71/'source-m71.sha256')
    prior=json.loads((M71/'build.json').read_text());seed=ROOT/'target/jank/m71/sol/final-build/m71-bench'
    assert m53.sha(seed)==prior['m71']['binary_sha256']
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==prior['dlmdb-sha256']
    freeze=scratch.parent/'coord/final-source.sha256'
    for l in freeze.read_text().splitlines():
        digest,path=l.split(maxsplit=1);assert m53.sha(scratch/'final-source'/path)==digest,path
    source_patch(old,new,evidence)
    (evidence/'source-m71.sha256').write_bytes((M71/'source-m71.sha256').read_bytes())
    tools=[p for p in Path(__file__).resolve().parent.rglob('*') if p.is_file() and p.suffix in ('.py','.jank','.sh')]
    tools.extend(ROOT/l.split(maxsplit=1)[1] for l in (M71/'tools.sha256').read_text().splitlines());manifest(evidence/'tools.sha256',records(ROOT,set(tools)))
    baseline=build_record(scratch/'baseline-build',evidence,'m71');candidate=build_record(scratch/'final-build',evidence,'m72')
    meta={'base-commit':COMMIT,'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores, 24 GiB memory','optimization':'-O 3',
          'jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),'dlmdb-sha256':prior['dlmdb-sha256'],
          'm71':baseline,'m72':candidate,'seed-binary-sha256':m53.sha(seed),
          'source-manifests':{e:m53.sha(evidence/f'source-{e}.sha256') for e in ('m71','m72')},
          'tools-manifest-sha256':m53.sha(evidence/'tools.sha256')}
    write_json(evidence/'build.json',meta);archive(scratch,evidence,{'m71':baseline['binary_sha256'],'m72':candidate['binary_sha256']},a.studies)


if __name__=='__main__':main()
