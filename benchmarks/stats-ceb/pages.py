#!/usr/bin/env python3
"""Measure typed STATS-CEB pages and check every answer against Datalevin."""
import argparse
import csv
import hashlib
from pathlib import Path
from statistics import median
import subprocess

from transactions import DATA, HERE, ROOT, capture, check_data

FIXTURE = HERE / "pages.edn"
DIGEST = "0043ff6d8e44b47b228c94c71d5d205c5bdf08cecef2f2bbd0c379f00e8326a3"
SIZES = (4096, 16384, 65536, 262144)
IDS = set(range(1, 147))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def rows(path):
    with path.open() as f:
        result = list(csv.reader(f))
    check(result and result[-1] == ["done"], f"Incomplete recording {path}")
    return result


def reference(path):
    records = rows(path)
    check(["checked", "1", "9"] in records, "Missing Datalevin changed fact checks")
    expected = {}
    for line in records:
        if line[0] == "query":
            _, stage, run, q, count, _ = line
            key = int(stage), int(q)
            check(key not in expected and run == "0", "Duplicate reference count")
            expected[key] = int(count)
    check(set(expected) == {(s, i) for s in range(2) for i in IDS}, "Incomplete reference")
    check(any(expected[0, i] != expected[1, i] for i in IDS), "No answer changed")
    return expected


def verify(out, size, answers, runs):
    records = rows(out / f"{size}.csv")
    views, times, copies, pages = {}, {}, [], []
    for row in records:
        if row[0] == "view":
            _, s, r, ns, facts, rev, kind = row
            key = int(s), int(r)
            check(key not in views and kind == "typed" and int(facts) == 4945926
                  and int(rev) == [2, 3, 4, 4][int(s)], f"Bad view {row}")
            views[key] = int(ns)
        elif row[0] == "query":
            stage, run, i, count, ns = map(int, row[1:])
            results = times.setdefault((stage, run), {})
            check(i not in results and count == answers[min(stage, 1), i], f"Wrong query {row}")
            results[i] = ns
        elif row[0] == "copy":
            stage, run, block, n, values, bits, pools, total = map(int, row[1:])
            check(stage == 1 and run == len(copies) and block == size and
                  total == values + bits + pools and pools > 0, f"Copy stats {row}")
            copies.append((n, total))
        elif row[0] == "page":
            pages.append((row[2], int(row[4])))
    keys = {(s, r) for s in range(4) for r in range(runs + 1)}
    check(set(times) == set(views) == keys and all(set(v) == IDS for v in times.values()),
          f"Incomplete query passes at {size}")
    check(all(["checked", str(s), "9"] in records for s in (1, 2, 3)), "Missing edit checks")
    check(len(copies) == runs + 1 and len(set(copies)) == 1, "Inconsistent copies")
    (ready,) = [r for r in records if r[0] == "ready"]
    (reopen,) = [r for r in records if r[0] == "reopen"]
    (compact,) = [r for r in records if r[0] == "compact"]
    _, compact_ns, columns, entities, n, total, peak = map(int, [0, *compact[1:]])
    check((columns, entities) == (7, 5) and (n, total) == copies[0]
          and n == len(pages) and sum(b for _, b in pages) == total
          and peak == max(b for _, b in pages), "Compaction accounting mismatch")
    with (out / f"{size}-memory.csv").open() as f:
        memory = list(csv.DictReader(f))
    check({0, 1, 2, 3} <= {int(r["step"]) for r in memory}, "Missing footprint samples")
    result = dict(block_ids=size, load_ms=int(ready[1])/1e6, reopen_ms=int(reopen[1])/1e6,
                  changed_pages=n, copied_bytes=total, compact_peak_bytes=peak,
                  sparse_bytes=sum(b for a, b in pages if a.startswith(":postLinks/")),
                  dense_bytes=sum(b for a, b in pages if a == ":posts/Score"),
                  compact_ms=compact_ns/1e6,
                  footprint_mib=round(max(int(r["physical_footprint_bytes"]) for r in memory)/2**20, 2))
    for stage, label in enumerate(("base", "edited", "compacted", "reopened")):
        samples = [(stage, r) for r in range(1, runs + 1)]
        result[label + "_view_ms"] = median(views[k] for k in samples)/1e6
        result[label + "_total_ms"] = median(views[k] + sum(times[k].values()) for k in samples)/1e6
    return result


def measure(args, out):
    check_data(args.data)
    if args.tree:
        with (out / "reference.csv").open("xb") as f:
            subprocess.run(["clojure", "-J-Xmx5g", "-M:dev", HERE / "transaction_datalevin.clj",
                            args.data.resolve(), FIXTURE, out / "reference-db", "0", "pages"],
                           cwd=args.tree, stdout=f, check=True)
    reference(out / "reference.csv")
    for size in (reversed(SIZES) if args.descending else SIZES):
        with (out / f"{size}.csv").open("xb") as obs, (out / f"{size}-memory.csv").open("x") as mem:
            command = [args.binary.resolve(), args.data.resolve(), FIXTURE, out / f"{size}-db",
                       str(args.runs), "pages", str(size)]
            with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, bufsize=0) as p:
                try:
                    capture(p, obs, mem)
                finally:
                    if p.poll() is None:
                        p.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--binary", type=Path, default=DATA / "transaction-bench")
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--tree", type=Path, help="Compiled Datalevin tree. Otherwise reuse reference.csv")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--descending", action="store_true", help="Measure largest pages first")
    args = parser.parse_args()
    out = args.out.resolve()
    check(args.runs > 0 and hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == DIGEST, "Invalid fixture or runs")
    if args.action == "run":
        out.mkdir(exist_ok=True, parents=True)
        measure(args, out)
    answers = reference(out / "reference.csv")
    results = [verify(out, s, answers, args.runs) for s in SIZES]
    if args.action == "run":
        with (out / "summary.csv").open("x") as f:
            writer = csv.DictWriter(f, fieldnames=list(results[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(results)
    with (out / "summary.csv").open() as f:
        check(list(csv.DictReader(f)) == [{k: str(v) for k, v in r.items()} for r in results],
              "Summary differs from raw measurements")
    print("Verified", len(SIZES) * 4 * (args.runs + 1) * len(IDS), "counts including warm-ups")
    print("Changed queries", [i for i in sorted(IDS) if answers[0, i] != answers[1, i]])


if __name__ == "__main__":
    main()
