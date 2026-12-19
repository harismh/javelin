#!/usr/bin/env python3
"""Verify all normalized M42 evidence offline, without modifying the archive."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
sys.dont_write_bytecode=True

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M41/tools"))
sys.path.insert(0,str(HERE.parents[1]/"M40/tools"))
from verify_bounds import verify as bounds
from scale import summarize as admission_summary
from sample import validate_memory
from query42 import summarize as query_summary
from point42 import summarize as point_summary
from mixed42 import summarize as mixed_summary
from duck42 import summarize as duck_summary
from job42 import summarize as job_summary
from ablation42 import summarize as ablation_summary
from slice42 import summary as slice_summary

N=152000000
OLD_STORE_SHA="bcd661512142cd439c67f9d6a671de6f8658b4df3b72993e1a7407bc9496013f"
R=Path(sys.argv[1]).resolve() if len(sys.argv)==2 else HERE.parent


def digest(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()


def records(relative):
    return [json.loads(p.read_text()) for p in (R/relative).rglob("*.run.json")]


def summary(path,func):
    actual=func(path,quiet=True) if func in (query_summary,admission_summary,point_summary,mixed_summary,duck_summary,ablation_summary,slice_summary) else func(path)
    assert actual==json.loads((path/"summary.json").read_text()),path


def main():
    checksum=R/"SHA256SUMS"
    declared={}
    for row in checksum.read_text().splitlines():
        sha,name=row.split("  ",1)
        assert name not in declared and digest(R/name)==sha,name
        declared[name]=sha
    actual={str(p.relative_to(R)) for p in R.rglob("*") if p.is_file()
            and p!=checksum and "__pycache__" not in p.parts}
    assert actual==set(declared),actual^set(declared)
    old=json.loads((R.parent/"M41/input-manifest.json").read_text())
    new=json.loads((R/"input-manifest.json").read_text())
    assert len(old)==len(new)==15
    for a,b in zip(old,new):
        for key in ("group","facts","segments","attributes","values_bytes","bitmap_bytes","pool_bytes"):
            assert a[key]==b[key]
        assert len(a["files"])==len(b["files"])
        for x,y in zip(a["files"],b["files"]):
            assert (x["file"],x["bytes"],x["sha256"])==(y["file"],y["bytes"],y["sha256"])
    storage=json.loads((R/"storage.json").read_text())
    assert storage["file_bytes"]==91372257280
    assert storage["sha256_before_read_suite"]==storage["sha256_after_read_suite"]==storage["sha256_after_all_controls"]==OLD_STORE_SHA
    bounds(R)
    assert len(records("admission"))==18
    summary(R/"admission",admission_summary)
    assert len(records("diagnostics/readahead"))==2
    assert {x["revision"] for x in records("diagnostics/readahead")}=={"nordahead","default"}
    assert all(x["store_revision"]==11 for x in records("diagnostics/readahead"))
    for p in (R/"diagnostics/readahead").glob("*.memory.json"):
        assert json.loads(p.read_text())["last_sample_disk_read_bytes"]>24*2**30
    summary(R/"diagnostics/readahead",query_summary)
    assert len(records("diagnostics/pilot"))==1 and records("diagnostics/pilot")[0]["store_revision"]==11
    summary(R/"diagnostics/pilot",query_summary)
    combined=records("combined")
    assert len(combined)==2 and {x["revision"] for x in combined}=={"m41","m42"}
    assert all(x["shape"]=="out-of-core-join" and x["store_revision"]==15 for x in combined)
    for p in (R/"combined").glob("*.memory.json"):
        assert json.loads(p.read_text())["last_sample_disk_read_bytes"]>24*2**30
    for path,n in (("combined",2),("scans",4),("wide-range",2),("matched",36),
                   ("diagnostics/final-access",10)):
        assert len(records(path))==n,(path,len(records(path)))
        summary(R/path,query_summary)
    policy=json.loads((R/"warm-policy.json").read_text())
    glob_reads={p.name:json.loads(p.read_text())["last_sample_disk_read_bytes"]
                for p in sorted((R/"matched").glob("string-broad-*.memory.json"))}
    assert policy["primary_glob_disk_bytes"]==glob_reads and len(glob_reads)==4
    skip=all(n>2**30 for n in glob_reads.values())
    assert policy["skip_glob_primes"]==skip
    primes,pairs=records("warm/prime"),records("warm/pairs")
    assert len(primes)==(16 if skip else 18) and len(pairs)==(32 if skip else 36)
    assert all(row["shape"]!="string-broad" for row in primes+pairs) if skip else True
    summary(R/"warm/prime",query_summary)
    summary(R/"warm/pairs",query_summary)
    if (R/"diagnostics/ablation").exists():
        summary(R/"diagnostics/ablation",ablation_summary)
    if (R/"diagnostics/slice").exists():
        summary(R/"diagnostics/slice",slice_summary)
    assert len(records("points"))==4
    summary(R/"points",point_summary)
    summary(R/"mixed",mixed_summary)
    for name in ("job-private","job-segmented"):
        summary(R/"job"/name,job_summary)
    prep=R/"job/preparation/segmented-admission"
    validate_memory(prep)
    lines=prep.with_suffix(".ednl").read_text().splitlines()
    assert len(lines)==22 and ":facts 277878454" in lines[-1] and ":nonempty-segments 385" in lines[-1]
    total=0
    for i,line in enumerate(lines[:21],1):
        assert f":group {i}," in line and re.search(rf":revision {i}[,}}]",line)
        total+=int(re.search(r":facts (\d+)",line)[1])
    assert total==277878454
    for encoding in ("auto","uncompressed"):
        base=R/"duckdb"/encoding
        assert len(records(f"duckdb/{encoding}/load"))==4
        summary(base/"load",duck_summary)
        count=13 if encoding=="auto" else 6
        assert len(records(f"duckdb/{encoding}/threads-1"))==count
        assert len(records(f"duckdb/{encoding}/threads-14"))==6
        summary(base/"threads-1",duck_summary)
        summary(base/"threads-14",duck_summary)
        database=json.loads((base/"load/database.json").read_text())
        assert database["unchanged_size_and_mtime_after_readonly_queries"]
        if encoding=="uncompressed":
            assert database["file_bytes"]>24*2**30
    fingerprints=json.loads((R/"build.json").read_text())["sha256"]
    for key,path in {"m41-source-manifest":"m41-source.sha256","m42-source-manifest":"m42-source.sha256",
                     "pilot-source-manifest":"diagnostics/pilot/source.sha256","readahead-driver":"tools/readahead42.jank",
                     "point-driver":"tools/point42.jank","wide-driver":"tools/wide42.jank","access-driver":"tools/access_trace42.jank",
                     "ablation-driver":"tools/ablation42.jank","slice-driver":"tools/slice42.jank"}.items():
        assert digest(R/path)==fingerprints[key]
    with tempfile.TemporaryDirectory() as temp:
        d=Path(temp)
        with tarfile.open(R/"qa/raw-qa.tar.gz") as archive: archive.extractall(d,filter="data")
        shutil.copyfile(R/"qa/verify-qa.py",d/"verify-qa.py")
        subprocess.run([sys.executable,"-B",str(d/"verify-qa.py")],check=True)
    print(f"Verified {len(declared)} file hashes, identical M41 input and stored bytes, each matched result, QA and sampled counters")

if __name__=="__main__":
    main()
