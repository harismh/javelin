#!/usr/bin/env python3
"""Verify frozen native source/build identities and archive M68 evidence."""
import argparse
import gzip
import json
from pathlib import Path
import platform
import subprocess
import tarfile
from long_writer import ROOT,M67,m67,m53

COMMIT='3c6d2484b5ef1d8e2fd161b9673918476b66408f'


def records(base,paths):return {str(p.relative_to(base)):m53.sha(p) for p in sorted(paths)}
def write_json(path,obj):path.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def manifest(path,rows):path.write_text(''.join(f'{v}  {k}\n' for k,v in sorted(rows.items())))


def build_record(build,evidence,name,modules):
    seed=json.loads((build/'seed.json').read_text());root=next((build/'quick').iterdir());objects=records(root,root.rglob('*.o'))
    for module,entry in seed['reused'].items():assert objects[module.replace('.','/').replace('-','_')+'.o']==entry['object-sha256'],module
    write_json(evidence/f'objects-{name}.json',objects);write_json(evidence/f'seed-{name}.json',seed)
    return dict(binaries={m:m53.sha(build/m) for m in modules},seeded_objects=len(seed['reused']),changed=seed['changed'],invalidated=seed['invalidated'])


def clean_member(member):
    member.uid=member.gid=member.mtime=0;member.uname=member.gname='';return member


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path);p.add_argument('m67_scratch',type=Path);a=p.parse_args()
    scratch,evidence=a.scratch,a.evidence;evidence.mkdir(parents=True,exist_ok=True)
    prior=json.loads((M67/'build.json').read_text())
    for e,s,b in [('m66','m66-source','baseline-build'),('m67','baseline-source','final-build')]:
        m67.m64.verify_source(scratch/s/'src',M67/f'source-{e}.sha256')
        assert m53.sha(a.m67_scratch/b/'m67-bench')==prior[f'{e}-build']['binary_sha256']
        (evidence/f'source-{e}.sha256').write_bytes((M67/f'source-{e}.sha256').read_bytes())
        assert m53.sha(evidence/f'source-{e}.sha256')==prior[f'{e}-source-manifest-sha256']
    candidate=scratch/'final-source/src';new=records(candidate,candidate.rglob('*.jank'))
    assert new==records(ROOT/'src',(ROOT/'src').rglob('*.jank')),'Source changed after final build'
    assert m53.sha(scratch/'baseline-source/src/javelin/store.jank')==new['javelin/store.jank'],'Unexpected production store edit'
    manifest(evidence/'source-m68.sha256',new)
    assert m53.sha(ROOT/'target/jank/libdlmdb.dylib')==prior['dlmdb-sha256']
    tools=[p for p in Path(__file__).resolve().parent.rglob('*') if p.is_file() and p.suffix in ('.py','.jank','.sh')]
    tools.extend(ROOT/l.split(maxsplit=1)[1] for l in (M67/'tools.sha256').read_text().splitlines());manifest(evidence/'tools.sha256',records(ROOT,set(tools)))
    m66=build_record(scratch/'m66-probe-build',evidence,'m66-probe',('m68-writer-probe',))
    m67build=build_record(scratch/'m67-probe-build',evidence,'m67-probe',('m68-writer-probe','m68-scope-probe'))
    final=build_record(scratch/'final-build',evidence,'m68',('m67-bench','m68-scope-probe'))
    old={e:prior[f'{e}-build']['binary_sha256'] for e in ('m66','m67')}
    meta={'baseline-commit':COMMIT,'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores, 24 GiB memory',
          'optimization':'-O 3','jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),
          'dlmdb-sha256':prior['dlmdb-sha256'],'historical-binaries':old,'m66-probe-build':m66,'m67-probe-build':m67build,'m68-build':final,
          'm66-source-manifest-sha256':m53.sha(evidence/'source-m66.sha256'),'m67-source-manifest-sha256':m53.sha(evidence/'source-m67.sha256'),
          'm68-source-manifest-sha256':m53.sha(evidence/'source-m68.sha256'),'tools-manifest-sha256':m53.sha(evidence/'tools.sha256')}
    write_json(evidence/'build.json',meta)
    studies=[]
    for directory in sorted(scratch.iterdir()):
        path=directory/'summary.json'
        if not path.is_file():continue
        raw=path.read_bytes();data=json.loads(raw);suite=data['suite'];assert data['runs']
        if suite=='long-writer':expected=old
        elif suite=='writer-diagnostic':expected={'m66':m66['binaries']['m68-writer-probe'],'m67':m67build['binaries']['m68-writer-probe']}
        elif suite=='scope-diagnostic':expected={'m67':m67build['binaries']['m68-scope-probe'],'m68':final['binaries']['m68-scope-probe']}
        elif suite=='filter-pilot':expected={'m68':final['binaries']['m67-bench']}
        else:expected={'m67':old['m67'],'m68':final['binaries']['m67-bench']}
        assert data['binaries']==expected,(suite,data['binaries'],expected)
        (evidence/f'{directory.name}.json.gz').write_bytes(gzip.compress(raw,mtime=0));studies.append(directory)
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for directory in studies:
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith(('.memory.json','.memory.csv.gz'))):
                    archive.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False,filter=clean_member)
    print('Archived',len(studies),'verified studies')


if __name__=='__main__':main()
