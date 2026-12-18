#!/usr/bin/env python3
"""Summarize complete, oracle-checked run logs produced by run.py."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import statistics

SHAPES = ("nested", "range", "array", "wildcard-one", "wildcard-depth", "multi")
ARMS = ("m28", "m29", "datalevin")


def field(line, name):
    match = re.search(rf":{re.escape(name)} ([^, }}\]]+)", line)
    return match.group(1) if match else None


def number(line, name):
    value = field(line, name)
    return int(value) if value is not None else None


def median(xs):
    return statistics.median(xs)


def read_runs(root):
    groups = defaultdict(list)
    for metadata in sorted(root.glob("*/metadata.json")):
        record = json.loads(metadata.read_text())
        lines = (metadata.parent / "raw.edn").read_text().splitlines()
        size = int(record["fixture"].split("-")[1].split(".")[0])
        assert record["returncode"] == 0 and record["counts"]["passed"] == 1
        events = []
        for line in lines:
            phase = field(line, "phase")
            if phase is None:
                continue
            event = {"phase": phase}
            for key in ("shape", "source", "op", "exact?"):
                value = field(line, key)
                if value is not None:
                    event[key] = value
            for key in ("ns", "matches", "candidate-count", "verify-count", "doc-fetch-count", "match-count"):
                value = number(line, key)
                if value is not None:
                    event[key] = value
            events.append(event)
        groups[size, record["arm"]].append((record, events))
    return groups


def values(runs, phase, key, **filters):
    return [event[key] for _, events in runs for event in events
            if event["phase"] == phase and all(event.get(k) == v for k, v in filters.items()) and key in event]


def time_ms(xs):
    return f"{median(xs) / 1e6:.3f}"


def cell(runs, shape):
    ms = time_ms(values(runs, ":sealed", "ns", shape=":" + shape))
    counts = [median(values(runs, ":trace", k, shape=":" + shape, source=":sealed"))
              for k in ("candidate-count", "verify-count", "doc-fetch-count")]
    return f"{ms} / " + " / ".join(f"{n:g}" for n in counts)


def format_table(groups):
    for size in sorted({size for size, _ in groups}):
        print(f"### {size:,} documents\n")
        print("| Sealed query shape | M28 | M29 | Datalevin |")
        print("|---|---:|---:|---:|")
        for shape in SHAPES:
            print("| " + shape + " | " + " | ".join(cell(groups[size, arm], shape) for arm in ARMS) + " |")
        print("\nEach cell shows median milliseconds / candidates / verifier / document fetches.\n")
        print("| Operation or footprint | M28 | M29 | Datalevin |")
        print("|---|---:|---:|---:|")
        for operation in ("read", "query", "patch", "replace"):
            print("| Mixed " + operation + " ms | " + " | ".join(
                time_ms(values(groups[size, arm], ":mixed", "ns", op=":" + operation)) for arm in ARMS) + " |")
        for phase in ("load", "close", "reopen"):
            print("| " + phase + " ms | " + " | ".join(
                time_ms(values(groups[size, arm], ":" + phase, "ns")) for arm in ARMS) + " |")
        for stage in ("load", "sealed", "mixed", "reopen", "reopen-check"):
            print("| peak process " + stage + " MiB | " + " | ".join(f"{median([r['process_footprint_samples'][stage]['peak_bytes'] / 2**20 for r, _ in groups[size, arm]]):.1f}" if all(stage in r["process_footprint_samples"] for r, _ in groups[size, arm]) else "unavailable" for arm in ARMS) + " |")
        print("| physical disk after exit MiB | " + " | ".join(
            f"{median([r['after_exit']['physical_bytes'] / 2**20 for r, _ in groups[size, arm]]):.2f}"
            for arm in ARMS) + " |")
        print()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    format_table(read_runs(args.results))


if __name__ == "__main__":
    main()
