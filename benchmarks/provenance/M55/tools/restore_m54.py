#!/usr/bin/env python3
"""Reconstruct the frozen M54 source from the final M55 snapshot."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess

TOOLS = Path(__file__).resolve().parent
M54_MANIFEST = TOOLS.parents[1] / "M54/evidence/source.sha256"

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path, help="Final M55 src directory")
p.add_argument("output", type=Path, help="Fresh destination src directory")
a = p.parse_args()
shutil.copytree(a.source, a.output)
subprocess.run(["patch", "-s", "-p1", "-i", str(TOOLS / "restore-m54.patch")],
               cwd=a.output, check=True)
expected = {}
for line in M54_MANIFEST.read_text().splitlines():
    digest, relative = line.split(maxsplit=1)
    expected[relative] = digest
actual = {str(f.relative_to(a.output)): hashlib.sha256(f.read_bytes()).hexdigest()
          for f in a.output.rglob("*.jank")}
assert expected == actual, "Reconstructed source differs from the scored M54 source manifest"
print("Verified", len(actual), "M54 source files")
