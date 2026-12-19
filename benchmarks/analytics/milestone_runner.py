#!/usr/bin/env python3
"""Run the shared unified-search oracle on serial Javelin and Datalevin arms."""
import argparse
from collections import defaultdict
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location('unified_search', HERE / 'unified_search.py')
runner = module_from_spec(spec)
spec.loader.exec_module(runner)


def arm(value):
    name, separator, binary = value.partition('=')
    if not separator or not name or name == 'datalevin' or not binary:
        raise argparse.ArgumentTypeError('Expected a named Javelin arm NAME=/path/to/binary')
    return name, Path(binary).resolve()


def report(directory, arms):
    results = [json.loads(path.read_text()) for path in sorted(directory.glob('*/result.json'))]
    samples = defaultdict(list)
    incomparable = set()
    for result in results:
        size, name = result['size'], result['arm']
        incomparable.update((size, phase, shape, name) for phase, shape in result['incompatible'])
        for row in result['observations']:
            samples[size, row['phase'], row['shape'], name].append(row['ns'] / 1e6)
    for size in sorted({result['size'] for result in results}):
        for phase in ('sealed', 'updated'):
            print(f'\n### {size:,} films {phase}\n')
            print('| Query | ' + ' | '.join(f'{name} ms' for name in arms) + ' |')
            print('|---|' + '---:|' * len(arms))
            for shape in sorted({k[2] for k in samples if k[0] == size and k[1] == phase}):
                values = []
                for name in arms:
                    key = size, phase, shape, name
                    values.append(f'{median(samples[key]):.3f}' if samples[key] and key not in incomparable else '—')
                print('| ' + ' | '.join([shape, *values]) + ' |')
        print('\n| Operation or metric | ' + ' | '.join(arms) + ' |')
        print('|---|' + '---:|' * len(arms))
        for metric in ('load-ms', 'update-ms', 'load-peak-MiB', 'sealed-peak-MiB', 'update-peak-MiB', 'disk-MiB'):
            values = []
            for name in arms:
                group = [result for result in results if result['size'] == size and result['arm'] == name]
                if metric.endswith('-ms'):
                    phase = ':' + metric.removesuffix('-ms')
                    numbers = [int(runner.field(event, 'ns')) / 1e6 for result in group for event in result['events']
                               if runner.field(event, 'phase') == phase]
                elif metric == 'disk-MiB':
                    numbers = [r['disk']['physical_bytes'] / 1048576 for r in group]
                else:
                    phase = ':' + metric.split('-')[0]
                    numbers = [r['process_memory'][phase]['peak_bytes'] / 1048576 for r in group if phase in r['process_memory']]
                values.append(f'{median(numbers):.3f}' if numbers else '—')
            print('| ' + ' | '.join([metric, *values]) + ' |')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--javelin', action='append', type=arm, default=[], metavar='NAME=PATH')
    parser.add_argument('--datalevin', type=Path)
    parser.add_argument('--sizes', type=int, nargs='+', default=[1000, 5000])
    parser.add_argument('--trials', type=int, default=2)
    parser.add_argument('--iterations', type=int, default=12)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    binaries = dict(args.javelin)
    if len(binaries) != len(args.javelin):
        parser.error('Each Javelin arm must have a different name')
    names = list(binaries) + (['datalevin'] if args.datalevin else [])
    if args.report and not names:
        names = sorted({json.loads(path.read_text())['arm'] for path in output.glob('*/result.json')},
                       key=lambda name: (name == 'datalevin', name))
    if not names:
        parser.error('Provide at least one arm or --report with existing results')
    if not args.report:
        datalevin = args.datalevin.resolve() if args.datalevin else None
        for size in args.sizes:
            for rep in range(1, args.trials + 1):
                offset = (rep - 1) % len(names)
                for name in names[offset:] + names[:offset]:
                    runner.trial(name, size, rep, args.iterations, output, binaries, datalevin)
    report(output, names)


if __name__ == '__main__':
    main()
