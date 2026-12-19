#!/usr/bin/env python3
"""Offline verification of the normalized M41 archive, without changing it."""
import hashlib
import json
import re
from pathlib import Path
import sys
import shutil
import subprocess
import tarfile
import tempfile
sys.dont_write_bytecode = True

from verify_bounds import verify as verify_bounds
from scale import summarize, validate_memory
from job41 import summarize as verify_job
from oracle import GROUPS, group_facts

REPORT = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else Path(__file__).resolve().parent.parent


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    sumfile = REPORT / "SHA256SUMS"
    declared = {}
    for line in sumfile.read_text().splitlines():
        sha, name = line.split("  ", 1)
        assert name not in declared
        declared[name] = sha
        assert digest(REPORT / name) == sha, name
    actual = {str(p.relative_to(REPORT)) for p in REPORT.rglob("*") if p.is_file()
              and p != sumfile and "__pycache__" not in p.parts}
    assert actual == set(declared), actual ^ set(declared)
    n = 152_000_000
    inventory = json.loads((REPORT/"input-manifest.json").read_text())
    assert tuple(group["group"] for group in inventory) == GROUPS
    for group in inventory:
        assert group["facts"] == group_facts(n,group["group"])
        assert len(group["files"]) == 3*group["segments"] + 1
        assert all(len(f["sha256"])==64 and f["bytes"] >= 0 and f["allocated_bytes"]>=0 for f in group["files"])
        assert sum(f["bytes"] for f in group["files"] if f["file"].endswith(".v")) == group["values_bytes"]
        assert sum(f["bytes"] for f in group["files"] if f["file"].endswith(".b")) == group["bitmap_bytes"]
        assert sum(f["bytes"] for f in group["files"] if f["file"].endswith(".pool")) == group["pool_bytes"]
    assert sum(g["facts"] for g in inventory)==10_783_058_824
    assert sum(g["values_bytes"] for g in inventory if "payload" in g["group"])==77_824_000_000
    storage = json.loads((REPORT/"storage.json").read_text())
    assert storage["sha256_before_read_suite"] == storage["sha256_after_read_suite"]
    assert storage["file_bytes"] > 3*(24*2**30)
    verify_bounds(REPORT)
    def records(path):
        return [json.loads(p.read_text()) for p in (REPORT/path).rglob("*.run.json")]
    matched = records("matched")
    assert len(matched) == 40
    counts = {}
    for row in matched:
        assert row["owners"] == n and row["mode"] == "query"
        key = row["value"], row["revision"]
        counts[key] = counts.get(key,0)+1
    assert len(counts) == 22
    for (shape, revision), observations in counts.items():
        assert observations == (1 if shape.startswith("payload-") else 2)
    diagnostics = records("diagnostics")
    assert len(diagnostics) == 11
    assert sum(x["revision"] == "m40" for x in diagnostics) == 2
    assert sum(x["revision"] == "m41" for x in diagnostics) == 9
    admission = records("admission")
    assert len(admission) == 17 and all(row["owners"] == n for row in admission)
    full = records("out-of-core")
    assert len(full) == 1 and full[0]["revision"] == "m41" and full[0]["value"] == "out-of-core-join"
    full_memory = next((REPORT/"out-of-core").glob("*.memory.json"))
    assert json.loads(full_memory.read_text())["last_sample_disk_read_bytes"] > 24*2**30
    assert len(records("warm/prime")) == 8 and len(records("warm/pairs")) == 16
    assert len(records("overhead")) == 8
    mixed = records("mixed")
    assert len(mixed) in (2,3)
    concurrent_files = list((REPORT/"mixed").glob("concurrent*.ednl"))
    assert any(":commit-during-read? true" in f.read_text() for f in concurrent_files)
    job_admit = REPORT/"job/preparation/segmented-admission"
    lines = job_admit.with_suffix(".ednl").read_text().splitlines()
    assert len(lines) == 22
    total = 0
    for i,line in enumerate(lines[:21],1):
        assert f":group {i}," in line and re.search(rf":revision {i}[,}}]",line)
        total += int(re.search(r":facts (\d+)",line)[1])
    assert total == 277878454
    assert ":facts 277878454" in lines[-1] and ":revision 21" in lines[-1] and ":nonempty-segments 385" in lines[-1]
    validate_memory(job_admit)
    fingerprints = json.loads((REPORT/"build.json").read_text())["sha256"]
    for key,path in {"m40-source-manifest":"m40-source.sha256","m41-source-manifest":"m41-source.sha256",
                     "scale-driver":"tools/scale41.jank","trace-driver":"tools/trace41.jank",
                     "concurrent-driver":"tools/concurrent41.jank"}.items():
        assert digest(REPORT/path) == fingerprints[key]
    for summary_file in sorted(REPORT.rglob("summary.json")):
        directory = summary_file.parent
        if "job" in directory.parts[-1]:
            regenerated = verify_job(directory)
        else:
            regenerated = summarize(directory, output=None, quiet=True)
        assert regenerated == json.loads(summary_file.read_text()), summary_file
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        with tarfile.open(REPORT/"qa/raw-qa.tar.gz") as archive:
            archive.extractall(directory, filter="data")
        shutil.copyfile(REPORT/"qa/verify-qa.py", directory/"verify-qa.py")
        subprocess.run([sys.executable,"-B",str(directory/"verify-qa.py")],check=True)
    print(f"Verified {len(declared)} file hashes, independent fixture counts and query answers, memory samples and regenerated summaries")


if __name__ == "__main__":
    main()
