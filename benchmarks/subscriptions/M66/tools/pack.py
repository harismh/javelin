#!/usr/bin/env python3
"""Verify frozen native source/build identities and package numeric M66 evidence."""
import argparse
import gzip
import json
from pathlib import Path
import platform
import subprocess
import tarfile
from score import ROOT,M65,COMMIT,m64,m53


def records(base,paths): return {str(p.relative_to(base)):m53.sha(p) for p in sorted(paths)}
def write_json(path,obj): path.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def write_manifest(path,rows): path.write_text(''.join(f'{v}  {k}\n' for k,v in sorted(rows.items())))


def record_build(build,evidence,name,binaries):
    seed=json.loads((build/'seed.json').read_text())
    object_root=next((build/'quick').iterdir());objects=records(object_root,object_root.rglob('*.o'))
    for module,entry in seed['reused'].items():
        assert objects[module.replace('.','/').replace('-','_')+'.o']==entry['object-sha256'],module
    write_json(evidence/f'objects-{name}.json',objects)
    write_json(evidence/f'cache-seed-{name}.json',seed)
    return dict(binaries={n:m53.sha(build/n) for n in binaries},seeded_objects=len(seed['reused']),
                changed_modules=seed['changed'],invalidated_modules=seed['invalidated'])


def archive_member(member):
    member.uid=member.gid=member.mtime=0;member.uname=member.gname=''
    return member


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path);p.add_argument('m65_build',type=Path);a=p.parse_args()
    scratch,evidence=a.scratch,a.evidence;evidence.mkdir(parents=True,exist_ok=True)
    old=scratch/'baseline-source/src';new=scratch/'final-source/src'
    baseline=m64.verify_source(old,M65/'source-m65.sha256')
    candidate=records(new,new.rglob('*.jank'))
    assert candidate==records(ROOT/'src',(ROOT/'src').rglob('*.jank')),'Source changed after snapshot'
    prior=json.loads((M65/'build.json').read_text())
    primary=m53.sha(a.m65_build/'m63-bench');helper=m53.sha(a.m65_build/'m64-bench')
    assert primary==prior['m65-build']['primary-sha256'] and helper==prior['m65-build']['helper-sha256']
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==prior['dlmdb-sha256']
    (evidence/'source-m65.sha256').write_bytes((M65/'source-m65.sha256').read_bytes())
    write_manifest(evidence/'source-m66.sha256',candidate)
    assert m53.sha(evidence/'source-m65.sha256')==prior['m65-source-manifest-sha256']
    tools=list(Path(__file__).resolve().parent.glob('*.py'))+list(Path(__file__).resolve().parent.glob('*.jank'))+list(Path(__file__).resolve().parent.glob('*.sh'))
    previous=ROOT/'benchmarks/subscriptions/M65/evidence/tools.sha256'
    tools.extend(ROOT/line.split(maxsplit=1)[1] for line in previous.read_text().splitlines())
    write_manifest(evidence/'tools.sha256',records(ROOT,set(tools)))
    old_build=record_build(scratch/'baseline-build',evidence,'m65-fanout',('m66-bench',))
    new_build=record_build(scratch/'final-build',evidence,'m66',('m63-bench','m64-bench','m66-bench'))
    first_source=scratch/'first-cut-source/src'
    first=records(first_source,first_source.rglob('*.jank'))
    assert (evidence/'source-m66-first-cut.sha256').read_text()==''.join(f'{v}  {k}\n' for k,v in sorted(first.items()))
    first_build=record_build(scratch/'first-cut-build',evidence,'first-cut',('m63-bench','m64-bench','m66-bench'))
    meta={'baseline-commit':COMMIT,'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores, 24 GiB memory',
          'optimization':'-O 3','jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),
          'dlmdb-sha256':prior['dlmdb-sha256'],'m65-primary-sha256':primary,'m65-helper-sha256':helper,
          'm65-source-manifest-sha256':m53.sha(evidence/'source-m65.sha256'),
          'm66-source-manifest-sha256':m53.sha(evidence/'source-m66.sha256'),
          'tool-manifest-sha256':m53.sha(evidence/'tools.sha256'),'m65-fanout-build':old_build,'m66-build':new_build,
          'first-cut-build':first_build,'first-cut-source-manifest-sha256':m53.sha(evidence/'source-m66-first-cut.sha256')}
    write_json(evidence/'build.json',meta)
    studies=[]
    for directory in sorted(scratch.iterdir()):
        path=directory/'summary.json'
        if not path.is_file(): continue
        raw=path.read_bytes();data=json.loads(raw);suite=data['suite'];name=directory.name
        assert data['baseline_commit']==COMMIT and data['runs']
        if suite=='lifecycle':
            expected={'m65':helper,'m66':new_build['binaries']['m64-bench']}
        elif suite in ('fanout','filter','fanout-memory'):
            expected={'m65':old_build['binaries']['m66-bench'],'m66':new_build['binaries']['m66-bench']}
            if suite=='filter': expected['m66-direct']=expected['m66']
        else:
            build=first_build if name=='first-cut-primary' else new_build
            expected={'m65':primary,'m66':build['binaries']['m63-bench']}
        assert data['binaries']==expected,(name,data['binaries'],expected)
        (evidence/f'{name}.json.gz').write_bytes(gzip.compress(raw,mtime=0));studies.append(directory)
        for field in ('medians','footprint'):
            src=directory/f'{field}.json'
            if src.exists(): (evidence/f'{name}-{field}.json.gz').write_bytes(gzip.compress(src.read_bytes(),mtime=0))
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for directory in studies:
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith(('.memory.csv.gz','.memory.json'))):
                    archive.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False,filter=archive_member)
    print('Archived',len(studies),'verified M66 studies')


if __name__=='__main__': main()
