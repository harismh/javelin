#!/usr/bin/env python3
"""Repeat the unchanged 5k workload on the two Javelin arms in reversed order."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('unified_search', HERE / 'unified_search.py')
runner = module_from_spec(spec)
spec.loader.exec_module(runner)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--m33', type=Path, required=True)
parser.add_argument('--m34', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
binaries = {arm: getattr(args, arm).resolve() for arm in ('m33', 'm34')}
for rep, order in enumerate((('m34', 'm33'), ('m33', 'm34')), 1):
    for arm in order:
        runner.trial(arm, 5000, rep, 12, args.output.resolve(), binaries, None)
