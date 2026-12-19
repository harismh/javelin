#!/usr/bin/env python3
"""Measure matched admission, physical size and checked native integer scans."""
import argparse
from array import array
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "M40/tools"))
sys.path.insert(0, str(HERE.parents[1] / "M41/tools"))
import sample as sampler
from sample import run, validate_memory
from oracle import GROUPS as SCALE_GROUPS, group_facts, edn

GROUPS = ("constant", "signed", "offset", "dictionary", "ascending", "random", "sparse", "drift")


def layout_bytes(path):
    st = path.stat()
    return {"bytes": st.st_size, "allocated_bytes": st.st_blocks * 512}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def input_fingerprint(directory):
    paths=sorted(path for path in directory.rglob("*") if path.is_file())
    value=hashlib.sha256()
    for path in paths:
        value.update(str(path.relative_to(directory)).encode()+b"\0"+bytes.fromhex(digest(path)))
    return {"files":len(paths),"sha256":value.hexdigest()}


def admission(args, database, build, engine):
    # Use the same public fill-columns-lazy! transaction for every input group.
    groups = SCALE_GROUPS if args.fixture == "scale" else GROUPS
    if args.fixture == "scale":
        binary = build / "scale41"
    else:
        binary = build / "compression44"
    rows = []
    for i, group in enumerate(groups, start=1):
        expected = group_facts(args.n, group) if args.fixture == "scale" else (
            args.n // 17 if group == "sparse" else args.n)
        prefix = args.output / f"{engine}-admit-{group}"
        command = [binary, "admit", database, args.input, args.n, group]
        if args.fixture=="scale":
            command.append("nil")
        memory = run(prefix, command)
        line = prefix.with_suffix(".ednl").read_text().splitlines()[0]
        assert f':group "{group}"' in line and f":revision {i}" in line
        assert re.search(rf":facts {expected}(?=[, }}])", line), line
        elapsed = int(re.search(r":elapsed-ns (\d+)", line)[1]) / 1e9
        physical = layout_bytes(database / "data.mdb")
        rows.append({"group": group, "facts": expected, "seconds": elapsed,
                     "data_file_bytes": physical["bytes"], "allocated_bytes": physical["allocated_bytes"],
                     "disk_read_bytes":memory["last_sample_disk_read_bytes"],
                     "peak_footprint_bytes": memory["peak_physical_footprint_bytes"],
                     "peak_resident_bytes": memory["peak_resident_bytes"]})
        print(engine, rows[-1], flush=True)
    prefix = args.output / f"{engine}-layout"
    command = [binary, "layout", database, args.input, args.n, len(groups) if args.fixture == "scale" else "-"]
    if args.fixture=="scale":
        command.append("nil")
    run(prefix, command)
    if args.fixture == "scale":
        line=prefix.with_suffix(".ednl").read_text().splitlines()[0]
        # The original physical statistics are still logical-value bounds.
        # Encoding must leave a valid bound on every persisted segment.
        attributes=re.findall(r":([\w]+/[\w]+) \{([^}]+)\}",line)
        assert len(attributes)==71,len(attributes)
        for attr,body in attributes:
            fields={key:int(value) for key,value in re.findall(r":([\w-]+) (\d+)",body)}
            assert fields["stats-segments"]==fields["segments"],(attr,fields)
        assert sum(int(re.search(r":facts (\d+)",body)[1]) for _,body in attributes)==sum(row["facts"] for row in rows)
    run(args.output/f"{engine}-encodings",[build/"compression44","encoding-summary",database,args.input,args.n,"-"])
    return {"groups": rows, "total_admission_seconds": sum(row["seconds"] for row in rows),
            "storage": {**layout_bytes(database/"data.mdb"),"sha256":digest(database/"data.mdb")}}


def values_for(input_dir, group, n):
    values = array("q")
    present = bytearray()
    catalog = (input_dir / group / "catalog.tsv").read_text().splitlines()[1:]
    for i, line in enumerate(catalog):
        _, typ, width, lo, hi, facts = line.split("\t")
        lo, hi, facts = map(int, (lo, hi, facts))
        assert (typ, width) == ("l", "8") and lo == len(values) + 1
        with (input_dir / group / f"{i}.v").open("rb") as raw:
            values.fromfile(raw, hi - lo + 1)
        bits = (input_dir / group / f"{i}.b").read_bytes()
        if facts == hi - lo + 1:
            present.extend(b"\1" * facts)
        else:
            present.extend((bits[offset // 8] >> (offset % 8)) & 1 for offset in range(hi - lo + 1))
    assert len(values) == len(present) == n
    return values, present


def prepare_queries(input_dir, n):
    # Independent scanner reads the raw input bytes and their validity bitmaps.
    values = {name: values_for(input_dir, name, n) for name in GROUPS}
    conditions = {
        "constant": ("(not= ?v 0)", lambda v: v != 0),
        "signed": ("(< ?v 0)", lambda v: v < 0),
        "offset": ("(< ?v -9223372036854766592)", lambda v: v < -9223372036854766592),
        "dictionary": ("(not= ?v 0)", lambda v: v != 0),
        "ascending": (f"(<= {n//8} ?v {n*7//8})", lambda v: n // 8 <= v <= n * 7 // 8),
        "random": ("(< ?v 0)", lambda v: v < 0),
        "sparse": (f"(< ?v -{n//2})", lambda v: v < -(n // 2)),
        "drift": ("(not= ?v 1152921504606846995)", lambda v: v != 1152921504606846995),
    }
    queries = {}
    for group, (predicate, test) in conditions.items():
        raw, present = values[group]
        expected = sum(bool(p) and test(v) for v, p in zip(raw, present))
        body = f"[?e :heldout/{group} ?v] [{predicate}]"
        queries[group] = (f"[:find (count ?e) . :where {body}]", expected)
    # An aggregate consumes the decoded signed values after a predicate, with
    # expected answers computed directly from raw rows and bitmap validity.
    raw, present = values["dictionary"]
    queries["dictionary-minimum"] = ("[:find (min ?v) :where [?e :heldout/dictionary ?v] [(< ?v 1)]]",
                                      [[min(v for v, p in zip(raw, present) if p and v < 1)]])
    selected = ("signed", "offset", "dictionary", "random", "sparse")
    joined = zip(*(zip(*values[group]) for group in selected))
    checks = [conditions[group][1] for group in selected]
    expected = sum(all(p and check(v) for (v, p), check in zip(row, checks)) for row in joined)
    body = " ".join(f"[?e :heldout/{group} ?{group}] [{conditions[group][0].replace('?v', f'?{group}')} ]"
                    for group in selected)
    queries["mixed-five"] = (f"[:find (count ?e) . :where {body}]", expected)
    return queries


def point_oracle(input_dir, n):
    # Cover each physical segment boundary, missing/present bitmap positions
    # and deterministic random owners. Read all expected values from raw data.
    ids = {1, n, 16, 17, 18, 33, 34, 35}
    catalog = (input_dir / GROUPS[0] / "catalog.tsv").read_text().splitlines()[1:]
    for line in catalog:
        _, _, _, lo, hi, _ = line.split("\t")
        for boundary in (int(lo), int(hi)):
            ids.update((boundary-1,boundary,boundary+1))
    ids.update(1 + (123456 + i*104729*13)%n for i in range(512))
    ids = sorted(eid for eid in ids if 1 <= eid <= n)
    columns = {name:values_for(input_dir,name,n) for name in GROUPS}
    records = []
    for eid in ids:
        attrs = [f":heldout/{name} {raw[eid-1]}" for name,(raw,present) in columns.items() if present[eid-1]]
        records.append(f"[{eid} {{:db/id {eid} {' '.join(attrs)}}}]")
    return "[" + "\n".join(records) + "]\n",len(ids)


def score_queries(args, builds, databases):
    forms = prepare_queries(args.input, args.n)
    points_file = args.output / "points.edn"
    points, point_count = point_oracle(args.input, args.n)
    points_file.write_text(points)
    results = {}
    arms = list(builds)
    for name, (form, expected) in forms.items():
        form_file = args.output / f"{name}.edn"
        form_file.write_text(form + "\n")
        results[name] = {engine: [] for engine in arms}
        # Prime both arms before the two reversed timed pairs.
        schedule = [(engine, "prime") for engine in arms]
        schedule.extend((engine, str(i)) for i in range(2) for engine in (arms if i == 0 else arms[::-1]))
        for engine, trial in schedule:
            prefix = args.output / f"{name}-{engine}-{trial}"
            run(prefix, [builds[engine] / "adaptive43", "plain", databases[engine], name, form_file, edn(expected)])
            line = prefix.with_suffix(".ednl").read_text().splitlines()[0]
            assert re.search(r":result " + re.escape(edn(expected)) + r"(?=[, }])", line), line
            elapsed = int(re.search(r":elapsed-ns (\d+)", line)[1]) / 1e9
            memory = validate_memory(prefix)
            results[name][engine].append({"trial":trial, "answer":expected, "seconds":elapsed,
                                          "disk_read_bytes":memory["last_sample_disk_read_bytes"],
                                          "peak_resident_bytes":memory["peak_resident_bytes"],
                                          "peak_footprint_bytes":memory["peak_physical_footprint_bytes"]})
        print(name, {engine:median(r["seconds"] for r in observations if r["trial"] != "prime")
                     for engine, observations in results[name].items()}, flush=True)
    results["point-entities"] = {}
    for engine in arms:
        prefix = args.output / f"points-{engine}"
        run(prefix,[builds[engine] / "compression44","points",databases[engine],points_file,args.n,"-"])
        line = prefix.with_suffix(".ednl").read_text().splitlines()[0]
        assert re.search(rf":count {point_count}(?=[, }}])",line),line
        clocks = list(map(int,re.search(r":elapsed-ns \[([^\]]+)\]",line)[1].split()))
        assert len(clocks) == point_count
        results["point-entities"][engine] = {"rows_verified":point_count,"median_ns":median(clocks),
                                            "max_ns":max(clocks),"clock_sum_ns":sum(clocks)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--fixture", choices=("scale", "heldout"), required=True)
    parser.add_argument("--arm", nargs=3, action="append", required=True, metavar=("ENGINE", "BUILD", "DATABASE"))
    parser.add_argument("--skip-admission", action="store_true")
    parser.add_argument("--skip-queries", action="store_true")
    args = parser.parse_args()
    # Held-out stores are memory resident and individual scans can take only
    # milliseconds. Keep the full-scale predecessor's usual 100 ms sampling.
    if args.fixture == "heldout":
        sampler.INTERVAL = 0.01
    args.output.mkdir(parents=True, exist_ok=False)
    builds = {engine:Path(build) for engine, build, _ in args.arm}
    databases = {engine:Path(database) for engine, _, database in args.arm}
    summary = {"fixture":args.fixture, "owners":args.n, "sample_interval_seconds":sampler.INTERVAL}
    if not args.skip_admission:
        summary["admission"] = {}
        for engine in builds:
            assert not databases[engine].exists(), databases[engine]
            if args.fixture=="heldout":
                # Both small stores admit the same previously read raw input;
                # priming happens outside the native group clocks.
                fingerprint=input_fingerprint(args.input)
                if "input_prime" in summary:
                    assert fingerprint==summary["input_prime"]
                else:
                    summary["input_prime"]=fingerprint
            summary["admission"][engine] = admission(args, databases[engine], builds[engine], engine)
            (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if not args.skip_queries and args.fixture == "heldout":
        summary["queries"] = score_queries(args, builds, databases)
        if "admission" in summary:
            for engine,database in databases.items():
                expected=summary["admission"][engine]["storage"]["sha256"]
                assert digest(database/"data.mdb")==expected
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
