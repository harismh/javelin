#!/usr/bin/env python3
"""Prepare identical cumulative STATS-CEB changes and measure each engine on macOS."""
import argparse
import csv
import ctypes
import hashlib
import json
import os
import random
import selectors
import struct
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "target/jank/stats-ceb"
FACT = struct.Struct(">QBq")
INPUTS = {
    "facts.bin": "23def5584319698479477bf6c531ed6eeac4447feac21c269ddb4e7c629a6037",
    "queries.edn": "3c3be87ef722d1a9c376427ad444c30a122677b8c94dab51200a079094338694",
    "schema.tsv": "91227c62f3efacfbd53f9b2cf87f65c0b7eb98c4b619040e9af9ac3e4375a6c1",
}
# Pin the generated changes as well, including the checkpoint boundaries.
CHANGES = "364f2d03829546c63396afd2efebbf59e49c3a2811a6db8d0e937e36684fcf61"
ATTRS = {":badges/Date", ":comments/Score", ":postHistory/CreationDate",
         ":postLinks/CreationDate", ":posts/Score", ":tags/Count",
         ":users/Reputation", ":votes/CreationDate"}
ROWS, FACTS, SEED = 1029842, 4945922, 396
LEVELS = (0, 1, 10, 50, 100, 250)  # per thousand
BATCH = 1024


