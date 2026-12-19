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
            for key in ("ns", "bytes", "dirty-entities", "matches", "candidate-count", "verify-count", "doc-fetch-count", "match-count"):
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


def format_table(groups, arms=ARMS):
    for size in sorted({size for size, _ in groups}):
        print(f"### {size:,} documents\n")
        labels = {"m28": "M28", "m29": "M29", "datalevin": "Datalevin", "m30": "M30 saved", "m30-unsaved": "M30 unsaved", "m31": "M31 saved", "m31-unsaved": "M31 unsaved"}
        head = " | " + " | ".join(labels[a] for a in arms) + " |"
        divider = "|---|" + "---:|" * len(arms)
        print("| Sealed query shape" + head)
        print(divider)
        for shape in SHAPES:
            print("| " + shape + " | " + " | ".join(cell(groups[size, arm], shape) for arm in arms) + " |")
        print("\nEach cell shows median milliseconds / candidates / verifier / document fetches.\n")
        print("| Operation or footprint" + head)
        print(divider)
        for operation in ("read", "query", "patch", "replace"):
            print("| Mixed " + operation + " ms | " + " | ".join(
                time_ms(values(groups[size, arm], ":mixed", "ns", op=":" + operation)) for arm in arms) + " |")
        phases = ("load", "save", "close", "reopen") if ("m30" in arms or "m31" in arms) else ("load", "close", "reopen")
        for phase in phases:
            print("| " + phase + " ms | " + " | ".join(
                time_ms(times) if (times := values(groups[size, arm], ":" + phase, "ns")) else "—" for arm in arms) + " |")
        if ("m30" in arms or "m31" in arms):
            print("| encoded save bytes | " + " | ".join(
                f"{median(sizes):,.0f}" if (sizes := values(groups[size, arm], ":save", "bytes")) else "—"
                for arm in arms) + " |")
            print("| saved dirty marker count | " + " | ".join(
                f"{median(markers):,.0f}" if (markers := values(groups[size, arm], ":origin", "dirty-entities")) else "—"
                for arm in arms) + " |")
        stages = ("load", "sealed", "save", "mixed", "reopen", "reopen-check") if ("m30" in arms or "m31" in arms) else ("load", "sealed", "mixed", "reopen", "reopen-check")
        for stage in stages:
            print("| peak process " + stage + " MiB | " + " | ".join(f"{median([r['process_footprint_samples'][stage]['peak_bytes'] / 2**20 for r, _ in groups[size, arm]]):.1f}" if all(stage in r["process_footprint_samples"] for r, _ in groups[size, arm]) else ("—" if stage == "save" and arm not in ("m30", "m31") else "unavailable") for arm in arms) + " |")
        if ("m30" in arms or "m31" in arms):
            for phase in ("load", "save", "reopen"):
                print("| physical disk " + phase + " MiB | " + " | ".join(
                    f"{median(sizes):.2f}" if (sizes := [r["footprint_samples"][phase]["physical_bytes"] / 2**20
                                                        for r, _ in groups[size, arm] if phase in r["footprint_samples"]]) else "—"
                    for arm in arms) + " |")
        print("| physical disk after exit MiB | " + " | ".join(
            f"{median([r['after_exit']['physical_bytes'] / 2**20 for r, _ in groups[size, arm]]):.2f}"
            for arm in arms) + " |")
        print()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    groups = read_runs(args.results)
    arms = tuple(arm for arm in ("m28", "m29", "m30-unsaved", "m30", "m31-unsaved", "m31", "datalevin")
                 if any(a == arm for _, a in groups))
    format_table(groups, arms)


if __name__ == "__main__":
    main()
