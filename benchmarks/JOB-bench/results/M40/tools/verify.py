#!/usr/bin/env python3
"""Verify artifact hashes, then regenerate summaries in a throwaway copy."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import sys
import tempfile

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
OLD=HERE.parents[1]/"M39"/"tools"
import matched
import phases
sys.path.append(str(OLD))
import focus
import scale


def verify_hashes(report):
    manifest=report/"SHA256SUMS"
    lines=manifest.read_text().splitlines()
    listed=set()
    for line in lines:
        expected,name=line.split("  ",1)
        p=report/name
        assert p.is_file() and sha256(p.read_bytes()).hexdigest()==expected, name
        assert name not in listed
        listed.add(name)
    actual={str(p.relative_to(report)) for p in report.rglob("*") if p.is_file() and p!=manifest}
    assert listed==actual,(listed-actual,actual-listed)
    print(f"Verified {len(listed)} artifact SHA-256 values.")


def verify(report):
    verify_hashes(report)
    with tempfile.TemporaryDirectory(prefix="m40-verify-") as tmp:
        copy=Path(tmp)/"report"
        shutil.copytree(report,copy)
        generated=[]
        for path in ("balanced","fixed-layout","diagnostics/pilot-rounds"):
            matched.summarize(copy/path)
            generated.extend((f"{path}/summary.json",f"{path}/per-query.csv"))
        for name in ("m39-focus","m40-focus","pilot-focus-a","pilot-focus-b"):
            path=copy/"diagnostics"/name
            focus.summarize(path/"focus.ednl",path/"per-query.csv")
            generated.append(f"diagnostics/{name}/per-query.csv")
        for name in ("m39-phases","pilot-a-phases","m39-final-phases","m40-final-phases"):
            path=copy/"diagnostics"/name
            phases.summarize(path/"trace.ednl",path/"per-query.csv")
            generated.append(f"diagnostics/{name}/per-query.csv")
        scale.verify(copy/"diagnostics/medium",10003)
        for name in generated:
            assert (report/name).read_bytes()==(copy/name).read_bytes(), name
        print(f"Recomputed and compared {len(generated)} summaries.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path,nargs="?",default=HERE.parent)
    verify(parser.parse_args().report)
