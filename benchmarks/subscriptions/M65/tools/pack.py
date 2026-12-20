#!/usr/bin/env python3
"""Verify M65 source/build identity and archive matched numeric measurements."""
import argparse
import gzip
import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import tarfile
from score import ROOT, M64, BASELINE_COMMIT

spec=importlib.util.spec_from_file_location('m64pack',ROOT/'benchmarks/subscriptions/M64/tools/pack.py')
m64pack=importlib.util.module_from_spec(spec);spec.loader.exec_module(m64pack)
sha,records,manifest,write_json=m64pack.sha,m64pack.records,m64pack.manifest,m64pack.write_json


def profile_record(scratch,evidence):
    build=scratch/'profile-build'
    seed=json.loads((build/'seed.json').read_text())
    root=next((build/'quick').iterdir());objects=records(root,root.rglob('*.o'))
    unchanged=sum(objects.get(name.replace('.','/').replace('-','_')+'.o')==entry['object-sha256'] for name,entry in seed['reused'].items())
    assert unchanged==len(seed['reused'])
    write_json(evidence/'objects-profile.json',objects)
    write_json(evidence/'cache-seed-profile.json',seed)
    return dict(binary_sha256=sha(build/'rebuild-profile'),seeded_objects=unchanged)


def archive_member(member):
    member.uid = member.gid = member.mtime = 0
    member.uname = member.gname = ''
    return member


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path);p.add_argument('m64_build',type=Path)
    p.add_argument('--candidate-source',type=Path);p.add_argument('--candidate-build',type=Path)
    a=p.parse_args();scratch,evidence=a.scratch,a.evidence;evidence.mkdir(parents=True,exist_ok=True)
    old=scratch/'baseline-source/src';first_source=scratch/'candidate-source/src';first_build=scratch/'build'
    source=a.candidate_source or scratch/'final-source/src';build=a.candidate_build or scratch/'final-build'
    baseline=records(old,old.rglob('*.jank'))
    expected={line.split(maxsplit=1)[1]:line.split(maxsplit=1)[0] for line in (M64/'source-m64.sha256').read_text().splitlines()}
    assert baseline==expected
    prior=json.loads((M64/'build.json').read_text())
    assert sha(a.m64_build/'m63-bench')==prior['m64-build']['primary-sha256']
    assert sha(a.m64_build/'m64-bench')==prior['m64-build']['helper-sha256']
    assert sha(ROOT/'target/jank/libdlmdb.dylib')==prior['dlmdb-sha256']
    assert sha(M64/'source-m64.sha256')==prior['m64-source-manifest-sha256']
    candidate=records(source,source.rglob('*.jank'))
    assert candidate==records(ROOT/'src',(ROOT/'src').rglob('*.jank')),'Source changed after final snapshot'
    manifest(evidence/'source-m64.sha256',baseline);manifest(evidence/'source-m65.sha256',candidate)
    manifest(evidence/'source-m65-first-cut.sha256',records(first_source,first_source.rglob('*.jank')))
    tools=list(Path(__file__).resolve().parent.glob('*.py'))+list(Path(__file__).resolve().parent.glob('*.jank'))+list(Path(__file__).resolve().parent.glob('*.sh'))
    tools += [ROOT/name for name in ('benchmarks/subscriptions/M64/tools/score.py','benchmarks/subscriptions/M64/tools/pack.py','benchmarks/subscriptions/M64/tools/build.sh','benchmarks/subscriptions/M64/tools/m64_bench.jank','benchmarks/subscriptions/M64/tools/poll_datalevin.clj','benchmarks/subscriptions/M63/tools/m63_bench.jank','benchmarks/subscriptions/M63/tools/build.sh','benchmarks/subscriptions/M63/tools/score.py','benchmarks/subscriptions/M62/tools/m62_bench.jank','benchmarks/subscriptions/M62/tools/score.py','benchmarks/query-maintenance/M52/tools/maintenance_bench.jank','benchmarks/authorization/tools/authorization_fixture.jank','benchmarks/authorization/M51/tools/seed.py','benchmarks/provenance/M53/tools/score.py','benchmarks/JOB-bench/results/M40/tools/sample.py')]
    manifest(evidence/'tools.sha256',records(ROOT,tools))
    first=m64pack.build_record(first_build,evidence,'first-cut')
    new=m64pack.build_record(build,evidence,'m65')
    diagnostic=profile_record(scratch,evidence)
    meta={'baseline-commit':BASELINE_COMMIT,'platform':platform.platform(),
          'hardware':'Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GiB memory',
          'optimization':'-O 3','jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),
          'dlmdb-sha256':sha(ROOT/'target/jank/libdlmdb.dylib'),
          'm64-primary-sha256':sha(a.m64_build/'m63-bench'),'m64-helper-sha256':sha(a.m64_build/'m64-bench'),
          'm64-source-manifest-sha256':sha(evidence/'source-m64.sha256'),'m65-source-manifest-sha256':sha(evidence/'source-m65.sha256'),
          'first-cut-source-manifest-sha256':sha(evidence/'source-m65-first-cut.sha256'),
          'tools-manifest-sha256':sha(evidence/'tools.sha256'),'m65-build':new,'first-cut-build':first,'m64-profile-build':diagnostic}
    write_json(evidence/'build.json',meta)
    summaries=[]
    for directory in sorted(scratch.iterdir()):
        path=directory/'summary.json'
        if not path.exists():continue
        raw=path.read_bytes();result=json.loads(raw);name=directory.name
        if name=='datalevin-reuse':
            assert result['archived_sha256']==sha(M64/'datalevin.json.gz')
            assert result['new_native_disk_sha256']==sha(scratch/'disk/summary.json')
            assert len(result['verification'])==4
        else:
            baseline_binary=meta['m64-helper-sha256'] if result['suite']=='lifecycle' else meta['m64-primary-sha256']
            identity=first if name in ('pilot','pilot-large','first-cut-sensitivity') else new
            candidate_binary=identity['helper-sha256'] if result['suite']=='lifecycle' else identity['primary-sha256']
            assert result['binaries']=={'m64':baseline_binary,'m65':candidate_binary}
            assert result['baseline_binary_identical'] and result['runs']
        archive_name={'pilot':'first-cut-pilot','pilot-large':'first-cut-pilot-large'}.get(name,name)
        (evidence/f'{archive_name}.json.gz').write_bytes(gzip.compress(raw,mtime=0));summaries.append(directory)
        for metric in ('medians','footprint'):
            value=directory/f'{metric}.json'
            if value.exists(): (evidence/f'{archive_name}-{metric}.json.gz').write_bytes(gzip.compress(value.read_bytes(),mtime=0))
    profile=scratch/'profile-summary.json';assert profile.exists()
    (evidence/'profile.json.gz').write_bytes(gzip.compress(profile.read_bytes(),mtime=0))
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for directory in summaries:
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith(('.memory.csv.gz','.memory.json'))):
                    archive.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False,filter=archive_member)
        for path in sorted(scratch.glob('profile-*.ednl')):
            archive.add(path,arcname=path.name,recursive=False,filter=archive_member)
    print('Archived',len(summaries),'matched studies and two M64 diagnostic traces.')


if __name__=='__main__': main()
