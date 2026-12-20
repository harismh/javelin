#!/usr/bin/env python3
"""Separate longer, back-to-back plain disk writes on M58 and Datalevin."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
from score import m53, m54
from write_score import metrics

ENGINES = ("m58", "datalevin")
PROFILES = ((1, 4096), (32, 1024))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m58", type=Path)
    p.add_argument("datalevin", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    a = p.parse_args()
    checkout, binary, output = a.datalevin.resolve(), a.m58.resolve(), a.output.resolve()
    driver = Path(__file__).with_name("write_datalevin_steady.clj").resolve()
    output.mkdir(parents=True, exist_ok=True)
    dlv = {"commit": subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip(),
           "production-diff": subprocess.check_output(["git", "-C", checkout, "diff", "--stat", "--", "src"], text=True).strip(),
           "java": subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, text=True).strip(),
           "driver-sha256": m53.sha(driver)}
    assert not dlv["production-diff"]
    runs = []
    for round_ in range(a.rounds):
        for batch, n in PROFILES if round_ % 2 == 0 else reversed(PROFILES):
            order = ENGINES if (round_ + PROFILES.index((batch, n))) % 2 == 0 else ENGINES[::-1]
            for engine in order:
                label = f"{engine}-disk-plain-{batch}-{round_}"
                with tempfile.TemporaryDirectory(prefix="private-db-", dir=output) as directory:
                    command = [binary, directory, batch, n] if engine == "m58" else [
                        "/bin/sh", "-c", 'cd "$1"; shift; exec "$@"', "m58-steady", checkout,
                        "clojure", "-J-Xmx5g", "-M:dev", driver, directory, batch, n]
                    rows, timeout = m54.run(output, label, command, 240)
                    assert not timeout
                samples, done = m53.stage(rows, "sample"), m53.stage(rows, "done")
                assert len(done) == 1 and done[0]["samples"] == n and len(samples) == n
                assert done[0]["changed-facts"] == 2 * batch * n
                assert [r["i"] for r in samples] == list(range(n))
                assert all(r["batch"] == batch and r["facts"] == 2 * batch for r in samples)
                assert all(x["wall-offset-ns"] + x["write-ns"] <= y["wall-offset-ns"]
                           for x, y in zip(samples, samples[1:]))
                wall = done[0]["wall-ns"]
                assert samples[-1]["wall-offset-ns"] + samples[-1]["write-ns"] <= wall
                assert wall >= sum(x["write-ns"] for x in samples)
                runs.append({"engine": engine, "batch": batch, "round": round_, "done": done[0], "samples": samples})
                print(label, "verified", n, "writes", flush=True)
    result = {"binary-sha256": m53.sha(binary), "datalevin": dlv, "runs": runs}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    summaries = []
    for engine in ENGINES:
        for batch, n in PROFILES:
            chosen = [x for x in runs if x["engine"] == engine and x["batch"] == batch]
            row = {"engine": engine, "batch": batch, "phases": {}}
            for name, start in (("all", 0), ("first-half", 0), ("last-half", n // 2)):
                end = n // 2 if name == "first-half" else n
                walls, per_process, elapsed = [], [], []
                for x in chosen:
                    rows = x["samples"][start:end]
                    wall_start = x["samples"][start]["wall-offset-ns"] if start else 0
                    wall_end = x["samples"][end]["wall-offset-ns"] if end < n else x["done"]["wall-ns"]
                    wall = wall_end - wall_start
                    clocks = [r["write-ns"] for r in rows]
                    elapsed.extend(clocks)
                    walls.append(wall)
                    per_process.append({**metrics(clocks, batch), "wall-tx-per-second": len(rows) * 1e9 / wall})
                row["phases"][name] = {"samples": len(elapsed), "pooled": {
                    **metrics(elapsed, batch), "wall-tx-per-second": len(elapsed) * 1e9 / sum(walls)},
                    "per-process": per_process}
            summaries.append(row)
            print(engine, batch, row["phases"]["all"]["pooled"], row["phases"]["last-half"]["pooled"], flush=True)
    (output / "medians.json").write_text(json.dumps(summaries, indent=2) + "\n")


if __name__ == "__main__":
    main()
