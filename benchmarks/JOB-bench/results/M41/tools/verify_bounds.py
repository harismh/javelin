#!/usr/bin/env python3
"""Verify archived bounds offline, or collect them once from the closed scale fixture."""

import argparse
import ctypes as c
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct


def read_metadata(directory):
    """Open a private, quiescent fixture read-only. Never copy a payload into Python."""
    readonly, notls, nolock = 0x20000, 0x200000, 0x400000
    first, next_key, notfound = 0, 8, -30798
    stat = (directory / "data.mdb").stat()
    lib = c.CDLL(str(Path("target/jank/libdlmdb.dylib").resolve()))

    class Value(c.Structure):
        _fields_ = [("size", c.c_size_t), ("data", c.c_void_p)]

    def check(status):
        if status:
            raise RuntimeError(f"DLMDB returned {status}")

    env, txn, cursor = c.c_void_p(), c.c_void_p(), c.c_void_p()
    db, key, value = c.c_uint(), Value(), Value()
    sizes, metadata = {}, {}
    check(lib.mdb_env_create(c.byref(env)))
    try:
        # NOLOCK keeps even the lock file untouched. All writers must be closed.
        check(lib.mdb_env_open(env, os.fsencode(directory), readonly | notls | nolock, 0))
        check(lib.mdb_txn_begin(env, None, readonly, c.byref(txn)))
        check(lib.mdb_dbi_open(txn, None, 0, c.byref(db)))
        check(lib.mdb_cursor_open(txn, db, c.byref(cursor)))
        op = first
        while True:
            status = lib.mdb_cursor_get(cursor, c.byref(key), c.byref(value), op)
            if status == notfound:
                break
            check(status)
            name = c.string_at(key.data, key.size).decode()
            sizes[name] = value.size
            if name == "javelin/header" or name.endswith(("/catalog.tsv", "/stats.edn")):
                metadata[name] = c.string_at(value.data, value.size).decode()
            op = next_key
    finally:
        if cursor.value:
            lib.mdb_cursor_close(cursor)
        if txn.value:
            lib.mdb_txn_abort(txn)
        lib.mdb_env_close(env)
    return {"db_bytes": stat.st_size, "keys": sizes, "metadata": metadata}, stat.st_blocks * 512


def reference_bounds(lo, hi, owners, shuffled):
    """Find the extreme reachable target IDs for this slice of zero-based owners."""
    if not shuffled:
        # Only the two end blocks can supply the extrema of a clustered slice.
        left = range(lo, min(hi + 1, lo + 4))
        right = range(max(lo, hi - 3), hi + 1)
        return owners + 1 + min(i & ~2 for i in left), owners + 1 + max(i & ~2 for i in right)
    if hi - lo < 8192:
        # The last segment can be very short and reach only interior targets.
        refs = [owners + 1 + ((i * 104729 % owners) & ~2) for i in range(lo, hi + 1)]
        return min(refs), max(refs)

    # Clearing bit one gives each reachable target two possible source indices.
    # Invert the permutation for both and test membership in this segment.
    inverse = pow(104729, -1, owners)

    def extreme(descending):
        blocks = range(0, owners, 4)
        for base in reversed(blocks) if descending else blocks:
            for offset in (1, 0) if descending else (0, 1):
                rank = base + offset
                if any(lo <= (i * inverse) % owners <= hi for i in (rank, rank + 2)):
                    return owners + 1 + rank
        raise AssertionError("No reference in a nonempty segment")

    return extreme(False), extreme(True)


def expected_bounds(attr, first, last, owners):
    side, field = attr.split("/")
    start = owners + 1 if side == "target" else 1
    lo, hi = first - start, last - start
    assert 0 <= lo <= hi < owners
    if field == "rank":
        return lo, hi
    if field == "value":
        # Every seventeenth owner lacks the negative ID value.
        return -(last - (last % 17 == 0)), -(first + (first % 17 == 0))
    if field == "label":
        def prefix(index):
            words = struct.unpack(">4I", f"{side[0]}{index:015}".encode("ascii"))
            return "[" + " ".join(map(str, words)) + "]"
        return prefix(lo), prefix(hi)
    if field in ("clustered", "shuffled"):
        return reference_bounds(lo, hi, owners, field == "shuffled")
    assert re.fullmatch(r"p\d+", field)
    shift = int(field[1:]) * 17
    if (lo + shift) // 1024 != (hi + shift) // 1024:
        return 0, 1023
    return (lo + shift) % 1024, (hi + shift) % 1024


