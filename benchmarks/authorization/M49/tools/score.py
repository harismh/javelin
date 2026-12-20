#!/usr/bin/env python3
"""Run frozen M48 read/maintenance queries against M48 and M49 in reversed pairs."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import shutil
from statistics import median
import sys

sys.dont_write_bytecode = True
m48_path = Path(__file__).resolve().parents[2] / 'M48/tools/score.py'
spec = importlib.util.spec_from_file_location('m48_score', m48_path)
m48 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m48)
common = m48.m47
ROLES = ('narrow', 'wide', 'granular')


def command(binary, mode, args, store, arm, role, repeat):
    return [binary, mode, args.input, store, args.physical / 'physical-answers.edn', arm, role, str(repeat)]


def read(args):
    args.output.mkdir(parents=True)
    observations = defaultdict(list)
    schedule = [(arm, role) for role in args.roles for arm in ('physical','m48','m49')]
    before = {path: common.fingerprint(path) for path in [args.policy, *(args.physical / 'stores' / ('initial-' + r) for r in args.roles)]}
    for i in range(args.rounds):
        for arm,role in schedule if i % 2 == 0 else reversed(schedule):
            repeats = args.repeats if role == 'wide' else args.narrow_repeats
            binary = args.baseline if arm == 'm48' else args.candidate
            store = args.physical / 'stores' / ('initial-' + role) if arm == 'physical' else args.policy
            kind = 'physical' if arm == 'physical' else 'live'
            label = f'{arm}-{role}'
            prefix = args.output / f'{label}-{i}'
            rows, memory = common.measure(prefix, command(binary, 'read', args, store, kind, role, repeats))
            result = m48.read_metrics(prefix, rows, memory, kind, role, repeats)
            result['diagnostics'] = [line for line in rows if common.token(line,'stage')=='diagnostic']
            result['round'] = i
            observations[label].append(result)
            print(label, i, 'first ms', result['first_ns']/1e6, 'suite median ms', median(sum(s.values()) for s in result['scores'])/1e6, 'checks', result['answers_verified'], flush=True)
    assert all(common.fingerprint(path)==fp for path,fp in before.items())
    (args.output / 'summary.json').write_text(json.dumps({'source-fingerprints': {str(p.name): fp for p,fp in before.items()},
                                                            'rounds': args.rounds, 'observations': observations}, indent=2)+'\n')


def maintenance(args):
    args.output.mkdir(parents=True)
    observations = defaultdict(list)
    original = common.fingerprint(args.policy)
    schedule = [(arm, role) for role in args.roles for arm in ('m48','m49')]
    for i in range(args.rounds):
        for arm,role in schedule if i % 2 == 0 else reversed(schedule):
            binary = args.baseline if arm == 'm48' else args.candidate
            label = f'{arm}-{role}'
            clone = args.output / f'db-{label}-{i}'
            shutil.copytree(args.policy, clone, ignore=shutil.ignore_patterns('lock.mdb'))
            assert common.fingerprint(clone)['sha256'] == original['sha256']
            prefix = args.output / f'{label}-{i}'
            try:
                rows, memory = common.measure(prefix, command(binary, 'maintenance', args, clone, 'live', role, 0))
                done = [line for line in rows if common.token(line,'stage')=='done']
                assert len(done)==1 and common.token(done[0],'mode')=='maintenance'
                assert {common.token(line,'label') for line in rows if common.token(line,'stage')=='denied'} == {'closed-query','closed-prepared','closed-prepared-implicit'}
                revoked = [line for line in rows if common.token(line,'stage')=='source-revoked']
                assert len(revoked)==1 and common.integer(revoked[0],'mode-count')==0
                checks = sum(common.token(line,'stage') in {'query','prepared'} for line in rows)
                assert checks == (122 if role=='narrow' else 105), prefix
                observations[label].append({'round': i, 'memory': memory, 'checks': checks,
                                             'commits': [line for line in rows if common.token(line,'stage')=='commit'],
                                             'probes': [line for line in rows if common.token(line,'stage')=='query' and common.integer(line,'round')==0],
                                             'diagnostics': [line for line in rows if common.token(line,'stage')=='diagnostic'],
                                             'sharing': [line for line in rows if common.token(line,'stage')=='sharing'],
                                             'revoked': revoked})
                print(label, i, 'checks', checks, flush=True)
            finally:
                shutil.rmtree(clone)
    assert common.fingerprint(args.policy)==original
    (args.output / 'summary.json').write_text(json.dumps({'rounds':args.rounds,'source-fingerprint':original,
                                                           'observations':observations},indent=2)+'\n')


def sides(args):
    args.output.mkdir(parents=True)
    before = {path: common.fingerprint(path) for path in [args.policy, *(args.physical/'stores'/('initial-'+r) for r in args.roles)]}
    for arm,binary in [('m48',args.baseline),('m49',args.candidate)]:
        for role in args.roles:
            prefix = args.output/f'{arm}-{role}'
            rows,_ = common.measure(prefix, command(binary,'sides',args,args.policy,'live',role,args.physical/'stores'/('initial-'+role)))
            checks = [line for line in rows if common.token(line,'stage')=='side-reads']
            assert len(checks)==1 and common.integer(checks[0],'checks')==8
            print(arm, role, '8 side-read checks pass', flush=True)
    assert all(common.fingerprint(path)==fp for path,fp in before.items())


def lifecycle(args):
    args.output.mkdir(parents=True)
    observations = defaultdict(list)
    original = common.fingerprint(args.policy)
    schedule = [('m48',args.baseline),('m49',args.candidate)]
    for i in range(args.rounds):
        for arm,binary in schedule if i % 2 == 0 else reversed(schedule):
            clone = args.output / f'db-{arm}-{i}'
            shutil.copytree(args.policy, clone, ignore=shutil.ignore_patterns('lock.mdb'))
            assert common.fingerprint(clone)['sha256'] == original['sha256']
            prefix = args.output / f'{arm}-{i}'
            try:
                rows,memory = common.measure(prefix, [binary,args.input,clone,args.physical/'physical-answers.edn'])
                done = [line for line in rows if common.token(line,'stage')=='done']
                assert len(done)==1 and common.token(done[0],'mode')=='lifecycle'
                def by_stage(stage):
                    return [line for line in rows if common.token(line,'stage')==stage]
                assert len(by_stage('point'))==14 and len(by_stage('query'))==56 and len(by_stage('prepared'))==4
                assert len(by_stage('identity'))==8 and len(by_stage('source-mode'))==3
                assert len(by_stage('memory'))==6 and len(by_stage('cache'))==6
                assert {common.token(line,'phase') for line in by_stage('denied')} == {'closed-point','closed-prepared','closed-prepared-explicit'}
                observations[arm].append({'round':i, 'process-memory':memory,'query-checks':75,
                                          **{stage:by_stage(stage) for stage in ('point','bind','identity','source-mode','prepared','memory','cache','denied')}})
                print(arm,i,'75 exact query/prepare/source checks plus identity and denial checks pass',flush=True)
            finally:
                shutil.rmtree(clone)
    assert common.fingerprint(args.policy)==original
    (args.output/'summary.json').write_text(json.dumps({'rounds':args.rounds,'source-fingerprint':original,
                                                        'observations':observations},indent=2)+'\n')


def pressure(args):
    args.output.mkdir(parents=True)
    observations=defaultdict(list)
    original=common.fingerprint(args.policy)
    schedule=[('m48',args.baseline),('m49',args.candidate)]
    for i in range(args.rounds):
        for arm,binary in schedule if i%2==0 else reversed(schedule):
            clone=args.output/f'db-{arm}-{i}'
            shutil.copytree(args.policy,clone,ignore=shutil.ignore_patterns('lock.mdb'))
            assert common.fingerprint(clone)['sha256']==original['sha256']
            prefix=args.output/f'{arm}-{i}'
            try:
                rows,memory=common.measure(prefix,[binary,args.input,clone,args.physical/'physical-answers.edn','pressure'])
                def by_stage(stage):
                    return [line for line in rows if common.token(line,'stage')==stage]
                done=by_stage('done')
                assert len(done)==1 and common.token(done[0],'mode')=='pressure'
                assert len(by_stage('pressure-point'))==37 and len(by_stage('cache'))==34
                assert len(by_stage('identity'))==1 and len(by_stage('memory'))==3
                observations[arm].append({'round':i,'process-memory':memory,'checks':111,
                                          **{stage:by_stage(stage) for stage in ('pressure-point','cache','identity','memory')}})
                print(arm,i,'111 independently filtered fact, count and point checks pass',flush=True)
            finally:
                shutil.rmtree(clone)
    assert common.fingerprint(args.policy)==original
    (args.output/'summary.json').write_text(json.dumps({'rounds':args.rounds,'source-fingerprint':original,
                                                        'observations':observations},indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['read','maintenance','sides','lifecycle','pressure'])
    for name in ('input','physical','policy','baseline','candidate','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--roles',nargs='+',choices=ROLES,default=ROLES)
    p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--repeats',type=int,default=3)
    p.add_argument('--narrow-repeats',type=int,default=100)
    args=p.parse_args()
    globals()[args.mode](args)
