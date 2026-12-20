#!/usr/bin/env python3
"""Load physical oracle stores and orchestrate checked, reversed authorization passes."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "JOB-bench/results/M40/tools"))
import sample


PRIMARY_ROLES = ("unrestricted", "full", "attributes", "narrow", "wide")
RAW_CONTROLS = ("raw-attributes", "raw-narrow", "raw-wide")
ROLES = (*PRIMARY_ROLES, *RAW_CONTROLS)


def direct(role):
    return role == "unrestricted" or role in RAW_CONTROLS


def token(line, key, default=None):
    match = re.search(rf"(?<![\w-]):{re.escape(key)} (?:\"([^\"]*)\"|([^, }}\]]+))", line)
    return (match[1] if match[1] is not None else match[2]).removeprefix(":") if match else default


def integer(line, key):
    return int(token(line, key))


def rows(prefix):
    return [line for line in prefix.with_suffix(".ednl").read_text().splitlines()
            if line.startswith("{:")]


def measure(prefix, command):
    sample.INTERVAL = 0.02
    sample.run(prefix, command)
    memory = sample.validate_memory(prefix)
    return rows(prefix), memory


def fingerprint(store):
    path = store / "data.mdb"
    info = path.stat()
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"file-bytes": info.st_size, "allocated-bytes": info.st_blocks * 512, "sha256": digest}


def load(args):
    args.output.mkdir(parents=True, exist_ok=False)
    stores = args.output / "stores"
    stores.mkdir()
    logs = args.output / "load"
    logs.mkdir()
    manifest = json.loads((args.input / "manifest.json").read_text())
    proof = {}
    for name, spec in manifest["stores"].items():
        prefix = logs / name
        output, memory = measure(prefix, [args.binary, "load", args.input, stores / name, name, args.style])
        assert len(output) == 1 and token(output[0], "stage") == "loaded", output
        assert integer(output[0], "facts") == spec["facts"], output
        proof[name] = {**spec, "storage": fingerprint(stores / name),
                       "revision": integer(output[0], "revision"), "memory": memory}
        print(name, spec["facts"], proof[name]["revision"], flush=True)
    exact = args.output / "physical-answers.edn"
    output, _ = measure(args.output / "physical", [args.binary, "physical", args.input, stores, exact])
    done = [line for line in output if token(line, "stage") == "done"]
    assert len(done) == 1 and integer(done[0], "physical-stores") == len(proof), output
    assert sum(token(line, "stage") == "physical" for line in output) == len(proof)
    assert all(fingerprint(stores / name) == data["storage"] for name, data in proof.items())
    (args.output / "load-proof.json").write_text(json.dumps(proof, indent=2) + "\n")


def verify_read(prefix, output, memory, role, repeats):
    done = [line for line in output if token(line, "stage") == "done"]
    assert len(done) == 1 and token(done[0], "role") == role and integer(done[0], "repeats") == repeats, prefix
    count = integer(done[0], "queries")
    queries = defaultdict(dict)
    for line in output:
        if token(line, "stage") == "query":
            phase = token(line, "phase")
            iteration = integer(line, "round")
            key = token(line, "query")
            group = queries[(phase, iteration)]
            assert key not in group, prefix
            group[key] = integer(line, "elapsed-ns")
    phases = {("first", 0), ("prime", 0), *(("score", i) for i in range(repeats))}
    if not direct(role):
        phases.add(("same-grant", 0))
    assert set(queries) == phases, prefix
    assert set(queries[("first", 0)]) == {"point-allowed"}
    assert len(queries[("prime", 0)]) == count
    assert all(set(queries[("score", i)]) == set(queries[("prime", 0)]) for i in range(repeats))
    metrics = dict(first_ns=queries[("first", 0)]["point-allowed"],
                   prime_ns=sum(queries[("prime", 0)].values()),
                   scores=[queries[("score", i)] for i in range(repeats)],
                   answers_verified=1 + (repeats + 1) * count + (not direct(role)), memory=memory)
    metrics["bind"] = [dict(protect_ns=integer(line, "protect-ns"), bind_ns=integer(line, "bind-ns"))
                       for line in output if token(line, "stage") == "bind"]
    metrics["heap"] = {
        token(line, "phase"): {
            name: integer(line, name)
            for name in ("heap-bytes", "free-bytes", "heap-in-use-bytes", "allocated-total-bytes", "collections")
        }
        for line in output if token(line, "stage") == "memory"
    }
    metrics["diagnostics"] = [line for line in output if token(line, "stage") == "authorization"]
    assert len(metrics["bind"]) == (0 if direct(role) else 1)
    if not direct(role):
        by_grant = [line for line in output if token(line, "stage") == "rebind"]
        assert len(by_grant) == 1 and set(queries[("same-grant", 0)]) == {"point-allowed"}
        metrics["same_grant"] = {"bind_ns": integer(by_grant[0], "elapsed-ns"),
                                 "first_ns": queries[("same-grant", 0)]["point-allowed"]}
    assert set(metrics["heap"]) == {"opened", "after-first", "retained"}
    return metrics


def score(args):
    args.output.mkdir(parents=True, exist_ok=False)
    stores = args.loaded / "stores"
    db_by_role = {
        role: stores / ("initial-" + role.removeprefix("raw-") if role in RAW_CONTROLS else "initial-full")
        for role in args.roles
    }
    reference = args.loaded / "physical-answers.edn"
    original = {path: fingerprint(path) for path in set(db_by_role.values())}
    observations = {role: [] for role in args.roles}
    for i in range(args.rounds):
        for role in args.roles if i % 2 == 0 else reversed(args.roles):
            prefix = args.output / f"{role}-{i}"
            output, memory = measure(prefix, [
                args.binary, "read", args.input, db_by_role[role], reference, role, args.repeats])
            row = verify_read(prefix, output, memory, role, args.repeats)
            row["round"] = i
            observations[role].append(row)
            print(role, i, "first ms", row["first_ns"] / 1e6,
                  "scored suite median ms", median(sum(q.values()) for q in row["scores"]) / 1e6,
                  row["answers_verified"], "exact answers", flush=True)
    assert all(fingerprint(path) == proof for path, proof in original.items())
    medians = {}
    for role, records in observations.items():
        sweeps = [sweep for record in records for sweep in record["scores"]]
        medians[role] = {
            "first_ns": median(record["first_ns"] for record in records),
            "suite_ns": median(sum(sweep.values()) for sweep in sweeps),
            "per_query_ns": {q: median(sweep[q] for sweep in sweeps) for q in sweeps[0]},
            "heap_retained_increment_bytes": median(record["heap"]["retained"]["heap-in-use-bytes"]
                                                     - record["heap"]["opened"]["heap-in-use-bytes"]
                                                     for record in records),
            "peak_footprint_bytes": median(record["memory"]["peak_physical_footprint_bytes"] for record in records),
            "peak_resident_bytes": median(record["memory"]["peak_resident_bytes"] for record in records),
        }
        if not direct(role):
            medians[role].update({
                name: median(record["bind"][0][name] for record in records)
                for name in ("protect_ns", "bind_ns")
            })
            medians[role]["same_grant_first_ns"] = median(record["same_grant"]["first_ns"] for record in records)
            medians[role]["same_grant_bind_ns"] = median(record["same_grant"]["bind_ns"] for record in records)
    summary = {"storage_by_role": {role: original[path] for role, path in db_by_role.items()},
               "rounds": args.rounds, "repeats": args.repeats,
               "observations": observations, "medians": medians}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def maintenance(args):
    args.output.mkdir(parents=True, exist_ok=False)
    source = args.loaded / "stores/initial-full"
    reference = args.loaded / "physical-answers.edn"
    original = fingerprint(source)
    results = defaultdict(list)
    for i in range(args.rounds):
        for role in args.roles if i % 2 == 0 else reversed(args.roles):
            clone = args.output / f"db-{role}-{i}"
            shutil.copytree(source, clone, ignore=shutil.ignore_patterns("lock.mdb"))
            assert fingerprint(clone)["sha256"] == original["sha256"]
            prefix = args.output / f"{role}-{i}"
            try:
                output, memory = measure(prefix, [args.binary, "maintenance", args.input, clone, reference, role, 0])
                done = [line for line in output if token(line, "stage") == "done"]
                assert len(done) == 1 and token(done[0], "mode") == "maintenance"
                denied = {token(line, "label") for line in output if token(line, "stage") == "denied"}
                assert denied == {"revoked-query", "revoked-prepared", "unbound-query", "unbound-prepared"}
                first = [line for line in output if token(line, "stage") == "query"
                         and token(line, "phase") in {"incremental", "rebuild"}]
                assert len(first) == 6 and [token(line, "query") for line in first] == [
                    "point-other", "point-other", "point-allowed", "point-allowed", "owner-ref", "owner-ref"]
                updates = []
                for phase, pair in zip(("hidden", "edited", "moved"), (first[:2], first[2:4], first[4:])):
                    commit = next(line for line in output if token(line, "stage") == "commit" and token(line, "phase") == phase)
                    updates.append({
                        "phase": phase, "revision": integer(commit, "revision"),
                        "commit_ns": integer(commit, "elapsed-ns"),
                        "incremental_first_ns": integer(pair[0], "elapsed-ns"),
                        "fresh_first_ns": integer(pair[1], "elapsed-ns"),
                    })
                gap_query = next(line for line in output if token(line, "stage") == "query"
                                 and token(line, "phase") == "gap-rebuild")
                gap_commits = next(line for line in output if token(line, "stage") == "gap-commits")
                result = {"round": i, "updates": updates, "memory": memory,
                          "gap": {"commits_ns": integer(gap_commits, "elapsed-ns"),
                                  "revision": integer(gap_commits, "revision"),
                                  "first_ns": integer(gap_query, "elapsed-ns")},
                          "diagnostics": [line for line in output if token(line, "stage") == "authorization"],
                          "answers_verified": sum(token(line, "stage") in {"query", "prepared"} for line in output)}
                results[role].append(result)
                print(role, i, updates, flush=True)
            finally:
                # Only this private, freshly copied database belongs to this run.
                shutil.rmtree(clone)
    assert fingerprint(source) == original
    (args.output / "summary.json").write_text(json.dumps({"source": original, "observations": results}, indent=2) + "\n")


def cross_store(args):
    args.output.mkdir(parents=True, exist_ok=False)
    stores = args.loaded / "stores"
    original = {name: fingerprint(stores / name) for name in ("initial-full", "alternate-full")}
    output, memory = measure(args.output / "cross-store", [
        args.binary, "cross-store", args.input, stores, args.loaded / "physical-answers.edn", "narrow", 0])
    done = [line for line in output if token(line, "stage") == "done"]
    assert len(done) == 1 and token(done[0], "mode") == "cross-store"
    assert {token(line, "label") for line in output if token(line, "stage") == "denied"} == {
        "cross-handle", "other-principal", "raw-substitution", "scoped-write"}
    assert sum(token(line, "stage") == "side-reads" for line in output) == 6
    assert all(fingerprint(stores / name) == proof for name, proof in original.items())
    (args.output / "summary.json").write_text(json.dumps({
        "queries_verified": sum(token(line, "stage") in {"query", "prepared"} for line in output),
        "denied_substitutions": 3, "denied_writes": 1, "side_read_sets": 6, "memory": memory}, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    loader = sub.add_parser("load")
    loader.add_argument("input", type=Path)
    loader.add_argument("output", type=Path)
    loader.add_argument("binary", type=Path)
    loader.add_argument("--style", choices=("rows", "columns"), default="rows")
    for mode in ("score", "maintenance", "cross-store"):
        command = sub.add_parser(mode)
        command.add_argument("input", type=Path)
        command.add_argument("loaded", type=Path)
        command.add_argument("output", type=Path)
        command.add_argument("binary", type=Path)
        if mode != "cross-store":
            command.add_argument("--rounds", type=int, default=3)
            command.add_argument("--roles", nargs="+", choices=ROLES if mode == "score" else ("narrow", "wide"),
                                 default=PRIMARY_ROLES if mode == "score" else ("narrow", "wide"))
        if mode == "score":
            command.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    {"load": load, "score": score, "maintenance": maintenance, "cross-store": cross_store}[args.operation](args)