def check_bounds(saved, inputs, allocated, owners=152_000_000):
    sizes = saved["keys"]
    metadata = saved["metadata"]
    assert all(sizes[k] == len(v.encode()) for k, v in metadata.items())
    assert len(inputs) == 15
    attrs = set()
    facts = segments = stats_bytes = files = input_bytes = 0
    for group, entry in enumerate(inputs, 1):
        key = f"column/{group}/"
        for file in entry["files"]:
            assert sizes[key + file["file"]] == file["bytes"]
            files += 1
            input_bytes += file["bytes"]
        catalog = metadata[key + "catalog.tsv"]
        original = next(f for f in entry["files"] if f["file"] == "catalog.tsv")
        assert sha256(catalog.encode()).hexdigest() == original["sha256"]
        header, *lines = catalog.splitlines()
        assert header.split() == ["JAVELIN-COLUMNS-SEGMENTS-V1", str(entry["facts"])]
        facts += entry["facts"]
        assert len(lines) == entry["segments"]
        segments += len(lines)
        entries = []
        for slot, line in enumerate(lines):
            attr, code, width, first, last, count = line.split()
            attrs.add(attr)
            rows = int(last) - int(first) + 1
            assert sizes[f"{key}{slot}.v"] == rows * int(width)
            assert sizes[f"{key}{slot}.b"] == (rows + 7) // 8
            assert sizes[f"{key}{slot}.pool"] == (20 * rows if code == "s" else 0)
            low, high = expected_bounds(attr, int(first), int(last), owners)
            kind = "prefix" if code == "s" else "integer"
            entries.append(
                f'[{{:id {slot}, :attr :{attr}, :type "{code}", :width {width}, '
                f':lo {first}, :hi {last}, :count {count}}} '
                f'{{:kind :{kind}, :min {low}, :max {high}}}]'
            )
        body = "{:version 1, :entries [" + " ".join(entries) + "]}"
        checksum = 2166136261
        for byte in body.encode():
            checksum = ((checksum ^ byte) * 16777619) & 0xffffffff
        assert metadata[key + "stats.edn"] == f"{checksum}\n{body}", entry["group"]
        stats_bytes += sizes[key + "stats.edn"]
    header = metadata["javelin/header"]
    assert re.search(rf":facts {facts}\b", header)
    assert re.search(rf":high-id {2 * owners}\b", header)
    assert re.search(r":revision 15\b", header)
    assert len(attrs) == 71 and facts == len(attrs) * owners - owners // 17
    assert len(sizes) == files + len(inputs) + 1
    return {
        "revision": 15, "facts": facts, "highest_id": 2 * owners,
        "groups": len(inputs), "attributes": len(attrs), "segments": segments,
        "verified_bounds": segments, "catalogs_and_blobs": files, "input_bytes": input_bytes,
        "stats_bytes": stats_bytes, "store_bytes": saved["db_bytes"],
        "allocated_bytes": allocated, "max_value_bytes": max(sizes.values()),
    }


def verify(report, extract=None):
    inputs = json.loads((report / "input-manifest.json").read_text())
    data = report / "storage-metadata.json.gz"
    summary = report / "storage-audit.json"
    if extract is not None:
        if summary.exists() or data.exists():
            raise FileExistsError("Use a fresh report directory for extraction")
        saved, allocated = read_metadata(extract)
        audit = check_bounds(saved, inputs, allocated)
        with gzip.open(data, "xt") as f:
            json.dump(saved, f, sort_keys=True)
        with summary.open("x") as f:
            json.dump(audit, f, indent=2)
            f.write("\n")
    else:
        with gzip.open(data, "rt") as f:
            saved = json.load(f)
        audit = json.loads(summary.read_text())
        assert check_bounds(saved, inputs, audit["allocated_bytes"]) == audit
    print(f"Verified {audit['facts']:,} facts in the catalogs and "
          f"{audit['verified_bounds']:,} stored bounds ({audit['stats_bytes']:,} bytes).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, nargs="?", default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--extract", type=Path, metavar="DB",
                        help="read a closed revision 15 scale store with no concurrent writers")
    args = parser.parse_args()
    verify(args.report, args.extract)
