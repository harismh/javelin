#!/usr/bin/env python3
"""Paired retained-state and separately forced strategy timings."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("m56", ROOT / "benchmarks/provenance/M56/tools/score.py")
m56 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m56)
m54, m53 = m56.m54, m56.m53
SHAPES = ("minima", "density", "stable", "wide", "fanout")
STEPS = {"minima": 11, "density": 10, "stable": 6, "wide": 6, "fanout": 7}
PAIRED = ("ordinary", "prepared", "maintained")
FORCED = ("auto", "root-incremental", "root-rebuild", "aggregate-incremental", "aggregate-rebuild")


def capture(output, binary, version, mode, shape, size, round_, representation):
    label = f"{version}-{mode}-{shape}-{size}-{representation}-{round_}"
    rows, timed_out = m54.run(output, label, [binary, version, mode, shape, size, round_, representation], 120)
    assert not timed_out, label
    data = {stage: m53.stage(rows, stage) for stage in ("startup", "plan", "expected", "sample", "done")}
    arms = PAIRED if mode == "paired" else FORCED
    assert len(data["expected"]) == STEPS[shape]
    assert len(data["sample"]) == len(arms) * STEPS[shape]
    assert len(data["startup"]) == (1 if mode == "paired" else len(FORCED))
    assert len(data["plan"]) == 1 and len(data["done"]) == 1
    expected = {r["phase"]: r for r in data["expected"]}
    for r in data["sample"]:
        assert r["arm"] in arms
        if r["arm"] in ("ordinary", "prepared"):
            continue
        assert r["crossings"] == expected[r["phase"]]["crossings"]
        assert r["basis-after"] == expected[r["phase"]]["basis"]
        if version == "m57":
            if r["mode"] == "incremental" and not r["crossings"]:
                assert r["aggregate-mode"] == "reuse", r
                assert r["aggregate-memberships"] == 0, r
            if r["mode"] == "incremental" and r.get("aggregate-crossings") is not None:
                assert r["aggregate-crossings"] == r["crossings"], r
            if r.get("units") is not None and r.get("visit-budget") is not None:
                assert r["units"] <= r["visit-budget"], r
    assert all(x["aggregate-index?"] == (version == "m57") for x in data["startup"])
    print(label, "verified", STEPS[shape], "steps", flush=True)
    return {"version": version, "mode": mode, "shape": shape, "size": size,
            "round": round_, "representation": representation, **data}


def score(a):
    versions = {"m56": a.m56.resolve(), "m57": a.m57.resolve()}
    paired = [(shape, n, "dag") for n in (128, 1024) for shape in SHAPES]
    paired += [("minima", n, "packed") for n in (128, 1024)]
    forced = [("density", 128, "dag"), ("density", 1024, "dag"), ("stable", 1024, "dag"),
              ("wide", 128, "dag"), ("wide", 1024, "dag"), ("fanout", 1024, "dag"),
              ("minima", 1024, "dag")]
    heldout = [(shape, 640, "dag") for shape in ("density", "stable", "wide", "fanout")]
    observations = []
    for round_ in range(a.rounds):
        for shape, n, rep in paired if round_ % 2 == 0 else reversed(paired):
            order = ("m56", "m57") if (round_ + paired.index((shape, n, rep))) % 2 == 0 else ("m57", "m56")
            same = None
            for v in order:
                data = capture(a.output, versions[v], v, "paired", shape, n, round_, rep)
                if same is not None:
                    assert data["expected"] == same
                same = data["expected"]
                observations.append(data)
    for round_ in range(a.forced_rounds):
        for shape, n, rep in forced if round_ % 2 == 0 else reversed(forced):
            observations.append(capture(a.output, versions["m57"], "m57", "forced", shape, n, round_, rep))
    for shape, n, rep in heldout:
        observations.append(capture(a.output, versions["m57"], "m57", "forced", shape, n, 0, rep))
    result = {"binaries": {v: m53.sha(b) for v, b in versions.items()}, "observations": observations}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def median_ms(rows):
    return statistics.median(r["elapsed-ns"] for r in rows) / 1e6


def summarize(result, output):
    paired = [o for o in result["observations"] if o["mode"] == "paired"]
    forced = [o for o in result["observations"] if o["mode"] == "forced"]
    summaries = {"paired": [], "forced": []}
    for shape, size, rep in sorted({(o["shape"], o["size"], o["representation"]) for o in paired}):
        selected = [o for o in paired if (o["shape"], o["size"], o["representation"]) == (shape, size, rep)]
        phases = [r["phase"] for r in selected[0]["expected"]]
        out = {"shape": shape, "size": size, "representation": rep, "steps": []}
        out["startup-ms"] = {v: median_ms([o["startup"][0] for o in selected if o["version"] == v])
                             for v in ("m56", "m57")}
        for phase in phases:
            row = {"phase": phase}
            for v in ("m56", "m57"):
                samples = [r for o in selected if o["version"] == v for r in o["sample"] if r["phase"] == phase]
                row[v] = {arm: median_ms([r for r in samples if r["arm"] == arm]) for arm in PAIRED}
                row[v]["diagnostics"] = [r for r in samples if r["arm"] == "maintained"]
            out["steps"].append(row)
        out["maintained-trace-ms"] = {v: statistics.median(
            sum(r["elapsed-ns"] for r in o["sample"] if r["arm"] == "maintained") / 1e6
            for o in selected if o["version"] == v) for v in ("m56", "m57")}
        route_totals = {}
        rounds = sorted({o["round"] for o in selected})
        for round_ in rounds:
            baseline = {r["phase"]: r for o in selected if o["version"] == "m56" and o["round"] == round_
                        for r in o["sample"] if r["arm"] == "maintained"}
            candidate = {r["phase"]: r for o in selected if o["version"] == "m57" and o["round"] == round_
                         for r in o["sample"] if r["arm"] == "maintained"}
            groups = {"covered-incremental": [p for p, r in candidate.items() if r["mode"] == "incremental"],
                      "covered-rebuild": [p for p, r in candidate.items() if r["mode"] == "build" and p != "gap-33"],
                      "gap-33": ["gap-33"]}
            for group, phases in groups.items():
                if phases:
                    route_totals.setdefault(group, []).append({"round": round_, "phases": phases,
                        "m56-ms": sum(baseline[p]["elapsed-ns"] for p in phases) / 1e6,
                        "m57-ms": sum(candidate[p]["elapsed-ns"] for p in phases) / 1e6})
        out["route-totals"] = {group: {"rounds": rows,
            "m56-median-ms": statistics.median(r["m56-ms"] for r in rows),
            "m57-median-ms": statistics.median(r["m57-ms"] for r in rows)}
            for group, rows in route_totals.items()}
        summaries["paired"].append(out)
        print("paired", shape, size, rep, out["startup-ms"], out["maintained-trace-ms"], flush=True)
    for shape, size, rep in sorted({(o["shape"], o["size"], o["representation"]) for o in forced}):
        selected = [o for o in forced if (o["shape"], o["size"], o["representation"]) == (shape, size, rep)]
        phases = [r["phase"] for r in selected[0]["expected"]]
        out = {"shape": shape, "size": size, "representation": rep, "steps": []}
        for phase in phases:
            samples = [r for o in selected for r in o["sample"] if r["phase"] == phase]
            row = {"phase": phase, "medians-ms": {arm: median_ms([r for r in samples if r["arm"] == arm])
                                                 for arm in FORCED}}
            row["diagnostics"] = {arm: [r for r in samples if r["arm"] == arm] for arm in FORCED}
            out["steps"].append(row)
        summaries["forced"].append(out)
    (output / "medians.json").write_text(json.dumps(summaries, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m56", type=Path)
    p.add_argument("m57", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--forced-rounds", type=int, default=3)
    p.add_argument("--summarize-only", action="store_true")
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    result = json.loads((a.output / "summary.json").read_text()) if a.summarize_only else score(a)
    summarize(result, a.output)
