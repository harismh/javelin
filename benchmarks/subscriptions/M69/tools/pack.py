#!/usr/bin/env python3
"""Verify frozen M69 source/build identities and preserve numeric evidence."""
import argparse
import gzip
import json
from pathlib import Path
import platform
import subprocess
import tarfile
from score import ROOT,M68,COMMIT,m67,m53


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


def archive_studies(scratch,evidence,identities):
    studies=[]
    for directory in sorted(scratch.iterdir()):
        path=directory/'summary.json'
        if not path.is_file():continue
        raw=path.read_bytes();data=json.loads(raw);assert data['runs']
        assert data['binaries']==identities[data['suite']],(data['suite'],data['binaries'])
        (evidence/f'{directory.name}.json.gz').write_bytes(gzip.compress(raw,mtime=0));studies.append(directory)
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for directory in studies:
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith(('.memory.json','.memory.csv.gz'))):
                    archive.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False,filter=clean_member)
    print('Archived',len(studies),'studies')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path);a=p.parse_args();scratch,evidence=a.scratch,a.evidence
    evidence.mkdir(parents=True,exist_ok=True);old=scratch/'baseline-source/src';new=scratch/'final-source/src';pilot=scratch/'pilot-source/src'
    m67.m64.verify_source(old,M68/'source-m68.sha256');prior=json.loads((M68/'build.json').read_text())
    assert m53.sha(ROOT/'target/jank/m68/sol/final-build/m67-bench')==prior['m68-build']['binaries']['m67-bench']
    (evidence/'source-m68.sha256').write_bytes((M68/'source-m68.sha256').read_bytes())
    for tag,source in [('m69',new),('m69-pilot',pilot)]:
        actual=records(source,source.rglob('*.jank'));expected={l.split(maxsplit=1)[1]:l.split(maxsplit=1)[0] for l in (evidence/f'source-{tag}.sha256').read_text().splitlines()};assert actual==expected
    freeze=scratch.parent/'coord/final-source.sha256'
    for l in freeze.read_text().splitlines():
        digest,path=l.split(maxsplit=1);assert m53.sha(scratch/'final-source'/path)==digest,path
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==prior['dlmdb-sha256']
    tools=[p for p in Path(__file__).resolve().parent.rglob('*') if p.is_file() and p.suffix in ('.py','.jank','.sh')]
    tools.extend(ROOT/l.split(maxsplit=1)[1] for l in (M68/'tools.sha256').read_text().splitlines());manifest(evidence/'tools.sha256',records(ROOT,set(tools)))
    baseline=build_record(scratch/'baseline-build',evidence,'m68','m69-bench');candidate=build_record(scratch/'final-build',evidence,'m69','m69-bench');pilotbuild=build_record(scratch/'pilot-build',evidence,'pilot','m69-bench')
    meta={'base-commit':COMMIT,'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores, 24 GiB memory','optimization':'-O 3',
          'jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),'dlmdb-sha256':prior['dlmdb-sha256'],
          'm68':baseline,'m69':candidate,'m69-pilot':pilotbuild,
          'source-manifests':{e:m53.sha(evidence/f'source-{e}.sha256') for e in ('m68','m69','m69-pilot')},'tools-manifest-sha256':m53.sha(evidence/'tools.sha256')}
    write_json(evidence/'build.json',meta)
    pair={'m68':baseline['binary_sha256'],'m69':candidate['binary_sha256']}
    archive_studies(scratch,evidence,{**{k:pair for k in ('timing','push','memory')},'pilot':{'m68':baseline['binary_sha256'],'m69-pilot':pilotbuild['binary_sha256']}})


if __name__=='__main__':main()