def check_data(data):
    for file, digest in INPUTS.items():
        if hashlib.sha256((data / file).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected STATS-CEB input {file}")


def changes(data):
    # Sample by position in the canonical fact stream. Each row has exactly
    # one populated numeric attribute in ATTRS, regardless of its table.
    schema = [line.split()[0] for line in (data / "schema.tsv").read_text().splitlines()]
    fields = {i: a for i, a in enumerate(schema) if a in ATTRS}
    selected = random.Random(SEED).sample(range(ROWS), ROWS // 4)
    wanted = set(selected)
    rows = {}
    pos = 0
    for entity, index, value in FACT.iter_unpack((data / "facts.bin").read_bytes()):
        if index in fields:
            if pos in wanted:
                rows[pos] = entity, fields[index], value
            pos += 1
    if pos != ROWS or len({row[0] for row in rows.values()}) != len(selected):
        raise ValueError("The sampled entities must be distinct")
    for i, row in enumerate(selected, 1):
        entity, attr, old = rows[row]
        if i % 10 == 0:
            yield f"[:db/retract {entity} {attr} {old}]"
        else:
            delta = 30 * 86400 if attr.endswith("Date") else 1
            yield f"[:db/add {entity} {attr} {old + delta}]"


def prepare(data, out):
    check_data(data)
    out.mkdir(parents=True, exist_ok=False)
    updates = list(changes(data))
    previous = batch = 0
    steps = []
    for step, level in enumerate(LEVELS):
        total = round(level * ROWS / 1000)
        names = []
        for i in range(previous, total, BATCH):
            batch += 1
            name = f"{batch:05}.edn"
            (out / name).write_text("[\n" + "\n".join(updates[i:min(total, i+BATCH)]) + "\n]\n")
            names.append(name)
        steps.append("{:step %d :total %d :batches [%s]}" %
                     (step, total, " ".join(map(json.dumps, names))))
        previous = total
    (out / "steps.edn").write_text("[\n" + "\n".join(steps) + "\n]\n")
    print(f"Prepared {len(updates)} unique row changes in {batch} commits")


def change_digest(folder):
    digest = hashlib.sha256()
    for path in sorted(folder.glob("*.edn")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def capture(process, observations, memory, events=None):
    """Sample the launched PID, including its startup and retained writer state."""
    # Darwin rusage_info_v2 has a UUID followed by 18 uint64_t counters.
    # Both the native executable and the Clojure launcher (exec java) use one PID.
    lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    usage = (ctypes.c_uint64 * 20)()
    mem = csv.writer(memory, lineterminator="\n")
    mem.writerow(["elapsed_ms", "step", "physical_footprint_bytes"])
    marks = csv.writer(events, lineterminator="\n") if events else None
    if marks:
        marks.writerow(["elapsed_ms", "step", "event", "index", "physical_footprint_bytes"])

    def footprint():
        if not lib.proc_pid_rusage(process.pid, 2, ctypes.byref(usage)):
            return usage[2 + 7]
        if process.poll() is None:
            raise OSError(ctypes.get_errno(), "Cannot sample process footprint")
        return None

    step = -1
    start = tick = time.monotonic()
    pending = b""
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if now >= tick:
                size = footprint()
                if size is not None:
                    mem.writerow([round((now - start) * 1000), step, size])
                    memory.flush()
                    if size > 16 * 1024**3:
                        raise MemoryError("Driver exceeded 16 GiB physical footprint")
                tick = now + 0.1
            if not selector.select(max(0, tick - time.monotonic())):
                continue
            data = os.read(process.stdout.fileno(), 65536)
            if not data:
                break
            observations.write(data)
            observations.flush()
            lines = (pending + data).split(b"\n")
            pending = lines.pop()
            for line in lines:
                if line.startswith(b"step,"):
                    step = int(line.split(b",")[1])
                # Keep these observations out of the regular 100 ms peak
                # series. The child can advance while a marker is in the pipe.
                if marks and line.startswith((b"step,", b"write,", b"view,", b"end,", b"compact,")):
                    event, _, *fields = line.decode().split(",")
                    index = fields[0] if event in ("write", "view") else ""
                    size = footprint()
                    if size:
                        marks.writerow([round((time.monotonic() - start) * 1000), step, event, index, size])
                if not line.startswith((b"write,", b"query,")):
                    print(line.decode()[:300], flush=True)
    if process.wait() or pending or not lines or lines[-1] != b"done":
        raise RuntimeError("Incomplete benchmark output")


def measure(engine, data, folder, out, tree, runs, lazy, binary=None, events=False):
    check_data(data)
    digest = change_digest(folder)
    if digest != CHANGES:
        raise ValueError("Missing or unexpected transaction batches. Run prepare in a fresh directory.")
    if sys.platform != "darwin" or runs < 1:
        raise ValueError("Use macOS and at least one timed pass")
    out.mkdir(parents=True, exist_ok=True)
    store = out / f"{engine}-db"
    if store.exists():
        raise FileExistsError(f"Use a fresh store: {store}")
    if engine == "datalevin":
        if tree is None:
            raise ValueError("Supply --tree pointing to the compiled Datalevin source directory")
        cmd = ["clojure", "-J-Xmx5g", "-M:dev", HERE / "transaction_datalevin.clj"]
    else:
        cmd = [binary.resolve() if binary else DATA / "transaction-bench"]
        tree = ROOT
    cmd += [data, folder, store, str(runs)]
    metadata = {"engine": engine, "passes": runs, "inputs": INPUTS,
                "changes_sha256": digest, "sample_interval_ms": 100}
    if events:
        metadata["event_samples"] = True
    if engine == "javelin":
        metadata["post_compaction"] = True
        if lazy:
            cmd.append("lazy")
            metadata["writer"] = "transact-columns!"
    with (out / f"{engine}.json").open("x") as manifest:
        manifest.write(json.dumps(metadata, indent=2) + "\n")
    samples = (out / f"{engine}-events.csv").open("x") if events else nullcontext()
    with samples as marks, (out / f"{engine}.csv").open("xb") as obs, \
            (out / f"{engine}-memory.csv").open("x") as mem:
        with subprocess.Popen(cmd, cwd=tree, stdout=subprocess.PIPE, bufsize=0) as process:
            try:
                capture(process, obs, mem, marks)
            finally:
                if process.poll() is None:
                    process.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "javelin", "datalevin"))
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--tree", type=Path, help="Datalevin source tree for the JVM driver")
    parser.add_argument("--binary", type=Path, help="Use a separately built Javelin transaction-bench")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--lazy", action="store_true", help="Use Javelin's bounded column writer")
    parser.add_argument("--events", action="store_true", help="Also sample footprint on driver events")
    args = parser.parse_args()
    if args.lazy and args.action != "javelin":
        parser.error("--lazy requires javelin")
    if args.binary and args.action != "javelin":
        parser.error("--binary requires javelin")
    if args.events and args.action == "prepare":
        parser.error("--events requires a benchmark run")
    out = args.workdir.resolve()
    folder = out / "updates"
    if args.action == "prepare":
        prepare(args.data.resolve(), folder)
    else:
        measure(args.action, args.data.resolve(), folder, out, args.tree, args.runs, args.lazy,
                args.binary, args.events)


if __name__ == "__main__":
    main()
