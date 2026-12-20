#!/usr/bin/env python3
"""Validate pinned inputs and archive matched samples and build provenance."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[4]
M53 = ROOT / "benchmarks/provenance/M53"
M54 = ROOT / "benchmarks/provenance/M54"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def hashes(paths, relative_to):
    return {str(p.relative_to(relative_to)): sha(p) for p in sorted(paths)}


def manifest(path, records):
    path.write_text("".join(f"{h}  {p}\n" for p, h in records.items()))


def check_inputs():
    pinned = json.loads((M53 / "evidence/corpus-fingerprints.json").read_text())
    directories = {"stats": ROOT / "target/jank/stats-ceb",
                   "m24": ROOT / "target/jank/m24/sol/data-32768",
                   "m27": ROOT / "target/jank/m27/sol/data-32768"}
    for suite, files in pinned.items():
        for relative, digest in files.items():
            assert sha(directories[suite] / relative) == digest, (suite, relative)
    for line in (M53 / "evidence/corpus-repo-inputs.sha256").read_text().splitlines():
        digest, relative = line.split(maxsplit=1)
        assert sha(ROOT / relative) == digest, relative
    return pinned


def pack(scratch, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    source = scratch / "source/src"
    build = scratch / "build"
    records = hashes(source.rglob("*.jank"), source)
    assert records == hashes((ROOT / "src").rglob("*.jank"), ROOT / "src")
    manifest(evidence / "source.sha256", records)
    tools = [p for p in (M54 / "tools").iterdir() if p.is_file()]
    tools += [M53 / "tools" / p for p in ("corpus_bench.jank", "provenance_bench.jank", "score.py")]
    tools += [ROOT / p for p in ("benchmarks/query-maintenance/M52/tools/maintenance_bench.jank",
                                "benchmarks/authorization/tools/authorization_fixture.jank",
                                "benchmarks/authorization/M51/tools/seed.py",
                                "benchmarks/stats-ceb/count_workload.jank")]
    manifest(evidence / "tools.sha256", hashes(tools, ROOT))
    objects_root = next((build / "quick").iterdir())
    objects = hashes(objects_root.rglob("*.o"), objects_root)
    write_json(evidence / "objects.json", objects)
    seed = json.loads((build / "seed.json").read_text())
    write_json(evidence / "cache-seed.json", seed)
    unchanged = sum(objects.get(name.replace(".", "/").replace("-", "_") + ".o") == v["object-sha256"]
                    for name, v in seed["reused"].items())
    binary = {name: sha(build / name) for name in ("m54-corpus", "provenance-bench", "shared-bench")}
    recorded = {"prior-commit": "44045887eb57e39cd2261465074e4f61cc873438",
                "platform": platform.platform(), "optimization": "-O 3",
                "hardware": "Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory",
                "jank": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
                "native-dlmdb-sha256": sha(ROOT / "target/jank/libdlmdb.dylib"),
                "source-manifest-sha256": sha(evidence / "source.sha256"),
                "object-manifest-sha256": sha(evidence / "objects.json"),
                "seeded-objects": len(seed["reused"]), "final-unchanged-seeded-objects": unchanged,
                "binaries": binary}
    write_json(evidence / "build.json", recorded)
    write_json(evidence / "corpus-fingerprints.json", check_inputs())
    (evidence / "corpus-repo-inputs.sha256").write_bytes((M53 / "evidence/corpus-repo-inputs.sha256").read_bytes())
    cases = ("corpus-score", "synthetic-128", "synthetic-1024", "m24-confirmation")
    for name in cases:
        summary = (scratch / name / "summary.json").read_bytes()
        expected_binary = "m54-corpus" if name in ("corpus-score", "m24-confirmation") else "provenance-bench"
        assert json.loads(summary)["binary-sha256"] == binary[expected_binary], name
        (evidence / f"{name}.json.gz").write_bytes(gzip.compress(summary, mtime=0))
    for name in ("medians.json",):
        (evidence / name).write_bytes((scratch / "corpus-score" / name).read_bytes())
    with tarfile.open(evidence / "raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for name in (*cases, "shared"):
            for path in sorted((scratch / name).iterdir()):
                if path.suffix in (".ednl", ".stderr"):
                    archive.add(path, arcname=str(path.relative_to(scratch)), recursive=False)
    print("Archived final corpus, synthetic and shared controls. Seeded objects still byte-identical:", unchanged)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("evidence", type=Path)
    p.add_argument("--inputs-only", action="store_true")
    args = p.parse_args()
    if args.inputs_only:
        print({suite: len(files) for suite, files in check_inputs().items()})
    else:
        pack(args.scratch, args.evidence)
