#!/usr/bin/env python3
"""Run separate cold processes for verified direct and prepared relation queries."""
import argparse
import csv
import importlib.util
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ALL = (
    "projection", "duplicates", "filtered-join", "join-window",
    "heldout-chain", "indexed-point", "negation-control",
)
NEGATION = ("exclude-literal", "exclude-input", "reference-anti")
ANTI = {"negation-control", *NEGATION}
BRANCHES = ("unsupported-negation", "overlap-or", "reference-or-join")
COMPOSITION = ("reading-values", "owner-region", "heldout-rollup")
DEPENDENCIES = ("reduced-rollup", "heldout-chain-rollup", "hidden-alternatives")
LIVENESS = ("heldout-gate", "heldout-join", "with-witness", "shared-ranks")
DISTINCT_AGGREGATION = ("region-ranks", "owner-witnesses", "north-ranks", "skewed-regions", "cross-run-witnesses")
PREPARED = {"projection", "filtered-join", "join-window"}
COMPILED = set(ALL) - {"indexed-point", "negation-control"}
spec = importlib.util.spec_from_file_location("bounded_runner", HERE.parent / "bounded" / "run.py")
bounded = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bounded)


def metadata(log):
    found = {}
    allocations = {}
    with log.open() as stream:
        for line in stream:
            tag, _, rest = line.rstrip("\n").partition(",")
            if tag in {"prepare", "plan", "route"}:
                if tag in found:
                    raise ValueError(f"Repeated {tag} record in {log}")
                found[tag] = rest
            elif tag == "allocation":
                run, size, collections = map(int, rest.split(","))
                if run in allocations or size < 0 or collections < 0:
                    raise ValueError(f"Invalid allocation record in {log}: {line!r}")
                allocations[run] = dict(allocated_bytes=size, collections=collections)
    method, fallback, source, *details = found["plan"].split(",")
    kernel = details[0] if details else "none"
    anti, anti_method = details[1:3] if len(details) >= 3 else ("0", "none")
    logical, logical_method = details[3:5] if len(details) >= 5 else ("0", "none")
    stages, outputs = details[5:7] if len(details) >= 7 else ("0", "0")
    dependencies, distinct = details[7:9] if len(details) >= 9 else ("", "")
    info = dict(prepare_ns=int(found["prepare"]), method=method, fallback=fallback,
                typed_source=source, kernel=kernel, route=found["route"],
                anti_joins=int(anti), anti_method=anti_method,
                logical_probes=int(logical), logical_method=logical_method,
                branch_stages=int(stages), branch_outputs=int(outputs),
                branch_dependencies=int(dependencies) if dependencies else None, distinct_basis=distinct)
    return info, allocations


def trial(args, engine, case, mode, repeat):
    log = args.output / f"{repeat}-{mode}-{case}-{engine}"
    with tempfile.TemporaryDirectory(prefix="spill-", dir=args.output) as folder:
        argv = [args.data, args.workload, case, mode, str(args.iterations), folder]
        if engine == "datalevin":
            command = ["clojure", "-M:dev", HERE / "datalevin.clj", *argv]
            cwd = args.datalevin
        else:
            command = [args.baseline if engine == args.baseline_label else args.candidate, *argv]
            if args.allocation:
                command.append("allocation")
            if args.skip_route_replay:
                command.append("no-route-replay")
            cwd = ROOT
        rows, _ = bounded.read_trial(command, cwd, log, args.iterations, Path(folder))
        info, allocations = metadata(log / "stdout.log")
    if args.allocation and set(allocations) != {row["run"] for row in rows}:
        raise ValueError(f"Missing per-invocation allocations: {log}")
    return [{**r, **info, **allocations.get(r["run"], {}), "engine": engine, "trial": repeat,
             "case": case, "mode": mode, "scale": args.scale}
            for r in rows]


