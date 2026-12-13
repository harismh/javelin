"""Verify both build orders and reuse unchanged Datalevin and prior Javelin recordings."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import benchmark
import snapshots

VARIANTS = ("before", "owner", "inputs", "javelin")


def verify_snapshots(folder, reference):
    plan = json.loads((reference / "config.json").read_text())
    rows = []
    for order, subdir in enumerate(("forward", "reverse")):
        run = folder / subdir
        benchmark.check(json.loads((run / "config.json").read_text()) == plan, "Trace settings changed")
        for engine in VARIANTS:
            for row in snapshots.verify_engine(run, engine, plan):
                row[3] += order * plan["rounds"]
                rows.append(row)
    rows.extend(snapshots.verify_engine(reference, "datalevin", plan))
    snapshots.write_tables(folder, (*VARIANTS, "datalevin"), rows)


def verify_prepared(folder, reference):
    plan = json.loads((folder / "manifest.json").read_text())
    benchmark.check(json.loads((reference / "manifest.json").read_text()) == plan, "YCSB inputs changed")
    benchmark.verify(folder, plan, {"before": (reference, "javelin"),
                                    "datalevin": (reference, "datalevin")})


def check_bytes(path):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    benchmark.check(len(rows) == 36, "Expected three paths, three rounds and four native builds")
    for engine in VARIANTS:
        for name in ("control", "lookup", "query"):
            samples = [r for r in rows if (r["variant"], r["path"]) == (engine, name)]
            benchmark.check(sorted(r["round"] for r in samples) == ["1", "2", "3"] and
                            all(int(r["requests"]) == 10000 and int(r["allocated_bytes"]) >= 0
                                for r in samples), "Invalid allocation samples")
            rate = median(int(r["allocated_bytes"]) / int(r["requests"]) for r in samples)
            print(f"{engine} {name} {rate:.1f} bytes/read")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE)
    args = parser.parse_args()
    reference = HERE.parent / "allocations"
    verify_snapshots(args.results / "snapshots", reference / "snapshots")
    verify_prepared(args.results / "prepared", reference / "prepared")
    check_bytes(args.results / "lookup-bytes.csv")
