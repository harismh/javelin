#!/usr/bin/env python3
"""Checked fresh-process scan pairs, including held-out predicate shapes."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "M42/tools"))
sys.path.insert(0, str(HERE.parents[1] / "M41/tools"))
sys.path.insert(0, str(HERE.parents[1] / "M40/tools"))
from query42 import record
from sample import run, validate_memory
from oracle import edn


STANDARD = (
    "payload-source-broad", "payload-target-broad", "out-of-core-join",
    "wide-prefix-join", "numeric-selective", "numeric-broad",
    "string-selective", "cluster-selective-count", "shuffle-selective-count",
    "cluster-broad-count", "shuffle-broad-count", "shuffle-broad-min",
)
HELD_OUT = ("source-dense13", "target-prefix32", "source-sparse7", "source-mixed9", "source-dense-min5",
            "source-fused-min")


def periodic_count(n, qualifying):
    allowed = [i for i in range(1024) if qualifying(i)]
    blocks, remainder = divmod(n, 1024)
    return blocks * len(allowed) + sum(i < remainder for i in allowed)


def payload_fields(side, fields):
    return " ".join(f"[?e :{side}/p{field} ?p{field}] [(not= ?p{field} 0)]" for field in fields)


def held_out(shape, n):
    # Use distinct column sets, selectivities and physical widths. A separate
    # residue oracle bypasses Javelin's planner and data reader.
    if shape == "source-fused-min":
        form = "[:find (min ?value) :where [?e :source/value ?value] [?e :source/p0 ?p] [(<= 128 ?p 900)]]\n"
        last = next(e for e in range(n, 0, -1) if e % 17 and 128 <= (e-1)%1024 <= 900)
        return form, [[-last]]
    if shape in ("payload-source-broad", "payload-target-broad"):
        side, fields, prefix, condition = shape.split("-")[1], range(32), n, ""
    elif shape == "source-dense13":
        side, fields, prefix, condition = "source", range(0, 26, 2), n, ""
    elif shape == "target-prefix32":
        side, fields, prefix = "target", range(32), n // 8 + 127
        condition = f"[?e :target/rank ?rank] [(< ?rank {prefix})]"
    elif shape == "source-sparse7":
        side, fields, prefix = "source", range(1, 7), n
        condition = "[?e :source/p0 ?rare] [(= ?rare 1)]"
    elif shape == "source-mixed9":
        side, fields, prefix = "source", range(8), n
        omitted = n // 2 + 123
        condition = f'[?e :source/label ?label] [(not= ?label "s{omitted:015d}")]'
    elif shape == "source-dense-min5":
        side, fields, prefix = "source", (0, 3, 7, 11, 19), n
        condition = "[?e :source/rank ?rank]"
    else:
        raise ValueError(shape)
    clauses = f"{condition} {payload_fields(side, fields)}"
    def qualifying(i):
        return (shape != "source-sparse7" or i == 1) and all((i + 17 * field) % 1024 for field in fields)
    if shape == "source-dense-min5":
        form = f"[:find (min ?rank) :where {clauses}]\n"
        answer = [[next(i for i in range(prefix) if qualifying(i))]]
    else:
        form = f"[:find (count ?e) . :where {clauses}]\n"
        answer = periodic_count(prefix, qualifying)
        if shape == "source-mixed9" and qualifying(omitted % 1024):
            answer -= 1
    return form, answer


def run_one(args, shape, revision, label):
    build = args.builds[revision]
    if shape in STANDARD and args.mode == "plain":
        record(args.output, build, args.database, args.input, args.n, shape, revision, "query", label)
        return
    if shape in STANDARD and shape not in ("payload-source-broad", "payload-target-broad"):
        raise ValueError("Use the prior access trace driver for standard shapes")
    form, expected = held_out(shape, args.n)
    form_path = args.output / f"{shape}.edn"
    form_path.write_text(form)
    prefix = args.output / label
    print(label, flush=True)
    run(prefix, [build / "adaptive43", args.mode, args.database, shape, form_path, edn(expected)])
    lines = prefix.with_suffix(".ednl").read_text().splitlines()
    assert f':shape "{shape}"' in lines[0] and ":revision 15" in lines[0]
    assert re.search(r":result " + re.escape(edn(expected)) + r"(?=[, }])", lines[0]), lines
    assert ':stage :done' in lines[-1], lines
    prefix.with_suffix(".run.json").write_text(json.dumps({
        "shape": shape, "revision": revision, "owners": args.n,
        "expected": expected, "mode": args.mode, "store_revision": 15,
    }, indent=2) + "\n")
    print(lines[0], flush=True)


def summarize(output):
    groups = defaultdict(list)
    for manifest in sorted(output.glob("*.run.json")):
        meta = json.loads(manifest.read_text())
        prefix = manifest.with_name(manifest.name.removesuffix(".run.json"))
        lines = prefix.with_suffix(".ednl").read_text().splitlines()
        answer = edn(meta["expected"])
        assert re.search(r":result " + re.escape(answer) + r"(?=[, }])", lines[0]), lines[0]
        memory = validate_memory(prefix)
        elapsed = int(re.search(r":elapsed-ns (\d+)", lines[0])[1]) / 1e9
        groups[(meta["shape"], meta["revision"], meta["mode"])].append({
            "label": prefix.name, "seconds": elapsed, "answer": meta["expected"],
            "disk_read_bytes": memory["last_sample_disk_read_bytes"],
            "peak_footprint_bytes": memory["peak_physical_footprint_bytes"],
            "peak_resident_bytes": memory["peak_resident_bytes"],
            "samples": memory["samples"], "plan_and_result": lines[0],
            **({"diagnostic": lines[1]} if meta["mode"] == "diagnostic" else {}),
        })
    result = [{"shape": shape, "engine": revision, "mode": mode,
               "median_seconds": median(x["seconds"] for x in rows if "-prime-" not in x["label"])
                   if any("-prime-" not in x["label"] for x in rows) else median(x["seconds"] for x in rows),
               "observations": rows}
              for (shape, revision, mode), rows in sorted(groups.items())]
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--n", type=int, default=152000000)
    parser.add_argument("--build", nargs=2, action="append", metavar=("REVISION", "BUILD_DIR"))
    parser.add_argument("--shapes", nargs="+", choices=STANDARD + HELD_OUT)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--label", default="pair")
    parser.add_argument("--mode", choices=("plain", "diagnostic"), default="plain")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if not args.summary_only:
        args.builds = {rev: Path(path) for rev, path in args.build}
        revisions = list(args.builds)
        for shape in args.shapes:
            for r in range(args.rounds):
                order = revisions[::-1] if (r % 2 == 1) != args.reverse else revisions
                for revision in order:
                    run_one(args, shape, revision, f"{shape}-{revision}-{args.label}-{r}")
    summarize(args.output)
