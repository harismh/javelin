#!/usr/bin/env python3
"""Archive phase diagnostics, matched timings, memory controls and source provenance."""
import argparse
import difflib
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[4]
REPORT = ROOT / "benchmarks/provenance/M61"
M60 = ROOT / "benchmarks/provenance/M60"
M59 = ROOT / "benchmarks/provenance/M59"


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


def retention_experiment(scratch, evidence):
    """Keep the rejected draft and the six targeted preflights separate."""
    draft = scratch / "first-candidate"
    preflight = scratch / "retention-preflight"
    old = json.loads((draft / "final/summary.json").read_text())
    new = json.loads((preflight / "summary.json").read_text())
    selected = [r for r in old["runs"] if
                (r["version"], r["config"], r["size"], r["representation"],
                 r["protocol"], r["oracle"]) == ("m61", "default", 4096, "packed", "matched-gc", "early")]
    assert len(selected) == len(new["runs"]) == 6
    assert old["binaries"]["m61"] == sha(draft / "build/m61-bench")
    assert new["binaries"]["m61"] == sha(scratch / "build/m61-bench")
    relative = "javelin/query/provenance_diff.jank"
    old_source = draft / "source/src" / relative
    new_source = scratch / "source/src" / relative
    patch = "".join(difflib.unified_diff(new_source.read_text().splitlines(keepends=True),
                    old_source.read_text().splitlines(keepends=True),
                    fromfile=f"a/src/{relative}", tofile=f"b/src/{relative}", n=0))
    (evidence / "restore-rejected-draft.patch.gz").write_bytes(gzip.compress(patch.encode(), mtime=0))
    record = {"draft": {"binary-sha256": old["binaries"]["m61"], "source-sha256": sha(old_source),
                        "runs": selected},
              "preflight": {"binary-sha256": new["binaries"]["m61"], "source-sha256": sha(new_source),
                            "runs": new["runs"]}}
    raw = json.dumps(record, indent=2, sort_keys=True).encode()
    (evidence / "retention-experiment.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    with tarfile.open(evidence / "retention-experiment-raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for label, directory, runs in (("draft", draft / "final", selected),
                                       ("preflight", preflight, new["runs"])):
            for r in runs:
                stem = f"m61-default-upstream-4096-packed-tracked-{r['arm']}-matched-gc-early-{r['round']}"
                for extension in (".ednl", ".stderr", ".memory.csv.gz", ".memory.json"):
                    path = directory / (stem + extension)
                    archive.add(path, arcname=f"{label}/{path.name}", recursive=False)


def pack(scratch, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    versions = {}
    for version, prefix in (("m59", "m59-"), ("m60", "m60-"), ("m61", "")):
        source = scratch / f"{prefix}source/src"
        source_rows = records(source, source.rglob("*.jank"))
        if version == "m59":
            expected = read_manifest(M59 / "evidence/source-m59.sha256")
        elif version == "m60":
            expected = read_manifest(M60 / "evidence/source-m60.sha256")
        else:
            expected = records(ROOT / "src", (ROOT / "src").rglob("*.jank"))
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
                             "binary-sha256": sha(build / "m61-bench")}
    tool_paths = {p for p in (REPORT / "tools").rglob("*") if p.is_file()}
    tool_paths |= {M60 / p for p in ("tools/m60_bench.jank", "tools/score.py", "tools/m59/m60_adapter.jank", "tools/m60/m60_adapter.jank")}
    tool_paths |= {ROOT / f"benchmarks/provenance/{name}/tools/score.py" for name in ("M53", "M54", "M55", "M56", "M57", "M58", "M59")}
    tool_paths |= {M59 / "tools/m59_bench.jank", M59 / "tools/m59_fixture.jank"}
    tool_paths |= {ROOT / p for p in ("benchmarks/authorization/M51/tools/seed.py",
                                     "benchmarks/authorization/tools/authorization_fixture.jank",
                                     "benchmarks/query-maintenance/M52/tools/maintenance_bench.jank",
                                     "benchmarks/JOB-bench/results/M40/tools/sample.py")}
    manifest(evidence / "tools.sha256", records(ROOT, tool_paths))
    write_json(evidence / "build.json", {"prior-commits": {"m59": "563c8630c18d22ca50ce3e1f83e95cf1517c1272",
                                                           "m60": "a86bb6811186ebadf3f606e888498453cb56cc0c"},
               "platform": platform.platform(), "hardware": "Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory",
               "optimization": "-O 3", "jank": subprocess.check_output(["jank", "print-binary-version"], text=True).strip(),
               "native-dlmdb-sha256": sha(ROOT / "target/jank/libdlmdb.dylib"), "versions": versions})
    for name in ("diagnostic", "timings", "final"):
        raw = (scratch / name / "summary.json").read_bytes()
        parsed = json.loads(raw)
        expected = {v: versions[v]["binary-sha256"] for v in versions if name != "diagnostic" or v != "m61"}
        assert parsed["binaries"] == expected
        by_case = {}
        for run in parsed["runs"]:
            case = tuple(run[k] for k in ("scenario", "size", "history", "representation"))
            # Independent expected output counts must stay identical across
            # binaries, reader modes and oracle timing protocols.
            assert by_case.setdefault(case, run["expected"]) == run["expected"]
        (evidence / f"{name}.json.gz").write_bytes(gzip.compress(raw, mtime=0))
        median = scratch / name / "medians.json"
        (evidence / f"{name}-medians.json.gz").write_bytes(gzip.compress(median.read_bytes(), mtime=0))
    with tarfile.open(evidence / "raw.tar.gz", "w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for name in ("diagnostic", "timings", "final"):
            for path in sorted((scratch / name).iterdir()):
                if path.is_file() and (path.suffix in (".ednl", ".stderr") or path.name.endswith((".memory.csv.gz", ".memory.json"))):
                    archive.add(path, arcname=str(path.relative_to(scratch)), recursive=False)
    print("Archived three data sets and verified matched source/binary fingerprints.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("evidence", type=Path)
    p.add_argument("--retention-experiment", action="store_true")
    a = p.parse_args()
    pack(a.scratch, a.evidence)
    if a.retention_experiment:
        retention_experiment(a.scratch, a.evidence)
