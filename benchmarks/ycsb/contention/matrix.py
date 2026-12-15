#!/usr/bin/env python3
"""Run matched YCSB processes serially. See ../m0.md for the build layout."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import steady
import profile_steady as profiler
from benchmark import check, digest


def cases(phase, builds):
    if phase == "recovery":
        for build in builds:
            yield build, "datalog-b", None, [8]
    elif phase == "points":
        for mode in steady.POINT_MODES:
            for build in builds:
                if mode == "consume" and build == "datalevin":
                    continue
                yield build, "datalog-c", mode, [4, 8, 14]
    else:
        pairs = ["datalog-a", "kv-a", "datalog-b", "kv-b"]
        if phase == "mixed":
            pairs = ["kv-c", "kv-e", *pairs]
        if phase in ("application", "pages"):
            pairs = ["datalog-a", "datalog-b"]
        if phase == "stalls":
            # Both mixes crossed a two-worker deadline by over one second.
            pairs = ["kv-a", "datalog-b"]
        # A trace holds one process-wide buffer for a single replay.
        widths = {"writes": [8], "pages": [8], "stalls": [2]}.get(phase, [2, 4, 8])
        if phase == "application" and "trace" in builds:
            widths = [8]
        for i, pair in enumerate(pairs):
            for build in (builds if i % 2 == 0 else reversed(builds)):
                yield build, pair, None, widths


def prepare(work, fixture, plan):
    manifest = work / "manifest.json"
    if manifest.exists():
        check(json.loads(manifest.read_text()) == plan, f"Changed settings for {work}")
    else:
        work.mkdir(parents=True)
        (work / "inputs").symlink_to(fixture / "inputs", target_is_directory=True)
        shutil.copyfile(fixture / "patterns.csv.gz", work / "patterns.csv.gz")
        manifest.write_text(json.dumps(plan, indent=2) + "\n")
    steady.check_plan(work, plan)


def profiles(args, root, fixture):
    check(set(args.builds) <= {"base", "single", "guard", "both", "full"},
          "Profiles require native binaries")
    output = root / args.output
    rows = []
    for build in args.builds:
        binary = root / f"bin-{build}" / "steady-bench"
        for mode in ("vector", "consume", "kv"):
            if (mode == "kv" and build not in ("full", "base")) or (mode != "kv" and build == "full"):
                continue
            api = "kv" if mode == "kv" else "datalog"
            mixes = profiler.CASES if mode == "kv" else (("c", steady.STRIDE["c"]),)
            widths = [8] if mode == "kv" else [8, 14]
            path = output / f"{build}-{mode}"
            if not args.verify:
                for mix, stride in mixes:
                    for width in widths:
                        print(path.name, mix, width, flush=True)
                        profiler.run_case(binary, fixture / "inputs", path, api, mix, width, stride,
                                          precompute_inputs=api == "datalog",
                                          point_mode=mode if api == "datalog" else None)
            profiler.write_counts(path, [api], mixes, widths)
            with (path / "contention.csv").open() as stream:
                rows.extend(dict(build=build, mode=mode, **r) for r in csv.DictReader(stream))
    steady.write(output, "contention.csv", list(rows[0]), [r.values() for r in rows])


def run(args):
    root = args.root.resolve()
    args.tree = root / "datalevin"
    fixture = root / "fixture"
    template = json.loads((fixture / "manifest.json").read_text())
    steady.check_plan(fixture, template)
    check({p.name: digest(p) for p in (fixture / "inputs").iterdir()} == template["sha256"],
          "Inputs changed")
    if args.phase == "profiles":
        return profiles(args, root, fixture)
    todo = list(cases(args.phase, args.builds))
    out = root / args.output
    windows, cases_out, peaks = [], [], []
    order, builds = [], {}
    for trial in range(1, args.runs + 1):
        for build, pair, mode, widths in (todo if trial % 2 else reversed(todo)):
            engine = "datalevin" if build == "datalevin" else "javelin"
            label = mode or pair
            work = out / f"{trial}-{build}-{label}"
            args.drivers = root / ("trace-drivers" if build == "trace" else "drivers")
            plan = dict(template, pair=pair, widths=widths, durations_ms=[5000] + [args.window_ms] * 3)
            # Preserve the standard paired schedule and its worker rotation.
            plan["schedule"] = json.loads(json.dumps(list(steady.schedule(pair, widths))))
            if mode:
                plan.update(precompute_inputs=True, point_mode={"javelin": mode, "datalevin": "vector"})
            if engine == "javelin":
                args.binary = root / f"bin-{build}" / "steady-bench"
                files = sorted((root / build / "src").rglob("*.jank"))
                check(files and args.binary.is_file(), f"Missing build {build}")
                plan["source_sha256"] = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()
                plan["binary_sha256"] = digest(args.binary)
            else:
                del plan["source_sha256"]
            if build == "trace":
                # Keep the ordinary driver hash intact for subsequent controls.
                plan["driver_sha256"] = {**template["driver_sha256"],
                                         "steady_bench.cljc": digest(args.drivers / "steady_bench.cljc")}
            check(all(digest(args.drivers / n) == h for n, h in plan["driver_sha256"].items()), "Driver changed")
            prepare(work, fixture, plan)
            group = next(g for g in plan["schedule"] if g[0] == engine)
            order.append([trial, build, mode or "default", *group[1:]])
            identity = {k: plan[k] for k in ("source_sha256", "binary_sha256", "driver_sha256") if k in plan}
            check(builds.setdefault(build, identity) == identity, f"Build changed during run: {build}")
            print(work.name, flush=True)
            if not args.verify:
                if build == "trace":
                    check(len(widths) == 1, "Trace exactly one write replay per process")
                    os.environ["JAVELIN_WRITE_TRACE"] = str(work / "write-trace.csv")
                steady.run(work, args, plan, group)
            rows, summary, peak = steady.verify_group(work, plan, group)
            prefix = [trial, build, mode or "default"]
            windows.extend(prefix + row for row in rows)
            cases_out.extend(prefix + row for row in summary)
            peaks.append(prefix + peak)
    fields = ["trial", "build", "mode", *steady.PREFIX]
    steady.write(out, "windows.csv", fields + ["window"] + steady.COUNTERS + ["overrun_ns", "samples"]
                 + steady.METRICS, windows)
    steady.write(out, "summary.csv", fields + steady.COUNTERS + ["samples"] + steady.METRICS
                 + ["median_window_ops_s"], cases_out)
    steady.write(out, "footprint.csv", fields[:-1] + ["peak_mib"], peaks)
    shared = {k: plan[k] for k in ("datalevin", "seed", "records", "trace", "insert_pool",
                                  "durations_ms", "stride", "footprint_ms", "sha256")}
    (out / "manifest.json").write_text(json.dumps(dict(**shared, builds=builds, order=order), indent=2) + "\n")
    print(f"Verified {len(cases_out)} cases and {len(windows)} windows", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output")
    parser.add_argument("phase", choices=["points", "mixed", "writes", "stalls", "profiles", "recovery",
                                          "application", "pages"])
    parser.add_argument("builds", nargs="+")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--window-ms", type=int, default=3000)
    parser.add_argument("--verify", action="store_true")
    options = parser.parse_args()
    if min(options.runs, options.window_ms) <= 0 or len(set(options.builds)) != len(options.builds):
        parser.error("Supply positive timings and distinct builds")
    run(options)
