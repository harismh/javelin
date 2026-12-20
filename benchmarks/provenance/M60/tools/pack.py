#!/usr/bin/env python3
"""Archive matched M59/M60 evidence and verify exact source and binaries."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[4]
REPORT = ROOT / "benchmarks/provenance/M60"
PRIOR = ROOT / "benchmarks/provenance/M59"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def records(root, paths):
    return {str(p.relative_to(root)): sha(p) for p in sorted(paths)}


def manifest(path, values):
    path.write_text("".join(f"{digest}  {name}\n" for name, digest in values.items()))


def read_manifest(path):
    return {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in path.read_text().splitlines()}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def pack(scratch, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    versions = {}
    for version, prefix in (("m59", "m59-"), ("m60", "")):
        source = scratch / f"{prefix}source/src"
        source_rows = records(source, source.rglob("*.jank"))
        expected = (read_manifest(PRIOR / "evidence/source-m59.sha256") if version == "m59"
                    else records(ROOT / "src", (ROOT / "src").rglob("*.jank")))
        assert source_rows == expected
        manifest(evidence / f"source-{version}.sha256", source_rows)
        build = scratch / f"{prefix}build"
        obj_root = next((build / "quick").iterdir())
        objects = records(obj_root, obj_root.rglob("*.o"))
        write_json(evidence / f"objects-{version}.json", objects)
        seed = json.loads((build / "seed.json").read_text())
        write_json(evidence / f"cache-seed-{version}.json", seed)
        unchanged = sum(objects.get(name.replace(".", "/").replace("-", "_") + ".o") == r["object-sha256"]
                        for name, r in seed["reused"].items())
        versions[version] = {"source-sha256": sha(evidence / f"source-{version}.sha256"),
                             "objects-sha256": sha(evidence / f"objects-{version}.json"),
                             "seeded-objects": len(seed["reused"]), "unchanged-seeded-objects": unchanged,
                             "binary-sha256": sha(build / "m60-bench")}
    tool_paths = [p for p in (REPORT / "tools").rglob("*") if p.is_file()]
    tool_paths += [ROOT / f"benchmarks/provenance/{name}/tools/score.py" for name in ("M53", "M54", "M55", "M56", "M57", "M58", "M59")]
    tool_paths += [PRIOR / "tools/m59_bench.jank", PRIOR / "tools/m59_fixture.jank"]
    tool_paths += [ROOT / p for p in ("benchmarks/authorization/M51/tools/seed.py",
                                     "benchmarks/authorization/tools/authorization_fixture.jank",
                                     "benchmarks/query-maintenance/M52/tools/maintenance_bench.jank",
                                     "benchmarks/JOB-bench/results/M40/tools/sample.py")]
    manifest(evidence / "tools.sha256", records(ROOT, tool_paths))
    write_json(evidence / "build.json", {"prior-commit": "563c8630c18d22ca50ce3e1f83e95cf1517c1272",
               "platform": platform.platform(), "hardware": "Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory",
               "optimization": "-O 3", "jank": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
               "native-dlmdb-sha256": sha(ROOT / "target/jank/libdlmdb.dylib"), "versions": versions})
    for name in ("timings", "memory"):
        raw = (scratch / name / "summary.json").read_bytes()
        parsed = json.loads(raw)
        assert parsed["binaries"] == {v: versions[v]["binary-sha256"] for v in versions}
        (evidence / f"{name}.json.gz").write_bytes(gzip.compress(raw, mtime=0))
        median = scratch / name / "medians.json"
        if median.exists():
            (evidence / f"{name}-medians.json.gz").write_bytes(gzip.compress(median.read_bytes(), mtime=0))
    with tarfile.open(evidence / "raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for name in ("timings", "memory"):
            for path in sorted((scratch / name).iterdir()):
                if path.is_file() and (path.suffix in (".ednl", ".stderr") or path.name.endswith((".memory.csv.gz", ".memory.json"))):
                    archive.add(path, arcname=str(path.relative_to(scratch)), recursive=False)
    print("Archived two data sets and verified matched source/binary fingerprints.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("evidence", type=Path)
    a = p.parse_args()
    pack(a.scratch, a.evidence)
