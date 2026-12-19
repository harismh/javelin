#!/usr/bin/env python3
"""Matched serial embedded unified-search trials with complete driver-side oracles."""
import argparse
from collections import defaultdict
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import statistics
import subprocess
import threading
import time

HERE = Path(__file__).resolve().parent
ARMS = ('m31', 'm32', 'datalevin')

spec = spec_from_file_location('idoc_runner', HERE.parent / 'idoc' / 'run.py')
idoc_runner = module_from_spec(spec)
spec.loader.exec_module(idoc_runner)


def field(line, key):
    match = re.search(rf':{re.escape(key)} ([^, }}\]]+)', line)
    return match.group(1) if match else None


def trial(arm, size, rep, iterations, output, binaries, datalevin):
    directory = output / f'{size}-{rep}-{arm}'
    directory.mkdir(parents=True)
    db = directory / 'db'
    db.mkdir()
    if arm == 'datalevin':
        command = ['clojure', '-M:dev', str(HERE / 'unified_search_datalevin.clj'), str(db), str(size), str(iterations)]
        cwd = datalevin
    else:
        command = [str(binaries[arm]), str(db), str(size), str(iterations)]
        cwd = HERE
    stage = 'startup'
    memory = {}
    lock = threading.Lock()
    stop = threading.Event()
    start = time.monotonic()
    observations = []
    summaries = []
    with (directory / 'raw.edn').open('w') as raw:
        process = subprocess.Popen(command, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        footprint = idoc_runner.footprint_sampler(process.pid)

        def monitor():
            while not stop.wait(0.01):
                measured = footprint()
                if measured is not None:
                    with lock:
                        sample = memory.setdefault(stage, {'samples': 0, 'peak_bytes': 0})
                        sample['samples'] += 1
                        sample['peak_bytes'] = max(sample['peak_bytes'], measured)

        sampler = threading.Thread(target=monitor, daemon=True)
        sampler.start()
        try:
            for line in process.stdout:
                raw.write(line)
                raw.flush()
                next_stage = field(line, 'stage')
                if next_stage:
                    with lock:
                        stage = next_stage
                phase = field(line, 'phase')
                if phase in (':sealed', ':updated'):
                    observations.append({'phase': phase[1:], 'shape': field(line, 'shape')[1:],
                                         'ns': int(field(line, 'ns')), 'matches': int(field(line, 'matches'))})
                elif phase in (':trace', ':plan', ':passed', ':load', ':fixture-check', ':update', ':incomparable'):
                    summaries.append(line.strip())
            exit_code = process.wait()
        finally:
            stop.set()
            sampler.join()
            if process.poll() is None:
                process.terminate()
                process.wait()
    passed = any(field(event, 'phase') == ':passed' for event in summaries)
    fixture = [event for event in summaries if field(event, 'phase') == ':fixture-check']
    credit_count = sum(1 + e % 4 for e in range(1, size + 1))
    valid_fixture = (len(fixture) == 1 and int(field(fixture[0], 'movies')) == size and
                     int(field(fixture[0], 'studios')) == 16 and int(field(fixture[0], 'credits')) == credit_count and
                     int(field(fixture[0], 'facts')) == 6 * size + 16 + 2 * credit_count)
    incompatible = {(field(event, 'source')[1:], field(event, 'shape')[1:])
                    for event in summaries if field(event, 'phase') == ':incomparable'}
    observations = [sample for sample in observations if (sample['phase'], sample['shape']) not in incompatible]
    counts = defaultdict(int)
    for observed in observations:
        counts[(observed['phase'], observed['shape'])] += 1
    verified_or_incompatible = set(counts) | {(phase, shape) for phase, shape in incompatible if phase in ('sealed', 'updated')}
    if exit_code or not passed or not valid_fixture or len(verified_or_incompatible) != 38 or (arm != 'datalevin' and incompatible) or any(
            count != (iterations if phase == 'sealed' else 1) for (phase, _), count in counts.items()):
        raise RuntimeError(f'Unverified {arm}, {size}, trial {rep}: exit={exit_code}, passed={passed}, counts={dict(counts)}; see {directory}/raw.edn')
    result = {'arm': arm, 'size': size, 'trial': rep, 'iterations': iterations, 'command': command,
              'elapsed_seconds': time.monotonic() - start, 'observations': observations, 'events': summaries,
              'incompatible': sorted(incompatible), 'process_memory': memory, 'disk': idoc_runner.footprint(db)}
    (directory / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(f'{arm} {size} trial {rep}: {len(observations)} verified samples, incompatible={sorted(incompatible)}, {result["elapsed_seconds"]:.1f}s', flush=True)
    return result


def report(directory):
    outcomes = [json.loads(path.read_text()) for path in sorted(directory.glob('*/result.json'))]
    samples = defaultdict(list)
    sizes = defaultdict(set)
    incompatible = {(r['size'], shape, r['arm']) for r in outcomes
                    for phase, shape in r.get('incompatible', []) if phase == 'sealed'}
    for result in outcomes:
        arm, size = result['arm'], result['size']
        for sample in result['observations']:
            if sample['phase'] == 'sealed':
                samples[(size, sample['shape'], arm)].append(sample['ns'] / 1e6)
                sizes[size].add(sample['shape'])
    for size, shapes in sorted(sizes.items()):
        print(f'\n### {size:,} movies\n')
        print('| Sealed query | M31 ms | M32 ms | Datalevin ms | M31/M32 |')
        print('|---|---:|---:|---:|---:|')
        for shape in sorted(shapes):
            values = [statistics.median(samples[(size, shape, arm)]) if samples[(size, shape, arm)] and
                      (size, shape, arm) not in incompatible else None for arm in ARMS]
            formatted = [f'{v:.3f}' if v is not None else '—' for v in values]
            ratio = f'{values[0] / values[1]:.2f}×' if values[0] and values[1] else '—'
            print('| ' + ' | '.join([shape, *formatted, ratio]) + ' |')
        print('\n| Process peak and physical disk (MiB) | M31 | M32 | Datalevin |')
        print('|---|---:|---:|---:|')
        for metric in (':load', ':sealed', 'disk'):
            values = []
            for arm in ARMS:
                results = [r for r in outcomes if r['size'] == size and r['arm'] == arm]
                counters = [r['disk']['physical_bytes'] if metric == 'disk' else r['process_memory'].get(metric, {}).get('peak_bytes') for r in results]
                counters = [c for c in counters if c is not None]
                values.append(f'{statistics.median(counters) / 1048576:.1f}' if counters else '—')
            print('| ' + ' | '.join([metric.lstrip(':'), *values]) + ' |')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--m31', type=Path)
    parser.add_argument('--m32', type=Path)
    parser.add_argument('--datalevin', type=Path)
    parser.add_argument('--sizes', nargs='+', type=int, default=[1000, 5000])
    parser.add_argument('--trials', type=int, default=2)
    parser.add_argument('--iterations', type=int, default=12)
    parser.add_argument('--arms', nargs='+', choices=ARMS, default=ARMS)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    if args.report:
        report(output)
        return
    binaries = {arm: getattr(args, arm).resolve() for arm in args.arms if arm != 'datalevin'}
    datalevin = args.datalevin.resolve() if args.datalevin else None
    for size in args.sizes:
        for rep in range(1, args.trials + 1):
            arms = tuple(args.arms)
            offset = (rep - 1) % len(arms)
            for arm in arms[offset:] + arms[:offset]:
                trial(arm, size, rep, args.iterations, output, binaries, datalevin)
    report(output)


if __name__ == '__main__':
    main()
