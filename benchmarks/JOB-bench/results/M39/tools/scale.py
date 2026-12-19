#!/usr/bin/env python3
"""Run and verify actual two-stage segmented column admissions and compiled queries."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from collections import defaultdict

from sample import run, validate_memory

MODES = ("fill-one", "check-one", "verify-one", "fill-two", "check-two", "verify-two")
GROUPS = ("rank", "name", "reference", "value", "dimension")
U32_MAX = 2**32 - 1


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def stat(path):
    info = path.stat()
    return {"bytes": info.st_size, "allocated_bytes": info.st_blocks * 512}


def inspect_input(directory, n, manifest):
    expected = dict(zip(GROUPS, (n, n, n, n - n // 17, 2048)))
    totals = {}
    with manifest.open("w", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(("path", "bytes", "allocated_bytes", "sha256"))
        for group, facts in expected.items():
            path = directory / group
            lines = (path / "catalog.tsv").read_text().splitlines()
            assert lines[0] == f"JAVELIN-COLUMNS-SEGMENTS-V1\t{facts}"
            observed = 0
            sizes = defaultdict(int)
            allocation = 0
            for ordinal, row in enumerate(lines[1:]):
                attr, t, width, lo, hi, count = row.split("\t")
                width, lo, hi, count = map(int, (width, lo, hi, count))
                assert 0 < lo <= hi and count <= hi - lo + 1
                assert (path / f"{ordinal}.v").stat().st_size == width * (hi - lo + 1)
                assert (path / f"{ordinal}.b").stat().st_size == (hi - lo + 8) // 8
                observed += count
            assert observed == facts
            for file in sorted(path.iterdir()):
                info = stat(file)
                assert info["bytes"] <= U32_MAX
                sizes[file.suffix.lstrip(".")] += info["bytes"]
                allocation += info["allocated_bytes"]
                writer.writerow((str(file.relative_to(directory)), info["bytes"], info["allocated_bytes"], digest(file)))
            totals[group] = {
                "facts": observed, "segments": len(lines) - 1,
                "bytes_by_file_kind": dict(sizes), "allocated_bytes": allocation,
            }
    return totals


def eligible(i):
    return (i - 1) % 1024 < 256 and i % 17 != 0


def label(prefix, i):
    return f'{prefix}d{i:010d}'


def expected_queries(n):
    period = 17 * 1024
    joined = (n // period) * sum(eligible(i) for i in range(1, period + 1))
    joined += sum(eligible(i) for i in range(1, n % period + 1))
    ids = [i for i in range(max(1, n - 10000), n + 1) if eligible(i)]
    dimension = n + 1 + min((i - 1) % 1024 for i in ids)
    return {
        "check-one": {
            "rank-count": str(n),
            "rank-tail-min": f"[[{n-100}]]",
            "full-name-min": f'[["{label("r", 1)}"]]',
            "tail-name-min": f'[["{label("r", n-100)}"]]',
            "tail-name-equality": f"[[{n}]]",
        },
        "check-two": {
            "present-values": str(n - n // 17),
            "joined-count": str(joined),
            "joined-minima": f'[[{ids[0]} "{label("r", ids[0])}" "{label("g", dimension)}" {-ids[-1]}]]',
        },
    }


def verify_stage(path, mode, n, inputs=None):
    lines = path.read_text().splitlines()
    assert lines[-1] == f'{{:stage :done, :mode "{mode}", :roots {n}}}'
    assert not any(line.startswith("#error") for line in lines)
    if mode.startswith("fill"):
        counts = [(group, int(facts)) for group, facts in
                  (re.search(r':group "([^"]+)", .*:receipt \{:facts (\d+)', line).groups()
                   for line in lines[:-1])]
        expected = [("rank", n), ("name", n)] if mode == "fill-one" else [
            ("reference", n), ("value", n - n // 17), ("dimension", 2048)
        ]
        assert counts == expected
    elif mode.startswith("verify"):
        checked = {}
        for line in lines[:-1]:
            group, files, size = re.search(r':stage :bytes, :group "([^"]+)", :files (\d+), :bytes (\d+)', line).groups()
            checked[group] = (int(files), int(size))
        groups = GROUPS[:2] if mode == "verify-one" else GROUPS[2:]
        assert tuple(checked) == groups
        assert inputs is not None
        for group, (files, size) in checked.items():
            assert files == 3 * inputs[group]["segments"] + 1
            assert size == sum(inputs[group]["bytes_by_file_kind"].values())
    elif mode.startswith("check"):
        stage_one = mode == "check-one"
        facts = 2 * n if stage_one else 4 * n - n // 17 + 2048
        rev = 2 if stage_one else 5
        assert lines[0].startswith(f"{{:stage :layout, :facts {facts}, :revision {rev},")
        layout = {}
        pattern = (r":([a-z/]+) \{:facts (\d+), :segments (\d+), :max-values-bytes (\d+),"
                   r" :max-pool-bytes (\d+), :values-bytes (\d+), :pool-bytes (\d+), :bitmap-bytes (\d+)\}")
        for attr, count, segments, max_values, max_pool, values, pool, bitmap in re.findall(pattern, lines[0]):
            count, segments, max_values, max_pool, values, pool, bitmap = map(
                int, (count, segments, max_values, max_pool, values, pool, bitmap)
            )
            assert segments > 0 and 0 < max_values <= U32_MAX and 0 <= max_pool <= U32_MAX
            layout[attr] = (count, values, pool)
        expected_layout = {"root/rank": (n, n * 8, 0), "root/name": (n, n * 4, n * 16)}
        if not stage_one:
            expected_layout.update({
                "root/ref": (n, n * 4, 0), "root/value": (n - n // 17, n * 8, 0),
                "dim/bucket": (1024, 8192, 0), "dim/label": (1024, 4096, 16384),
            })
        assert layout == expected_layout and sum(row[0] for row in layout.values()) == facts
        expected = expected_queries(n)[mode]
        measured = {}
        methods = {}
        for line in lines[1:-1]:
            query, ns, method = re.search(r":query :([a-z-]+), :elapsed-ns (\d+), :method :([a-z-]+),", line).groups()
            result = re.search(r":result (.*?), :form ", line).group(1)
            assert int(ns) > 0 and query not in measured
            measured[query] = result
            methods[query] = method
        assert measured == expected, (measured, expected)
        for query, method in methods.items():
            if query == "rank-tail-min":
                assert method == "semijoin-minima"
            elif query in {"rank-count", "present-values", "joined-count"}:
                assert method == ("windowed-weighted-tree" if n > 134217728 else "weighted-tree")
            else:
                assert method == ("windowed-semijoin-minima" if n > 134217728 else "semijoin-minima")


def verify(output, n):
    inputs = json.loads((output / "metadata.json").read_text())["input"]
    for mode in MODES:
        verify_stage(output / f"{mode}.ednl", mode, n, inputs)
        validate_memory(output / mode)
    print(f"Verified all 8 compiled query observations and all persisted bytes in 5 admitted groups for {n:,} roots.")


def collect(args):
    assert not args.database.exists()
    args.output.mkdir(parents=True, exist_ok=False)
    metadata = {
        "roots": args.roots,
        "binary_sha256": digest(args.binary),
        "free_bytes_before": shutil.disk_usage(args.output).free,
        "input": inspect_input(args.input, args.roots, args.output / "input.tsv"),
        "reserve_before_admission": args.reserve,
        "stages": {},
    }
    n = args.roots
    if args.reserve:
        reserve = subprocess.check_output(
            [args.binary, "reserve", args.database, args.input, str(n)], text=True
        )
        assert reserve.splitlines() == [
            "{:stage :reserve, :map-bytes 68719476736}",
            f'{{:stage :done, :mode "reserve", :roots {n}}}',
        ]
        (args.output / "reserve.ednl").write_text(reserve)
    for mode in MODES:
        print("Starting", mode, flush=True)
        metadata["stages"][mode] = {
            **run(args.output / mode, [args.binary, mode, args.database, args.input, str(n)]),
            "store": stat(args.database / "data.mdb"),
        }
        verify_stage(args.output / f"{mode}.ednl", mode, n, metadata["input"])
        if mode.startswith("verify"):
            metadata["stages"][mode]["store"]["sha256"] = digest(args.database / "data.mdb")
        (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
        print(json.dumps(metadata["stages"][mode]), flush=True)
    metadata["free_bytes_after"] = shutil.disk_usage(args.output).free
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    verify(args.output, n)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--roots", type=int, required=True)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--reserve", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.output, args.roots)
    else:
        collect(args)
