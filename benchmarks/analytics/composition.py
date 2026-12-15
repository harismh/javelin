"""Run the frozen composition experiment, keeping first calls and warm passes separate."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORKLOAD = HERE / "composition.edn"
CASES = ("q1", "q3", "two", "hub", "three")
FIELDS = ("engine", "round", "query", "ns", "rows", "plan", "source", "allocated_bytes", "collections")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint():
    source = sorted((ROOT / "src").rglob("*.jank"), key=str)
    lines = "".join(f"{digest(p)}  {p.relative_to(ROOT)}\n" for p in source)
    return hashlib.sha256(lines.encode()).hexdigest()


def run(cmd, cwd, data, phase, native):
    """Check subprocess output as well as status. Some AOT errors exit zero."""
    order = [(r, name) for r in range(4) for name in CASES[r:] + CASES[:r]]
    command = [*cmd, data, WORKLOAD, phase]
    if phase == "load":
        out = subprocess.check_output(command, cwd=cwd, text=True)
        if out.strip():
            raise RuntimeError(out)
        return
    with subprocess.Popen(command, cwd=cwd, text=True, stdout=subprocess.PIPE) as proc:
        try:
            for r, name in order:
                line = proc.stdout.readline()
                fields = next(csv.reader([line]))
                if native:
                    if len(fields) != 8 or fields[:2] != [str(r), name]:
                        raise RuntimeError(f"{phase} expected {r} {name}, got {line}")
                    _, _, ns, count, plan, source, allocated, gc = fields
                    if not plan or not allocated.isdecimal() or not gc.isdecimal():
                        raise RuntimeError(f"Malformed measurement {line}")
                else:
                    if len(fields) != 3 or fields[0] != name:
                        raise RuntimeError(f"JVM expected {r} {name}, got {line}")
                    _, ns, count = fields
                    plan = source = allocated = gc = ""
                if int(ns) <= 0 or int(count) <= 0:
                    raise RuntimeError(f"Empty measurement {line}")
                yield r, name, int(ns), int(count), plan, source, allocated, gc
            extra = proc.stdout.read()
            if proc.wait() != 0 or extra.strip():
                raise RuntimeError(f"Unexpected output or failure {extra}")
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Output of prepare_composition.py")
    parser.add_argument("datalevin", type=Path, help="Datalevin checkout with compiled Java classes")
    parser.add_argument("out", type=Path, help="New results directory")
    parser.add_argument("--binary", type=Path, default=ROOT / "target/jank/composition/composition-bench")
    parser.add_argument("--preloaded", action="store_true", help="Reuse both completed loads")
    args = parser.parse_args()
    data = args.data.resolve()
    binary = args.binary.resolve()
    native = ([binary], ROOT)
    jvm = (["clojure", "-J-Xmx5g", "-M:dev", HERE / "datalevin.clj"], args.datalevin.resolve())
    if not args.preloaded and any((data / d).exists() for d in ("columns", "datalevin", "javelin")):
        parser.error("Prepare fresh input for a new load.")
    args.out.mkdir(parents=True)
    hashes = {"source": fingerprint(), "binary": digest(binary), "workload": digest(WORKLOAD),
              "facts": digest(data / "facts.bin"), "manifest": digest(data / "manifest.edn")}
    (args.out / "hashes.json").write_text(json.dumps(hashes, indent=2) + "\n")
    if not args.preloaded:
        for runner in (native, jvm):
            list(run(*runner, data, "load", runner == native))
    sizes = {}
    times = {}
    with (args.out / "results.csv").open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(FIELDS)
        for engine, runner, phase in (("Javelin", native, "composition"),
                                      ("Datalevin", jvm, "composition"),
                                      ("Control", native, "without")):
            print(engine, flush=True, file=sys.stderr)
            for row in run(*runner, data, phase, runner == native):
                r, name, ns, count, plan = row[:5]
                if sizes.setdefault(name, count) != count:
                    raise RuntimeError(f"Cardinality changed for {name}")
                if r:
                    times.setdefault((engine, name), []).append(ns)
                print(f"{r} {name:6} {ns / 1e6:10.3f} ms {plan}", flush=True, file=sys.stderr)
                writer.writerow((engine, *row))
                stream.flush()
    if fingerprint() != hashes["source"] or digest(binary) != hashes["binary"] or digest(WORKLOAD) != hashes["workload"]:
        raise RuntimeError("Source, binary or workload changed during measurement")
    for (engine, name), samples in times.items():
        print(f"{engine:10} {name:6} {statistics.median(samples)/1e6:12.3f} ms")


if __name__ == "__main__":
    main()
