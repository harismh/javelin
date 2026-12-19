#!/usr/bin/env python3
"""Collect and independently verify staged scale41 benchmark observations."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from statistics import median
from collections import defaultdict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "M40" / "tools"))
from sample import run, validate_memory
from oracle import GROUPS, answers, group_facts, edn, payload_prefix_count


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_log(prefix):
    lines = Path(str(prefix) + ".ednl").read_text().splitlines()
    assert lines and all(not line.startswith("#error") for line in lines), prefix
    assert ":stage :done" in lines[-1], (prefix, lines[-1])
    return lines


def verify(prefix, mode, n, value, revision=None):
    lines = read_log(prefix)
    end = lines[-1]
    assert f":owners {n}" in end
    assert f':mode "{mode}"' in end, end
    if mode == "admit":
        assert ':stage :admit' in lines[0] and f':group "{value}"' in lines[0]
        assert re.search(rf":facts {group_facts(n, value)}\b", lines[0])
        assert re.search(rf":revision {GROUPS.index(value)+1}\b",lines[0]) or n != 152000000
    elif mode in ("query", "trace", "trace41"):
        expected = edn(answers(n)[value])
        answer = lines[0]
        assert f':query "{value}"' in answer, answer
        assert re.search(r":result " + re.escape(expected) + r"(?=[, }])", answer), answer
        method = re.search(r":method :([^ ,}]+)", answer).group(1)
        if n >= 152000000 and revision and ("-count" in value or value in ("shuffle-broad-min","out-of-core-join")):
            if revision == "m41":
                assert method == "packed-reference-join", answer
                if mode == "trace41":
                    assert ":route :packed-reference-join" in answer and ":operation :columns-join" in answer
                    fields = {k: int(v) for k,v in re.findall(r":([\w-]+) (\d+)", answer)}
                    assert fields["source-rows-visited"] + fields["source-rows-pruned"] == n
                    assert fields["target-selection-bytes"] == (n+7)//8
                    assert fields["target-selected"] > 0
            else:
                assert method in ("windowed-weighted-tree", "windowed-semijoin-minima"), answer
        if mode == "trace41":
            assert len(lines) == 3 and ":stage :pruning" in lines[1]
    elif mode == "layout":
        facts = sum(group_facts(n, g) for g in GROUPS[:int(value)])
        assert re.search(rf":facts {facts}\b", lines[0]), lines[0]
        assert f":revision {value}" in lines[0]
        expected_attrs = {
            "source/rank": (n, n*8, 0), "target/rank": (n,n*8,0),
            "source/value": (n-n//17,n*8,0),
            "source/clustered": (n,n*4,0), "source/shuffled": (n,n*4,0),
            "source/label": (n,n*4,n*20), "target/label": (n,n*4,n*20),
            **{f"{side}/p{i}": (n,n*8,0) for side in ("source","target") for i in range(32)},
        }
        actual = {}
        for attr, body in re.findall(r":([\w]+/[\w]+) \{([^}]+)\}", lines[0]):
            fields = {k: int(v) for k, v in re.findall(r":([\w-]+) (\d+)", body)}
            if "values-bytes" in fields:
                actual[attr] = (fields["facts"],fields["values-bytes"],fields["pool-bytes"])
                assert fields["segments"] > 0
                assert fields["stats-segments"] == (fields["segments"] if revision == "m41" else 0)
        if int(value) == len(GROUPS):
            assert actual == expected_attrs, (actual, expected_attrs)
    elif mode == "sample-bytes":
        samples = [line for line in lines if ":stage :bytes" in line]
        assert len(samples) == len(GROUPS)
        for group, line in zip(GROUPS,samples):
            assert f':group "{group}"' in line
            blobs = dict((name,int(size)) for name,size in re.findall(r'\["([^"]+)" (\d+)\]',line))
            assert blobs["catalog.tsv"] > 0
            for extension in (".v",".b") + ((".pool",) if "label" in group else ()):
                assert any(name.endswith(extension) and size > 0 for name,size in blobs.items())
    elif mode == "mixed":
        prior = next(line for line in lines if ":stage :pinned-reader" in line)
        after = next(line for line in lines if ":stage :new-reader" in line)
        written = next(line for line in lines if ":stage :mixed-write" in line)
        original = answers(n)["cluster-selective-count"]
        assert re.search(rf":count {original}\b", prior)
        assert re.search(rf":count {original-1}\b", after)
        assert ":new-label []" in prior
        eid = int(re.search(r":eid (\d+)", written)[1])
        assert f":new-label [[{eid-1}]]" in after
        rev = int(re.search(r":revision (\d+)", written)[1])
        assert f":revision {rev-1}" in prior and f":revision {rev}" in after
    elif mode in ("concurrent","concurrent41"):
        during = next(line for line in lines if ":stage :concurrent," in line)
        after = next(line for line in lines if ":stage :concurrent-new" in line)
        fields = {k: int(v) for k, v in re.findall(r":([\w-]+) (\d+)", during)}
        original = (answers(n)["cluster-broad-count"] - 1 if mode == "concurrent"
                    else payload_prefix_count(n//8))
        assert fields["old-count"] == original
        assert fields["write-revision"] == fields["old-revision"] + 1
        assert f":revision {fields['write-revision']}" in after and f":count {original-1}" in after
        overlap = fields["read-start"] <= fields["write-start"] <= fields["write-end"] <= fields["read-end"]
        assert f":commit-during-read? {str(overlap).lower()}" in during
        if mode == "concurrent41":
            assert overlap, during
            assert fields["old-value"] == 5 and fields["selected-owners"] == n//8
            assert ":new-value 0" in after
    return lines


def record(args, revision, mode, value, prefix, expected=None):
    build = args.builds[revision]
    prefix = args.output / prefix
    print(prefix.name, flush=True)
    if mode == "trace41":
        command = [build / "trace41", args.database, args.n, value, edn(expected)]
    elif mode == "concurrent41":
        command = [build / "concurrent41", args.database, args.n, value]
    else:
        command = [build / "scale41", mode, args.database, args.input, args.n, value,
                   edn(expected) if expected is not None else "nil"]
    memory = run(prefix, command)
    lines = verify(prefix, mode, args.n, value, revision)
    # Additional lightweight metadata makes the run set machine-verifiable.
    metadata = {"revision": revision, "mode": mode, "value": value,
                "owners": args.n, "expected": expected}
    prefix.with_suffix(".run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(lines[0][:350], flush=True)
    print(f"Peak {memory['peak_physical_footprint_bytes']/2**20:.1f} MiB", flush=True)


def collect(args):
    args.output.mkdir(parents=True, exist_ok=True)
    args.builds = {"m40": args.m40, "m41": args.m41}
    n = args.n
    if args.action == "admit":
        for group in GROUPS:
            record(args, args.revision, "admit", group, f"{args.revision}-{group}")
        record(args, args.revision, "layout", str(len(GROUPS)), f"{args.revision}-layout")
    elif args.action == "one-admit":
        record(args, args.revision, "admit", args.shape, f"{args.revision}-{args.shape}")
    elif args.action == "query":
        expected = answers(n)
        order = (("m41","m40"), ("m40","m41")) if args.reverse else (("m40","m41"), ("m41","m40"))
        for shape in args.shapes or [s for s in expected if s != "out-of-core-join"]:
            for r, revs in enumerate(order[:args.rounds]):
                for revision in revs:
                    record(args, revision, "query", shape, f"{shape}-{revision}-{r}", expected[shape])
    elif args.action == "query-one":
        expected = answers(n)
        for shape in args.shapes:
            record(args, args.revision, "query", shape, f"{shape}-{args.revision}-single", expected[shape])
    elif args.action in ("trace", "trace41"):
        expected = answers(n)
        for shape in args.shapes:
            record(args, args.revision, args.action, shape,
                   f"{shape}-{args.revision}-{args.action}", expected[shape])
    elif args.action == "sample":
        record(args, args.revision, "sample-bytes", "_", f"{args.revision}-sample-bytes")
    elif args.action == "mixed":
        record(args, "m41", "mixed", str(answers(n)["cluster-selective-count"]), "mixed")
        record(args, "m41", "concurrent", str(answers(n)["cluster-broad-count"]-1), "concurrent")
    elif args.action == "concurrent-long":
        record(args, "m41", "concurrent41", str(payload_prefix_count(n//8)), "concurrent-long")


def summarize(directory, output=None, quiet=False):
    grouped = defaultdict(list)
    for marker in sorted(directory.rglob("*.run.json")):
        meta = json.loads(marker.read_text())
        prefix = marker.with_name(marker.name.removesuffix(".run.json"))
        # Validate memory from the raw samples and all independent numerical answers.
        lines = verify(prefix, meta["mode"], meta["owners"], meta["value"], meta["revision"])
        mem = validate_memory(prefix)
        times = re.findall(r":elapsed-ns (\d+)", lines[0])
        grouped[(meta["mode"], meta["value"], meta["revision"])].append({
            "label": str(prefix.relative_to(directory)),
            "elapsed_seconds": int(times[0])/1e9 if times else None,
            "peak_physical_footprint_bytes": mem["peak_physical_footprint_bytes"],
            "peak_resident_bytes": mem["peak_resident_bytes"],
            "last_sample_pageins": mem["last_sample_pageins"],
            "last_sample_disk_read_bytes": mem["last_sample_disk_read_bytes"],
        })
    summary = []
    for key, observations in sorted(grouped.items()):
        times = [x["elapsed_seconds"] for x in observations if x["elapsed_seconds"] is not None]
        summary.append({"mode": key[0], "value": key[1], "revision": key[2],
                        "median_seconds": median(times) if times else None,
                        "observations": observations})
    if output:
        output.write_text(json.dumps(summary,indent=2)+"\n")
    elif not quiet:
        print(json.dumps(summary,indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("admit","one-admit","query","query-one","trace","trace41",
                                           "sample","mixed","concurrent-long","summarize"))
    parser.add_argument("output", type=Path)
    for option in ("m40","m41","database","input"):
        parser.add_argument("--"+option,type=Path)
    parser.add_argument("--revision", choices=("m40","m41"),default="m41")
    parser.add_argument("--n",type=int,default=152000000)
    parser.add_argument("--shape")
    parser.add_argument("--shapes",nargs="+")
    parser.add_argument("--rounds",type=int,choices=(1,2),default=2)
    parser.add_argument("--reverse",action="store_true")
    args = parser.parse_args()
    summarize(args.output) if args.action == "summarize" else collect(args)