def verify_route(args, rows):
    info = rows[0]
    engine, case, mode = info["engine"], info["case"], info["mode"]
    if engine == "m18" and case in COMPILED:
        if not (info["method"] == "compiled-projection" and
                info["route"] == "compiled-projection"):
            raise ValueError(f"M18 observed an unexpected path for {mode}/{case}: {info}")
    if engine in {"m19", "m20"} and case in COMPILED:
        if not (info["method"] == "compiled-projection" and
                info["kernel"] == info["route"] == "fused-projection"):
            raise ValueError(f"{engine.upper()} observed an unexpected path for {mode}/{case}: {info}")
    if engine in {"m21", "m22", "m23", "m24", "m25", "m26", "m27", "m28"} and case in COMPILED:
        large_stream = case in {"projection", "filtered-join", "heldout-chain"} and rows[0]["rows"] >= 4096
        route = "bulk-set+fused-projection" if large_stream else "fused-projection"
        if not (info["method"] == "compiled-projection" and
                info["kernel"] == "fused-projection" and info["route"] == route):
            raise ValueError(f"{engine.upper()} observed an unexpected path for {mode}/{case}: {info}")
    if engine != "datalevin" and case == "indexed-point":
        if not (info["method"] == "unique-lookup" and info["route"] == f"{mode}-index"):
            raise ValueError(f"Point query left its indexed path for {mode}: {info}")
    if engine in {"m22", "m23", "m24", "m25", "m26", "m27", "m28"} and case in ANTI:
        routes = {"fused-anti+fused-projection", "fused-anti+bulk-set+fused-projection"}
        if not (info["method"] == "compiled-projection" and info["kernel"] == "fused-projection"
                and info["anti_joins"] == 1 and info["anti_method"] == "pinned-probe"
                and info["route"] in routes):
            raise ValueError(f"{engine.upper()} observed an unexpected anti-join path for {mode}/{case}: {info}")
    if engine in {"m23", "m24", "m25", "m26", "m27", "m28"} and case in BRANCHES:
        if not (info["method"] == "compiled-projection" and info["kernel"] == "fused-projection"
                and info["anti_joins"] == 0 and info["anti_method"] == "none"
                and info["logical_probes"] == 2 and info["logical_method"] == "pinned-probe"
                and info["route"] == "fused-logical+bulk-set+fused-projection"):
            raise ValueError(f"{engine.upper()} observed an unexpected disjunction path for {mode}/{case}: {info}")
    if engine in {"m24", "m25", "m26", "m27", "m28"} and case in COMPOSITION:
        rollup = case == "heldout-rollup"
        sink = "compiled-aggregate" if rollup else "compiled-projection"
        kernel = "fused-batch" if rollup else "fused-projection"
        bulk = "bulk-set+" if not rollup and info["rows"] >= 4096 else ""
        if not (info["method"] == sink and info["kernel"] == kernel
                and info["typed_source"] == "typed-row-source"
                and info["logical_method"] == "row-extension"
                and info["branch_outputs"] == info["branch_stages"] == (2 if rollup else 1)
                and info["route"] == f"row-extension+{bulk}{kernel}"):
            raise ValueError(f"{engine.upper()} observed an unexpected branch path for {mode}/{case}: {info}")
    if engine in {"m24", "m25", "m26", "m27", "m28"} and case in DEPENDENCIES:
        hidden = case == "hidden-alternatives"
        fused = engine in {"m26", "m27", "m28"} or (engine == "m25" and not hidden)
        consumer = "fused-batch" if fused else "compiled-aggregate"
        # The original M24 driver observes only the aggregate. The new
        # driver also traces its distinct fold, including on rebuilt M24.
        if not fused and info["distinct_basis"] == "true":
            consumer = "distinct-basis+compiled-aggregate"
        if engine in {"m25", "m26", "m27", "m28"}:
            expected = {"reduced-rollup": 1, "heldout-chain-rollup": 2, "hidden-alternatives": 0}
            if info["branch_dependencies"] != expected[case] or info["distinct_basis"] != str(hidden and engine == "m25").lower():
                raise ValueError(f"{engine.upper()} reported an unexpected dependency proof for {mode}/{case}: {info}")
        if not (info["method"] == "compiled-aggregate"
                and info["kernel"] == ("fused-batch" if fused else "none")
                and info["typed_source"] == "typed-row-source"
                and info["logical_method"] == "row-extension"
                and info["branch_stages"] == (1 if hidden else 2)
                and info["branch_outputs"] == (0 if hidden and engine in {"m26", "m27", "m28"} else info["branch_stages"])
                and info["route"] == f"row-extension+{consumer}"):
            raise ValueError(f"{engine.upper()} observed an unexpected aggregate path for {mode}/{case}: {info}")
    if engine in {"m25", "m26", "m27", "m28"} and case in LIVENESS:
        expected = {
            "m25": {"heldout-gate": (1, 0, True), "heldout-join": (2, 1, True),
                    "with-witness": (1, 0, False), "shared-ranks": (1, 0, True)},
            "m26": {"heldout-gate": (0, 0, False), "heldout-join": (1, 1, False),
                    "with-witness": (1, 0, False), "shared-ranks": (0, 0, True)},
        }
        outputs, deps, distinct = expected["m26" if engine in {"m27", "m28"} else engine][case]
        consumer = "distinct-basis+compiled-aggregate" if distinct and engine not in {"m27", "m28"} else "fused-batch"
        if not (info["method"] == "compiled-aggregate" and info["typed_source"] == "typed-row-source"
                and info["logical_method"] == "row-extension" and info["branch_stages"] == 1
                and info["branch_outputs"] == outputs and info["branch_dependencies"] == deps
                and info["distinct_basis"] == str(distinct).lower()
                and info["kernel"] == ("none" if distinct and engine not in {"m27", "m28"} else "fused-batch")
                and info["route"] == f"row-extension+{consumer}"):
            raise ValueError(f"{engine.upper()} unexpected liveness path for {mode}/{case}: {info}")
    if engine in {"m26", "m27", "m28"} and case in DISTINCT_AGGREGATION:
        route = "distinct-basis+compiled-aggregate" if engine == "m26" else "fused-batch"
        if engine == "m27" and case in {"owner-witnesses", "cross-run-witnesses"} and args.scale == 1000000:
            route = "fused-batch-decline+distinct-basis+compiled-aggregate"
        if engine == "m28" and case in {"owner-witnesses", "cross-run-witnesses"} and args.scale == 1000000:
            route = "fused-batch-decline+typed-spill"
        if case == "skewed-regions" and engine in {"m27", "m28"}:
            route = "fused-logical+" + route
        if not (info["method"] == "compiled-aggregate" and info["distinct_basis"] == "true"
                and info["kernel"] == ("none" if engine == "m26" else "fused-batch")
                and info["route"] == route):
            raise ValueError(f"{engine.upper()} unexpected distinct aggregate path for {mode}/{case}: {info}")
    if engine != "datalevin" and ((case in COMPOSITION + DEPENDENCIES and engine not in {"m24", "m25", "m26", "m27", "m28"})
                                  or (case in BRANCHES and engine not in {"m23", "m24", "m25", "m26", "m27", "m28"})
                                  or (case in ANTI and engine not in {"m22", "m23", "m24", "m25", "m26", "m27", "m28"})):
        route = "not-replayed" if args.skip_route_replay else "general"
        if not (info["route"] == route and info["method"] not in {"compiled-projection", "compiled-aggregate"}):
            raise ValueError(f"{engine.upper()} failed to use general evaluation for {mode}/{case}: {info}")


