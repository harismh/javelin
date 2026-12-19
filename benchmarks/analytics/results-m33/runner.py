#!/usr/bin/env python3
"""Run the M32 unified-search workload on M32, M33 and original Datalevin."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('unified_search', HERE / 'unified_search.py')
runner = module_from_spec(spec)
spec.loader.exec_module(runner)
ARMS = ('m32', 'm33', 'datalevin')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--m32', type=Path)
    parser.add_argument('--m33', type=Path)
    parser.add_argument('--datalevin', type=Path)
    parser.add_argument('--sizes', type=int, nargs='+', default=[1000, 5000])
    parser.add_argument('--trials', type=int, default=2)
    parser.add_argument('--iterations', type=int, default=12)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()

    if not args.report:
        binaries = {arm: getattr(args, arm).resolve() for arm in ARMS if arm != 'datalevin'}
        datalevin = args.datalevin.resolve()
        for size in args.sizes:
            for rep in range(1, args.trials + 1):
                offset = (rep - 1) % len(ARMS)
                for arm in ARMS[offset:] + ARMS[:offset]:
                    runner.trial(arm, size, rep, args.iterations, output, binaries, datalevin)

    # Reuse the original report calculations. Its labels are fixed to M31/M32.
    runner.ARMS = ARMS
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()) as report:
        runner.report(output)
    for line in report.getvalue().splitlines():
        print(line.replace('M32', 'M33').replace('M31', 'M32'))


if __name__ == '__main__':
    main()
