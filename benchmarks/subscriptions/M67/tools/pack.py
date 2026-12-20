#!/usr/bin/env python3
"""Verify frozen M67 source/build identities and archive numeric benchmark evidence."""
import argparse
import gzip
import json
from pathlib import Path
import platform
import subprocess
import tarfile
from score import ROOT,M66,COMMIT,m64,m53


def records(base,paths): return {str(p.relative_to(base)):m53.sha(p) for p in sorted(paths)}
def json_write(path,obj): path.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def manifest(path,rows): path.write_text(''.join(f'{v}  {k}\n' for k,v in sorted(rows.items())))


def build_record(build,evidence,name):
    seed=json.loads((build/'seed.json').read_text())
    object_root=next((build/'quick').iterdir());objects=records(object_root,object_root.rglob('*.o'))
    for module,entry in seed['reused'].items():
        assert objects[module.replace('.','/').replace('-','_')+'.o']==entry['object-sha256'],module
    json_write(evidence/f'objects-{name}.json',objects);json_write(evidence/f'seed-{name}.json',seed)
    record=dict(binary_sha256=m53.sha(build/'m67-bench'),seeded_objects=len(seed['reused']),
                changed=seed['changed'],invalidated=seed['invalidated'])
    if (build/'m67-route-probe').exists():record['probe_sha256']=m53.sha(build/'m67-route-probe')
    return record


def member_filter(member):
    member.uid=member.gid=member.mtime=0;member.uname=member.gname='';return member


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path);p.add_argument('m66_build',type=Path);a=p.parse_args()
    scratch,evidence=a.scratch,a.evidence;evidence.mkdir(parents=True,exist_ok=True)
    old=scratch/'baseline-source/src';new=scratch/'final-source/src';pilot=scratch/'pilot-source/src'
    m64.verify_source(old,M66/'source-m66.sha256')
    candidate=records(new,new.rglob('*.jank'));assert candidate==records(ROOT/'src',(ROOT/'src').rglob('*.jank')),'Source changed after snapshot'
    prior=json.loads((M66/'build.json').read_text())
    for n,digest in prior['m66-build']['binaries'].items(): assert m53.sha(a.m66_build/n)==digest,n
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==prior['dlmdb-sha256']
    (evidence/'source-m66.sha256').write_bytes((M66/'source-m66.sha256').read_bytes())
    assert m53.sha(evidence/'source-m66.sha256')==prior['m66-source-manifest-sha256']
    manifest(evidence/'source-m67.sha256',candidate);manifest(evidence/'source-m67-pilot.sha256',records(pilot,pilot.rglob('*.jank')))
    tools=[p for p in Path(__file__).resolve().parent.rglob('*') if p.is_file() and p.suffix in ('.py','.jank','.sh')]
    tools.extend(ROOT/l.split(maxsplit=1)[1] for l in (M66/'tools.sha256').read_text().splitlines())
    manifest(evidence/'tools.sha256',records(ROOT,set(tools)))
    first_source=scratch/'first-cut-source/src'
    first=records(first_source,first_source.rglob('*.jank'))
    assert (evidence/'source-m67-first-cut.sha256').read_text()==''.join(f'{v}  {k}\n' for k,v in sorted(first.items()))
    old_build=build_record(scratch/'baseline-build',evidence,'m66')
    pilot_build=build_record(scratch/'pilot-build',evidence,'pilot')
    first_build=build_record(scratch/'first-cut-build',evidence,'first-cut')
    new_build=build_record(scratch/'final-build',evidence,'m67')
    meta={'baseline-commit':COMMIT,'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores, 24 GiB memory',
          'optimization':'-O 3','jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),
          'dlmdb-sha256':prior['dlmdb-sha256'],'verified-m66-existing-binaries':prior['m66-build']['binaries'],
          'm66-source-manifest-sha256':m53.sha(evidence/'source-m66.sha256'),'m67-source-manifest-sha256':m53.sha(evidence/'source-m67.sha256'),
          'pilot-source-manifest-sha256':m53.sha(evidence/'source-m67-pilot.sha256'),'tools-manifest-sha256':m53.sha(evidence/'tools.sha256'),
          'm66-build':old_build,'m67-pilot-build':pilot_build,'m67-first-cut-build':first_build,'m67-build':new_build,
          'first-cut-source-manifest-sha256':m53.sha(evidence/'source-m67-first-cut.sha256')}
    json_write(evidence/'build.json',meta)
    studies=[]
    for directory in sorted(scratch.iterdir()):
        path=directory/'summary.json'
        if not path.is_file():continue
        raw=path.read_bytes();data=json.loads(raw)
        assert data['runs']
        if data['suite']=='route-diagnostic':
            assert data['binaries']=={'first-cut':first_build['probe_sha256'],'final':new_build['probe_sha256']}
        else:
            assert data['baseline_commit']==COMMIT
            candidate_build=first_build if directory.name=='first-cut-aligned' else new_build
            assert data['binaries']=={'m66':old_build['binary_sha256'],'m67':candidate_build['binary_sha256']}
        (evidence/f'{directory.name}.json.gz').write_bytes(gzip.compress(raw,mtime=0));studies.append(directory)
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for directory in studies:
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith(('.memory.json','.memory.csv.gz'))):
                    archive.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False,filter=member_filter)
    print('Archived',len(studies),'matched studies')


if __name__=='__main__': main()
