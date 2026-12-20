#!/usr/bin/env python3
"""Archive the scored M55 run with both source and binary identities."""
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
M55 = ROOT / "benchmarks/provenance/M55"
M54 = ROOT / "benchmarks/provenance/M54"
M53 = ROOT / "benchmarks/provenance/M53"
spec = importlib.util.spec_from_file_location("m54_pack", M54 / "tools/pack.py")
m54 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m54)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(root, paths):
    return {str(p.relative_to(root)): sha(p) for p in sorted(paths)}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def manifest(path, values):
    path.write_text("".join(f"{digest}  {file}\n" for file, digest in values.items()))


def pack(scratch, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    versions = {}
    for version in ("m54", "m55", "profile"):
        source = scratch / f"{version}-source/src"
        source_rows = records(source, source.rglob("*.jank"))
        if version == "m54":
            expected = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0]
                        for line in (M54 / "evidence/source.sha256").read_text().splitlines()}
            assert source_rows == expected
        elif version == "m55":
            assert source_rows == records(ROOT / "src", (ROOT / "src").rglob("*.jank"))
        manifest(evidence / f"source-{version}.sha256", source_rows)
        build = scratch / f"{version}-build"
        obj_root = next((build / "quick").iterdir())
        objects = records(obj_root, obj_root.rglob("*.o"))
        write_json(evidence / f"objects-{version}.json", objects)
        seed_path = build / "seed.json"
        seed = json.loads(seed_path.read_text()) if seed_path.exists() else {"reused": {}}
        write_json(evidence / f"cache-seed-{version}.json", seed)
        unchanged = sum(objects.get(name.replace(".", "/").replace("-", "_") + ".o") == r["object-sha256"]
                        for name, r in seed["reused"].items())
        binaries = ("m54-profile",) if version == "profile" else ("m55-corpus", "m55-logical")
        versions[version] = {
            "source-sha256": sha(evidence / f"source-{version}.sha256"),
            "objects-sha256": sha(evidence / f"objects-{version}.json"),
            "seeded-objects": len(seed["reused"]), "final-unchanged-seeded-objects": unchanged,
            "binaries": {name: sha(build / name) for name in binaries},
        }
    tools = [p for p in (M55 / "tools").iterdir() if p.is_file()]
    tools += [M54 / "tools" / p for p in ("score.py", "pack.py", "shared_bench.jank")]
    tools += [M53 / "tools" / p for p in ("corpus_bench.jank", "provenance_bench.jank", "score.py")]
    tools += [ROOT / p for p in ("benchmarks/query-maintenance/M52/tools/maintenance_bench.jank",
                                "benchmarks/authorization/tools/authorization_fixture.jank",
                                "benchmarks/authorization/M51/tools/seed.py",
                                "benchmarks/stats-ceb/count_workload.jank")]
    manifest(evidence / "tools.sha256", records(ROOT, tools))
    write_json(evidence / "build.json", {
        "versions": versions, "platform": platform.platform(),
        "hardware": "Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory",
        "optimization": "-O 3", "jank": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
        "native-dlmdb-sha256": sha(ROOT / "target/jank/libdlmdb.dylib"),
        "m54-restore-patch-sha256": sha(M55 / "tools/restore-m54.patch"),
    })
    write_json(evidence / "corpus-fingerprints.json", m54.check_inputs())
    (evidence / "corpus-repo-inputs.sha256").write_bytes((M54 / "evidence/corpus-repo-inputs.sha256").read_bytes())
    cases = ("profile", "corpus", "logical", "m24-confirmation")
    for name in cases:
        summary = (scratch / name / "summary.json").read_bytes()
        parsed = json.loads(summary)
        if name == "profile":
            assert parsed["binary-sha256"] == versions["profile"]["binaries"]["m54-profile"]
        else:
            module = "m55-corpus" if name in ("corpus", "m24-confirmation") else "m55-logical"
            for version in ("m54", "m55"):
                assert parsed["binaries"][version] == versions[version]["binaries"][module]
        (evidence / f"{name}.json.gz").write_bytes(gzip.compress(summary, mtime=0))
        if name != "profile":
            for file in ("medians.json", "totals.json"):
                path = scratch / name / file
                if path.exists():
                    (evidence / f"{name}-{file}").write_bytes(path.read_bytes())
    with tarfile.open(evidence / "raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for name in cases:
            for path in sorted((scratch / name).iterdir()):
                if path.suffix in (".ednl", ".stderr"):
                    archive.add(path, arcname=str(path.relative_to(scratch)), recursive=False)
    print("Archived", len(cases), "matched measurement sets")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("evidence", type=Path)
    p.add_argument("--inputs-only", action="store_true")
    a = p.parse_args()
    if a.inputs_only:
        print({k: len(v) for k, v in m54.check_inputs().items()})
    else:
        pack(a.scratch, a.evidence)