def abs_path(value):
    return Path(value).resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "datalevin", "data", "output"):
        parser.add_argument(f"--{name}", required=True, type=abs_path)
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--iterations", type=int, default=2)
    parser.add_argument("--workload", type=abs_path, default=HERE / "workload.edn")
    parser.add_argument("--cases", nargs="+", choices=ALL + NEGATION + BRANCHES + COMPOSITION + DEPENDENCIES + LIVENESS + DISTINCT_AGGREGATION, default=ALL)
    parser.add_argument("--modes", nargs="+", choices=("direct", "prepared"),
                        default=("direct", "prepared"))
    parser.add_argument("--all-prepared", action="store_true",
                        help="Include prepared cases beyond the standard matrix")
    labels = ("m17", "m18", "m19", "m20", "m21", "m22", "m23", "m24", "m25", "m26", "m27", "m28")
    parser.add_argument("--baseline-label", choices=labels[:-1], default="m17")
    parser.add_argument("--candidate-label", choices=labels[1:], default="m18")
    parser.add_argument("--arms", nargs="+", choices=(*labels, "datalevin"))
    parser.add_argument("--scale", type=int, default=32768, help="Number of input readings")
    parser.add_argument("--allocation", action="store_true",
                        help="Separate native-only BDWGC diagnostic run")
    parser.add_argument("--skip-route-replay", action="store_true",
                        help="Skip the extra untimed invocation on 1M M21 negation, M22 disjunction or M23 composition baselines")
    args = parser.parse_args()
    if args.trials < 1 or args.iterations < 1 or args.scale < 1:
        parser.error("positive trials, iterations and scale are required")
    size_record = args.data / "readings.txt"
    if size_record.exists() and int(size_record.read_text()) != args.scale:
        parser.error("--scale differs from the generated fixture's reading count")
    labels = (args.baseline_label, args.candidate_label)
    if len(set(labels)) != 2:
        parser.error("baseline and candidate labels must differ")
    allowed = labels if args.allocation else (*labels, "datalevin")
    if args.arms is None:
        args.arms = allowed
    elif set(args.arms) - set(allowed):
        parser.error(f"--arms may only select from {', '.join(allowed)}")
    slow_cases = {"m21": ANTI, "m22": BRANCHES, "m23": COMPOSITION}.get(args.baseline_label, ())
    if args.skip_route_replay and (args.arms != [args.baseline_label] or args.modes != ["direct"]
                                   or args.scale != 1000000 or args.allocation or set(args.cases) - set(slow_cases)):
        parser.error("route replay can only be omitted on direct 1M M21 negation, M22 disjunction or M23 composition baselines")
    for name in ("cases", "modes", "arms"):
        values = getattr(args, name)
        if len(values) != len(set(values)):
            parser.error(f"--{name} contains duplicate names")
    args.output.mkdir(parents=True, exist_ok=True)
    names = ("scale", "case", "mode", "trial", "engine", "run", "rows", "elapsed_ns",
             "samples", "peak_footprint_bytes", "prepare_ns", "method", "fallback",
             "typed_source", "kernel", "route", "anti_joins", "anti_method",
             "logical_probes", "logical_method", "branch_stages", "branch_outputs",
             "branch_dependencies", "distinct_basis", "allocated_bytes", "collections")
    with (args.output / "runs.csv").open("x", newline="") as file:
        writer = csv.DictWriter(file, names, lineterminator="\n")
        writer.writeheader()
        for repeat in range(1, args.trials + 1):
            order = args.arms if repeat % 2 else list(reversed(args.arms))
            for case in args.cases:
                for mode in args.modes:
                    if mode == "prepared" and case not in PREPARED and not args.all_prepared:
                        continue
                    for engine in order:
                        print(repeat, mode, case, engine, flush=True)
                        rows = trial(args, engine, case, mode, repeat)
                        # Keep the measured results even if a held-out query
                        # unexpectedly declines the compiled route.
                        writer.writerows(rows)
                        file.flush()
                        verify_route(args, rows)


if __name__ == "__main__":
    main()
