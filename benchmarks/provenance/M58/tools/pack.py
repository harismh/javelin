#!/usr/bin/env python3
"""Package measured M58 evidence, verifying inputs, source snapshots and binaries."""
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
REPORT = ROOT / "benchmarks/provenance/M58"
PRIOR = ROOT / "benchmarks/provenance/M57"
M54 = ROOT / "benchmarks/provenance/M54"
spec = importlib.util.spec_from_file_location("m54_pack", M54 / "tools/pack.py")
m54 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m54)


def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def records(root, paths):
    return {str(p.relative_to(root)): sha(p) for p in sorted(paths)}


def manifest(path, values):
    path.write_text("".join(f"{digest}  {name}\n" for name, digest in values.items()))


def read_manifest(path):
    return {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in path.read_text().splitlines()}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def check_inputs():
    corpus = m54.check_inputs()
    job = json.loads((PRIOR / "evidence/job-inputs.json").read_text())
    archive = ROOT / "target/jank/job-rev-21/data.mdb"
    private = ROOT / "target/jank/m56/sol/job-view-native/data.mdb"
    assert sha(archive) == job["archive-data-mdb-before-and-after-sha256"]
    assert sha(private) == job["private-data-mdb-before-and-after-sha256"]
    extracted = ROOT / "target/jank/m56/sol/job-input"
    assert records(extracted, extracted.iterdir()) == job["extracted"]
    return corpus, job


def pack(scratch, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    provenance = json.loads((PRIOR / "evidence/build.json").read_text())
    versions = {}
    for version, prefix in (("m57", "m57-"), ("m58", "")):
        source = scratch / f"{prefix}source/src"
        source_rows = records(source, source.rglob("*.jank"))
        expected = read_manifest(PRIOR / "evidence/source-m57.sha256") if version == "m57" else records(ROOT / "src", (ROOT / "src").rglob("*.jank"))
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
        modules = ["m57-bench", "m58-write"] + (["m56-job", "m56-continuity", "m58-write-steady"] if version == "m58" else [])
        binaries = {name: sha(build / name) for name in modules}
        if version == "m57":
            assert binaries["m57-bench"] == provenance["versions"]["m57"]["binaries"]["m57-bench"]
        versions[version] = {"source-sha256": sha(evidence / f"source-{version}.sha256"),
                             "objects-sha256": sha(evidence / f"objects-{version}.json"),
                             "seeded-objects": len(seed["reused"]), "unchanged-seeded-objects": unchanged,
                             "binaries": binaries}
    tool_paths = {ROOT / name for name in read_manifest(PRIOR / "evidence/tools.sha256")}
    tool_paths |= {p for p in (REPORT / "tools").iterdir() if p.is_file()}
    manifest(evidence / "tools.sha256", records(ROOT, tool_paths))
    write_json(evidence / "build.json", {"prior-commit": "1c3decd288eea503d6a80f00557b7aee5ce2e01f",
               "platform": platform.platform(), "hardware": "Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory",
               "optimization": "-O 3", "jank": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
               "native-dlmdb-sha256": sha(ROOT / "target/jank/libdlmdb.dylib"), "versions": versions})
    corpus, job = check_inputs()
    write_json(evidence / "corpus-fingerprints.json", corpus)
    write_json(evidence / "job-inputs.json", job)
    (evidence / "corpus-repo-inputs.sha256").write_bytes((PRIOR / "evidence/corpus-repo-inputs.sha256").read_bytes())
    cases = ("traces", "memory", "writes", "continuity", "steady", "confirmation")
    for name in cases:
        path = scratch / name / "summary.json"
        raw = path.read_bytes()
        parsed = json.loads(raw)
        if name in ("continuity", "confirmation"):
            assert parsed["job-binary-sha256"] == versions["m58"]["binaries"]["m56-job"]
            assert parsed["continuity-binary-sha256"] == versions["m58"]["binaries"]["m56-continuity"]
        elif name == "steady":
            assert parsed["binary-sha256"] == versions["m58"]["binaries"]["m58-write-steady"]
            assert parsed["datalevin"]["driver-sha256"] == sha(REPORT / "tools/write_datalevin_steady.clj")
        else:
            binary = "m58-write" if name == "writes" else "m57-bench"
            assert parsed["binaries"] == {v: versions[v]["binaries"][binary] for v in versions}
            if name == "writes":
                assert parsed["datalevin"]["driver-sha256"] == sha(REPORT / "tools/write_datalevin.clj")
        (evidence / f"{name}.json.gz").write_bytes(gzip.compress(raw, mtime=0))
        for file in ("medians.json", "totals.json"):
            path = scratch / name / file
            if path.exists():
                if name == "continuity":
                    (evidence / f"{name}-{file}").write_bytes(path.read_bytes())
                else:
                    (evidence / f"{name}-{file}.gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    with tarfile.open(evidence / "raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for name in cases:
            for path in sorted((scratch / name).rglob("*")):
                if path.is_file() and (path.suffix in (".ednl", ".stderr") or path.name.endswith((".memory.csv.gz", ".memory.json"))):
                    archive.add(path, arcname=str(path.relative_to(scratch)), recursive=False)
    print("Archived", len(cases), "data sets and verified binary/source/input identities.", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("evidence", type=Path)
    p.add_argument("--inputs-only", action="store_true")
    a = p.parse_args()
    if a.inputs_only:
        check_inputs()
        print("Pinned corpus and JOB input identities verified.")
    else:
        pack(a.scratch, a.evidence)
