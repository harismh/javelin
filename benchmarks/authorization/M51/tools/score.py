#!/usr/bin/env python3
"""Run matched local M51 drivers on disposable M49 fixtures, retaining each raw sample."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess


def sha(path):
    with path.open('rb') as inp:
        return hashlib.file_digest(inp, 'sha256').hexdigest()


def integer(line, key):
    match = re.search(rf':{re.escape(key)} (-?\d+)\b', line)
    return int(match[1]) if match else None


def keyword(line, key):
    match = re.search(rf':{re.escape(key)} :([^\s}},]+)', line)
    return match[1] if match else None


def boolean(line, key):
    match = re.search(rf':{re.escape(key)} (true|false)\b', line)
    return match[1] == 'true' if match else None


def p99(samples):
    return sorted(samples)[math.ceil(0.99 * len(samples)) - 1]


def summarize(lines):
    result = {'checks': 0}
    phases = defaultdict(list)
    for line in lines:
        stage = keyword(line, 'stage')
        if stage == 'refresh':
            phase = keyword(line, 'phase')
            label = str(integer(line, 'gap')) if phase == 'gap' else phase
            phases[label].append({'ms': integer(line, 'elapsed-ns') / 1e6,
                                  'mode': keyword(line, 'mode'),
                                  'reprojected': integer(line, 'reprojected'),
                                  'summary-rows': integer(line, 'summary-rows'),
                                  'history-bytes': integer(line, 'bytes'),
                                  'history-revisions': integer(line, 'revisions'),
                                  'covered': boolean(line, 'covered?')})
        elif stage == 'write':
            history = re.search(r':history (\{[^}]*\}|nil)', line)[1]
            beyond = re.search(r':history-33 (\{[^}]*\}|nil)', line)[1]
            samples = [int(s) for s in re.search(r':samples-ns \[([^\]]+)\]', line)[1].split()]
            n = integer(line, 'n')
            assert len(samples) == n
            result['write'] = {'n': n, 'tx/s': n * 1e9 / integer(line, 'elapsed-ns'),
                               'median-ms': median(samples) / 1e6, 'p99-ms': p99(samples) / 1e6,
                               'history-revisions': integer(history, 'revisions'),
                               'history-ids': integer(history, 'ids'), 'history-bytes': integer(history, 'bytes'),
                               'covered': boolean(history, 'covered?'), 'exact': boolean(history, 'exact?'),
                               'beyond-covered': boolean(beyond, 'covered?')}
        elif stage == 'memory':
            result.setdefault('memory', {})[keyword(line, 'phase')] = integer(line, 'heap-in-use')
        checks = integer(line, 'checks')
        if checks:
            result['checks'] += checks
    if phases:
        result['refresh'] = phases
    return result


def run(args):
    args.output.mkdir(parents=True)
    proof = json.loads(args.proof.read_text())
    admitted = {'policy': sha(args.policy / 'data.mdb')}
    assert admitted['policy'] == proof['policy-source-sha256']
    for role in ('initial-wide', 'edited-wide', 'moved-wide', 'initial-full'):
        admitted[role] = sha(args.physical / role / 'data.mdb')
        assert admitted[role] == proof['physical-source-sha256'][role]
    tasks = [('baseline', 'gaps'), ('candidate', 'gaps'),
             ('baseline', 'plain'), ('candidate', 'plain'), ('candidate', 'exact'),
             ('baseline', 'live'), ('candidate', 'live')]
    tasks = [t for t in tasks if t[0] in args.arms and t[1] in args.modes]
    observations = defaultdict(list)
    for round_id in range(args.rounds):
        for arm, mode in tasks if round_id % 2 == 0 else reversed(tasks):
            label = f'{arm}-{mode}-{round_id}'
            binary = args.baseline if arm == 'baseline' else args.candidate
            source = args.policy if mode in ('gaps', 'live') else args.physical / 'initial-full'
            clone = args.output / (label + '-db')
            shutil.copytree(source, clone, ignore=shutil.ignore_patterns('lock.mdb'))
            assert sha(clone / 'data.mdb') == admitted['policy' if mode in ('gaps', 'live') else 'initial-full']
            command = [str(binary.resolve()), 'gaps', str(clone.resolve()), str(args.physical.resolve()),
                       str(args.gap_rounds), str(args.beyond)] if mode == 'gaps' else \
                      [str(binary.resolve()), 'writes', str(clone.resolve()), mode, str(args.writes)]
            try:
                proc = subprocess.run(command, text=True, capture_output=True, check=False)
                (args.output / (label + '.ednl')).write_text(proc.stdout)
                (args.output / (label + '.stderr')).write_text(proc.stderr)
                assert proc.returncode == 0, (label, proc.returncode, proc.stderr[-2000:])
                lines = [line for line in proc.stdout.splitlines() if ':stage' in line]
                assert sum(keyword(line, 'stage') == 'done' for line in lines) == 1
                metrics = summarize(lines)
                if mode == 'gaps':
                    assert all(len(metrics['refresh'][str(g)]) == args.gap_rounds for g in (1,2,4,8,32,args.beyond))
                    assert metrics['checks'] == 36 * args.gap_rounds + 18
                    for gap in (1, 2, 4, 8, 32, args.beyond):
                        expected_path = 'incremental' if gap == 1 or (arm == 'candidate' and gap <= 32) else 'build'
                        for observation in metrics['refresh'][str(gap)]:
                            assert observation['mode'] == expected_path, (label, gap, observation)
                            rows = 1 if gap == 1 else 2 if expected_path == 'incremental' else None
                            assert observation['summary-rows'] == rows, (label, gap, observation)
                elif arm == 'candidate':
                    write = metrics['write']
                    if mode == 'exact':
                        assert metrics['checks'] == 7
                        assert write['exact'] and write['history-bytes'] > 0
                    else:
                        assert not write['exact']
                        assert write['history-bytes'] == 0
                    assert write['beyond-covered'] is False
                observations[f'{arm}-{mode}'].append({'round': round_id, **metrics})
                print(label, metrics.get('write', {'checks': metrics['checks']}), flush=True)
            finally:
                shutil.rmtree(clone)
    assert sha(args.policy / 'data.mdb') == admitted['policy']
    assert all(sha(args.physical / role / 'data.mdb') == h for role, h in admitted.items() if role != 'policy')
    binaries = {arm: sha(args.baseline if arm == 'baseline' else args.candidate) for arm in args.arms}
    (args.output / 'summary.json').write_text(json.dumps({'admitted': admitted, 'binaries': binaries,
        'rounds': args.rounds, 'gap-rounds': args.gap_rounds, 'beyond': args.beyond, 'writes': args.writes,
        'observations': observations}, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('policy', type=Path)
    parser.add_argument('physical', type=Path)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--proof', type=Path, default=Path(__file__).resolve().parents[2] / 'M49/evidence/baseline.json')
    parser.add_argument('--arms', nargs='+', choices=['baseline', 'candidate'], default=['baseline', 'candidate'])
    parser.add_argument('--modes', nargs='+', choices=['gaps', 'plain', 'exact', 'live'], default=['gaps', 'plain', 'exact', 'live'])
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--gap-rounds', type=int, default=4)
    parser.add_argument('--beyond', type=int, default=33)
    parser.add_argument('--writes', type=int, default=600)
    run(parser.parse_args())
