#!/usr/bin/env python3
"""Archive M57 paired traces, forced routes, memory and full native continuity."""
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
REPORT = ROOT / "benchmarks/provenance/M57"
M56 = ROOT / "benchmarks/provenance/M56"
M55 = ROOT / "benchmarks/provenance/M55"
M54 = ROOT / "benchmarks/provenance/M54"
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


def pack(scratch, evidence, check_inputs):
    evidence.mkdir(parents=True, exist_ok=True)
    versions = {}
    for version, base in (("m56", "m56-"), ("m57", "")):
        source = scratch / f"{base}source/src"
        source_rows = records(source, source.rglob("*.jank"))
        if version == "m56":
            expected = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0]
                        for line in (M56 / "evidence/source.sha256").read_text().splitlines()}
            assert source_rows == expected
        else:
            assert source_rows == records(ROOT / "src", (ROOT / "src").rglob("*.jank"))
        manifest(evidence / f"source-{version}.sha256", source_rows)
        build = scratch / f"{base}build"
        obj_root = next((build / "quick").iterdir())
        objects = records(obj_root, obj_root.rglob("*.o"))
        write_json(evidence / f"objects-{version}.json", objects)
        seed = json.loads((build / "seed.json").read_text())
        write_json(evidence / f"cache-seed-{version}.json", seed)
        unchanged = sum(objects.get(name.replace(".", "/").replace("-", "_") + ".o") == r["object-sha256"]
                        for name, r in seed["reused"].items())
        binaries = ("m57-bench",) if version == "m56" else ("m57-bench", "m56-job", "m56-continuity")
        versions[version] = {"source-sha256": sha(evidence / f"source-{version}.sha256"),
            "objects-sha256": sha(evidence / f"objects-{version}.json"),
            "seeded-objects": len(seed["reused"]), "final-unchanged-seeded-objects": unchanged,
            "binaries": {module: sha(build / module) for module in binaries}}
    tools = [p for p in (REPORT / "tools").iterdir() if p.is_file()]
    tools += [M56 / "tools" / p for p in ("score.py", "m56_job.jank", "m56_continuity.jank", "minima_bench.jank", "job_inputs.py")]
    tools += [M55 / "tools" / "score.py", M54 / "tools" / "pack.py", M54 / "tools" / "score.py"]
    tools += [M53 / "tools" / p for p in ("score.py", "corpus_bench.jank", "provenance_bench.jank")]
    tools += [ROOT / p for p in ("benchmarks/query-maintenance/M52/tools/maintenance_bench.jank",
                                "benchmarks/authorization/tools/authorization_fixture.jank",
                                "benchmarks/authorization/M51/tools/seed.py",
                                "benchmarks/stats-ceb/count_workload.jank",
                                "benchmarks/JOB-bench/results/M40/tools/sample.py")]
    manifest(evidence / "tools.sha256", records(ROOT, tools))
    write_json(evidence / "build.json", {"prior-commit": "a575913297eb43fc3dafe4b84f7f739cbf855a5a",
        "platform": platform.platform(), "hardware": "Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory",
        "optimization": "-O 3", "jank": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
        "native-dlmdb-sha256": sha(ROOT / "target/jank/libdlmdb.dylib"), "versions": versions})
    if check_inputs:
        write_json(evidence / "corpus-fingerprints.json", m54.check_inputs())
        (evidence / "corpus-repo-inputs.sha256").write_bytes((M56 / "evidence/corpus-repo-inputs.sha256").read_bytes())
        job = json.loads((M56 / "evidence/job-inputs.json").read_text())
        archive = ROOT / "target/jank/job-rev-21/data.mdb"
        private = ROOT / "target/jank/m56/sol/job-view-native/data.mdb"
        assert sha(archive) == job["archive-data-mdb-before-and-after-sha256"]
        assert sha(private) == job["private-data-mdb-before-and-after-sha256"]
        job_inputs = ROOT / "target/jank/m56/sol/job-input"
        assert records(job_inputs, job_inputs.iterdir()) == job["extracted"]
        write_json(evidence / "job-inputs.json", job)
    else:
        assert (evidence / "job-inputs.json").exists()
    cases = ["traces", "memory", "continuity"]
    if (scratch / "confirmation/summary.json").exists():
        cases.append("confirmation")
    for name in cases:
        summary = (scratch / name / "summary.json").read_bytes()
        parsed = json.loads(summary)
        if name == "continuity":
            assert parsed["job-binary-sha256"] == versions["m57"]["binaries"]["m56-job"]
            assert parsed["continuity-binary-sha256"] == versions["m57"]["binaries"]["m56-continuity"]
        elif name == "confirmation":
            assert parsed["binary-sha256"] == versions["m57"]["binaries"]["m56-continuity"]
        else:
            assert parsed["binaries"] == {v: versions[v]["binaries"]["m57-bench"] for v in versions}
        (evidence / f"{name}.json.gz").write_bytes(gzip.compress(summary, mtime=0))
        for file in ("medians.json", "totals.json"):
            path = scratch / name / file
            if path.exists():
                if name == "traces":
                    (evidence / f"{name}-{file}.gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))
                else:
                    (evidence / f"{name}-{file}").write_bytes(path.read_bytes())
    with tarfile.open(evidence / "raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for name in cases:
            for path in sorted((scratch / name).iterdir()):
                if path.suffix in (".ednl", ".stderr") or path.name.endswith((".memory.csv.gz", ".memory.json")):
                    archive.add(path, arcname=str(path.relative_to(scratch)), recursive=False)
    print("Archived", len(cases), "matched data sets, verified source/binary identities.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("evidence", type=Path)
    p.add_argument("--reuse-input-checks", action="store_true", help="Only after an earlier successful full archival check")
    a = p.parse_args()
    pack(a.scratch, a.evidence, not a.reuse_input_checks)
