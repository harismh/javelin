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
PREPARED = {"projection", "filtered-join", "join-window"}
COMPILED = set(ALL) - {"indexed-point", "negation-control"}
spec = importlib.util.spec_from_file_location("bounded_runner", HERE.parent / "bounded" / "run.py")
bounded = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bounded)


def metadata(log):
    found = {}
    with log.open() as stream:
        for line in stream:
            tag, _, rest = line.rstrip("\n").partition(",")
            if tag in {"prepare", "plan", "route"}:
                if tag in found:
                    raise ValueError(f"Repeated {tag} record in {log}")
                found[tag] = rest
    method, fallback, source = found["plan"].split(",")
    return dict(prepare_ns=int(found["prepare"]), method=method, fallback=fallback,
                typed_source=source, route=found["route"])


def trial(args, engine, case, mode, repeat):
    log = args.output / f"{repeat}-{mode}-{case}-{engine}"
    with tempfile.TemporaryDirectory(prefix="spill-", dir=args.output) as folder:
        argv = [args.data, HERE / "workload.edn", case, mode, str(args.iterations), folder]
        if engine == "datalevin":
            command = ["clojure", "-M:dev", HERE / "datalevin.clj", *argv]
            cwd = args.datalevin
        else:
            command = [args.baseline if engine == "m17" else args.candidate, *argv]
            cwd = ROOT
        rows, _ = bounded.read_trial(command, cwd, log, args.iterations, Path(folder))
        info = metadata(log / "stdout.log")
    if engine == "m18" and case in COMPILED:
        if not (info["method"] == "compiled-projection" and
                info["route"] == "compiled-projection"):
            raise ValueError(f"M18 observed an unexpected path for {mode}/{case}: {info}")
    if engine in {"m17", "m18"} and case == "indexed-point":
        if not (info["method"] == "unique-lookup" and info["route"] == f"{mode}-index"):
            raise ValueError(f"Point query left its indexed path for {mode}: {info}")
    if engine in {"m17", "m18"} and case == "negation-control":
        if not (info["route"] == "general" and info["method"] != "compiled-projection"):
            raise ValueError(f"Negation control failed to use the general route: {info}")
    return [{**r, **info, "engine": engine, "trial": repeat, "case": case, "mode": mode}
            for r in rows]


def abs_path(value):
    return Path(value).resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "datalevin", "data", "output"):
        parser.add_argument(f"--{name}", required=True, type=abs_path)
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--iterations", type=int, default=2)
    parser.add_argument("--cases", nargs="+", choices=ALL, default=ALL)
    parser.add_argument("--modes", nargs="+", choices=("direct", "prepared"),
                        default=("direct", "prepared"))
    parser.add_argument("--arms", nargs="+", choices=("m17", "m18", "datalevin"),
                        default=("m17", "m18", "datalevin"))
    args = parser.parse_args()
    if args.trials < 1 or args.iterations < 1:
        parser.error("at least one trial and measured pass are required")
    for name in ("cases", "modes", "arms"):
        values = getattr(args, name)
        if len(values) != len(set(values)):
            parser.error(f"--{name} contains duplicate names")
    args.output.mkdir(parents=True, exist_ok=True)
    names = ("case", "mode", "trial", "engine", "run", "rows", "elapsed_ns",
             "samples", "peak_footprint_bytes", "prepare_ns", "method", "fallback",
             "typed_source", "route")
    with (args.output / "runs.csv").open("x", newline="") as file:
        writer = csv.DictWriter(file, names, lineterminator="\n")
        writer.writeheader()
        for repeat in range(1, args.trials + 1):
            order = args.arms if repeat % 2 else list(reversed(args.arms))
            for case in args.cases:
                for mode in args.modes:
                    if mode == "prepared" and case not in PREPARED:
                        continue
                    for engine in order:
                        print(repeat, mode, case, engine, flush=True)
                        writer.writerows(trial(args, engine, case, mode, repeat))
                        file.flush()


if __name__ == "__main__":
    main()
