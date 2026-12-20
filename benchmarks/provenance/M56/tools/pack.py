#!/usr/bin/env python3
"""Record exact M56 source/binary, input and measurement identities."""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[4]
REPORT = ROOT / "benchmarks/provenance/M56"
M54 = ROOT / "benchmarks/provenance/M54"
M55 = ROOT / "benchmarks/provenance/M55"
M53 = ROOT / "benchmarks/provenance/M53"
spec = importlib.util.spec_from_file_location("m54_pack", M54 / "tools/pack.py")
m54 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m54)


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(2**20), b""):
            digest.update(block)
    return digest.hexdigest()


def records(root, paths):
    return {str(p.relative_to(root)): sha(p) for p in sorted(paths)}


def manifest(path, values):
    path.write_text("".join(f"{digest}  {file}\n" for file, digest in values.items()))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def pack(scratch, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    source = scratch / "source/src"
    source_rows = records(source, source.rglob("*.jank"))
    assert source_rows == records(ROOT / "src", (ROOT / "src").rglob("*.jank"))
    manifest(evidence / "source.sha256", source_rows)
    build = scratch / "build"
    obj_root = next((build / "quick").iterdir())
    objects = records(obj_root, obj_root.rglob("*.o"))
    write_json(evidence / "objects.json", objects)
    seed = json.loads((build / "seed.json").read_text())
    write_json(evidence / "cache-seed.json", seed)
    unchanged = sum(objects.get(name.replace(".", "/").replace("-", "_") + ".o") == r["object-sha256"]
                    for name, r in seed["reused"].items())
    binaries = {name: sha(build / name) for name in ("m56-job", "m56-continuity", "minima-bench")}
    write_json(evidence / "build.json", {"prior-commit": "b038996459e1c00ddf5cb04b627bd771f2ae1eba",
        "platform": platform.platform(), "hardware": "Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory",
        "optimization": "-O 3", "jank": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
        "native-dlmdb-sha256": sha(ROOT / "target/jank/libdlmdb.dylib"),
        "source-sha256": sha(evidence / "source.sha256"), "objects-sha256": sha(evidence / "objects.json"),
        "seeded-objects": len(seed["reused"]), "final-unchanged-seeded-objects": unchanged,
        "binaries": binaries})
    tools = [p for p in (REPORT / "tools").iterdir() if p.is_file()]
    tools += [M55 / "tools/score.py", M54 / "tools/score.py", M54 / "tools/pack.py"]
    tools += [M53 / "tools" / p for p in ("score.py", "corpus_bench.jank", "provenance_bench.jank")]
    tools += [ROOT / p for p in ("benchmarks/query-maintenance/M52/tools/maintenance_bench.jank",
                                "benchmarks/authorization/tools/authorization_fixture.jank",
                                "benchmarks/authorization/M51/tools/seed.py",
                                "benchmarks/stats-ceb/count_workload.jank",
                                "benchmarks/JOB-bench/jank/job_bench.jank")]
    manifest(evidence / "tools.sha256", records(ROOT, tools))
    write_json(evidence / "corpus-fingerprints.json", m54.check_inputs())
    (evidence / "corpus-repo-inputs.sha256").write_bytes((M54 / "evidence/corpus-repo-inputs.sha256").read_bytes())
    archive_hash = sha(ROOT / "target/jank/job-rev-21/data.mdb")
    private_hash = sha(scratch / "job-view-native/data.mdb")
    assert archive_hash == "c94f406b3eba212ad1da900b839ccb7f8ad980f336034dd7e13a9364716645b4"
    assert private_hash == "3d85e3988d2446a6b582ea3617e662958c69ce805595467230f6755a53c88a48"
    write_json(evidence / "job-inputs.json", {
        "archive-data-mdb-before-and-after-sha256": archive_hash,
        "private-data-mdb-before-and-after-sha256": private_hash,
        "revision": 21, "facts": 277878454,
        "oracle-archive-sha256": sha(ROOT / "benchmarks/JOB-bench/results/2026-12-07-job-range-scans/captures.tar.gz"),
        "extracted": records(scratch / "job-input", (scratch / "job-input").iterdir()),
        "preparation-binary-sha256": sha(ROOT / "target/jank/m40/sol/final-build/job-bench"),
    })
    cases = ("corpus", "minima")
    for name in cases:
        summary = (scratch / name / "summary.json").read_bytes()
        parsed = json.loads(summary)
        if name == "corpus":
            assert parsed["job-binary-sha256"] == binaries["m56-job"]
            assert parsed["continuity-binary-sha256"] == binaries["m56-continuity"]
        else:
            assert parsed["binary-sha256"] == binaries["minima-bench"]
        (evidence / f"{name}.json.gz").write_bytes(gzip.compress(summary, mtime=0))
        for file in ("medians.json", "totals.json"):
            path = scratch / name / file
            if path.exists():
                (evidence / f"{name}-{file}").write_bytes(path.read_bytes())
    with tarfile.open(evidence / "raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for name in cases:
            for path in sorted((scratch / name).iterdir()):
                if path.suffix in (".ednl", ".stderr"):
                    archive.add(path, arcname=str(path.relative_to(scratch)), recursive=False)
    print("Archived corpus and bounded minima. Both JOB data files unchanged; seeded objects:", unchanged)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("evidence", type=Path)
    a = p.parse_args()
    pack(a.scratch, a.evidence)
