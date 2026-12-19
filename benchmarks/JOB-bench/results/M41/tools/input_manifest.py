#!/usr/bin/env python3
"""Inventory physical fixture bytes and verify every independently specified range."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from oracle import GROUPS, group_facts


def inventory(directory, n, hash_files):
    result = []
    for group in GROUPS:
        root = directory / group
        catalog = root / "catalog.tsv"
        lines = catalog.read_text().splitlines()
        assert lines[0] == f"JAVELIN-COLUMNS-SEGMENTS-V1\t{group_facts(n, group)}"
        total = vals = masks = pools = 0
        attributes = defaultdict(list)
        files = {"catalog.tsv"}
        for idx, line in enumerate(lines[1:]):
            attr, kind, width, lo, hi, count = line.split()
            width, lo, hi, count = map(int, (width, lo, hi, count))
            side = attr.split("/")[0]
            assert side in ("source", "target")
            assert 1 <= lo <= hi <= n if side == "source" else n < lo <= hi <= 2*n
            rows = hi - lo + 1
            assert count == (rows - (hi//17 - (lo-1)//17) if attr == "source/value" else rows)
            assert width == (8 if kind == "l" else 4)
            sizes = {".v": rows*width, ".b": (rows+7)//8, ".pool": rows*20 if kind == "s" else 0}
            for extension, expected in sizes.items():
                path = root / f"{idx}{extension}"
                assert path.stat().st_size == expected, path
                files.add(path.name)
            total += count
            vals += sizes[".v"]
            masks += sizes[".b"]
            pools += sizes[".pool"]
            attributes[attr].append((lo, hi, count))
        assert total == group_facts(n, group)
        for attr, ranges in attributes.items():
            start = n+1 if attr.startswith("target/") else 1
            for lo, hi, count in ranges:
                assert lo == start
                start = hi+1
            assert start == (2*n+1 if attr.startswith("target/") else n+1)
        assert files == {p.name for p in root.iterdir()}
        blobs = []
        for name in sorted(files):
            path = root / name
            stat = path.stat()
            entry = {"file": name, "bytes": stat.st_size, "allocated_bytes": stat.st_blocks*512}
            if hash_files:
                with path.open("rb") as stream:
                    entry["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
            blobs.append(entry)
        result.append({"group": group, "facts": total, "attributes": len(attributes),
                       "segments": len(lines)-1, "values_bytes": vals, "bitmap_bytes": masks,
                       "pool_bytes": pools, "files": blobs})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("n", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--no-hash", action="store_true")
    args = parser.parse_args()
    rows = inventory(args.directory, args.n, not args.no_hash)
    args.output.write_text(json.dumps(rows, indent=2) + "\n")
