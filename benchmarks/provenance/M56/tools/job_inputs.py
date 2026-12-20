#!/usr/bin/env python3
"""Extract unchanged JOB forms and the independent full JVM oracle."""
import argparse
import hashlib
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[4]
CAPTURE = ROOT / "benchmarks/JOB-bench/results/2026-12-07-job-range-scans/captures.tar.gz"
FILES = {
    "queries.edn": ("replay/replayed-queries.edn", "4ea20542c371b529017b865dcc6603829cae259c51e074d3a810b3a30b3f24b1"),
    "jvm-answers.edn": ("replay/replayed-jvm.edn", "effe526eb16cd33e9d5d48aec23e8b86a7428aecf827ea008192acebce88cc05"),
    "rows.ednl": ("replay/heldout/orders/reverse-b4480dfc-1/rows.ednl", "52234ef3fcfc2d2429cef89fe1b06ba8a2264adc6dfc5ee7ae22c534b73cf2cb"),
}

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("output", type=Path)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
with tarfile.open(CAPTURE) as archive:
    for name, (entry, expected) in FILES.items():
        value = archive.extractfile(entry).read()
        assert hashlib.sha256(value).hexdigest() == expected
        (a.output / name).write_bytes(value)
        print(name, expected)
