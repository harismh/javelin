#!/usr/bin/env python3
"""Serial frozen-source JIT diagnostic for the encoded fused-row repair."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE.parents[1]/"M40/tools"))
from sample import run, validate_memory


def token(line, key):
    match = re.search(rf":{re.escape(key)} ([^, }}]+)", line)
    assert match, (key, line)
    return match[1].removeprefix(":")


def source_digest(source):
    lines = []
    for path in sorted((source/"src").rglob("*")):
        if path.is_file():
            lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(source)}\n")
    assert len(lines) == 99
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def parse(prefix, iterations):
    traces, encoding, fused, retained = [], [], [], []
    observations = defaultdict(lambda: defaultdict(list))
    stat_passes = defaultdict(list)
    stat_pass = None
    passed = False
    for line in prefix.with_suffix(".ednl").read_text().splitlines():
        if line.startswith("count "):
            _, query, count, elapsed = line.split()
            assert stat_pass is not None
            stat_passes[stat_pass].append([int(query), int(count), int(elapsed)])
            continue
        if not line.startswith("{:"):
            continue
        phase = token(line, "phase")
        if phase in ("warm", "score", "trace", "retained"):
            fixture, shape, policy = (token(line, key) for key in ("fixture", "shape", "policy"))
        if phase in ("warm", "score"):
            key = (fixture, token(line, "state"), shape, policy)
            row = {"trial":int(token(line,"trial")), "ns":int(token(line,"ns")), "matches":int(token(line,"matches"))}
            assert row["ns"] > 0
            observations[key][phase].append(row)
        elif phase == "trace":
            traces.append({"fixture":fixture, "state":token(line,"state"), "shape":shape,"policy":policy,
                           "matches":int(token(line,"matches")),"actual_route":token(line,"actual-route"),
                           "intended_route":token(line,"intended-route"),"fallback":token(line,"route-fallback"),
                           "preferred_kernel":token(line,"preferred-kernel"),"native":line})
        elif phase == "retained":
            retained.append({"fixture":fixture,"shape":shape,"policy":policy,"matches":int(token(line,"matches"))})
        elif phase == "encoding":
            encoding.append(line)
        elif phase == "typed-source":
            fused.append({"fixture":token(line,"fixture"),"state":token(line,"state"),
                          "fused_plan":token(line,"fused-plan?")=="true", "matches":int(token(line,"matches")),
                          "native_matches":int(token(line,"native-matches")),"native":line})
        elif phase == "stats":
            stat_pass = token(line,"pass")
        elif phase == "passed":
            assert int(token(line,"iterations")) == iterations
            passed = True
        else:
            raise AssertionError(line)
    assert passed and len(encoding)==4 and len(fused)==4
    groups = []
    for (fixture,state,shape,policy), values in sorted(observations.items()):
        assert len(values["warm"])==2 and len(values["score"])==iterations
        assert [r["trial"] for r in values["score"]]==list(range(iterations))
        matches={r["matches"] for group in values.values() for r in group}
        assert len(matches)==1
        matching=[t for t in traces if (t["fixture"],t["state"],t["shape"],t["policy"])==(fixture,state,shape,policy)]
        assert len(matching)==1 and matching[0]["matches"]==next(iter(matches))
        groups.append({"fixture":fixture,"state":state,"shape":shape,"policy":policy,
                       "matches":next(iter(matches)),"median_score_ns":median(r["ns"] for r in values["score"]),
                       "observations":dict(values),"trace":matching[0]})
    assert len(groups)==len(traces)
    assert len(retained)==len([g for g in groups if g["state"]=="sealed"])
    for row in retained:
        expected=next(g for g in groups if g["state"]=="sealed" and all(g[key]==row[key] for key in ("fixture","shape","policy")))
        assert expected["matches"]==row["matches"]
    assert set(stat_passes)=={"prime","score-0","score-1"}
    assert all([x[0] for x in group]==list(range(1,147)) for group in stat_passes.values())
    assert [[x[:2] for x in group] for group in stat_passes.values()].count([x[:2] for x in stat_passes["prime"]])==3
    stats_totals={label:sum(r[2] for r in data) for label,data in stat_passes.items()}
    return {"query_groups":groups,"encoding":encoding,"typed_sources":fused,"retained":retained,
            "stats_passes":dict(stat_passes),"stats_totals_ns":stats_totals,
            "stats_median_ns":median(stats_totals[k] for k in ("score-0","score-1")),
            "process_memory_including_jit":validate_memory(prefix)}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--arm",nargs=2,action="append",required=True,metavar=("LABEL","FROZEN_SOURCE"))
    parser.add_argument("--stats",type=Path,required=True)
    parser.add_argument("--iterations",type=int,default=6)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    args.output=args.output.resolve()
    stats=args.stats.resolve()
    arms={}
    for label,source_name in args.arm:
        source=Path(source_name).resolve()
        sandbox=args.output/f"{label}-jit"
        sandbox.mkdir()
        store=sandbox/"store"
        store.mkdir()
        paths=":".join(str(p) for p in (source/"src",HERE,ROOT/"benchmarks/analytics",ROOT/"benchmarks/stats-ceb"))
        command=["env",f"XDG_CACHE_HOME={sandbox/'cache'}","jank","-O","3","--module-path",paths,
                 "--target-dir",sandbox,"--build-dir",sandbox/"native",
                 "-I",ROOT/"target/jank/dlmdb/libraries/liblmdb","-l",ROOT/"target/jank/libdlmdb.dylib",
                 "-l","z","run-main","forward-followup","--",store,stats,args.iterations]
        print(label,source_digest(source),flush=True)
        prefix=args.output/label
        run(prefix,command)
        arms[label]={"source_manifest_sha256":source_digest(source),**parse(prefix,args.iterations)}
        (args.output/"summary.json").write_text(json.dumps(arms,indent=2)+"\n")
    print("complete",flush=True)
