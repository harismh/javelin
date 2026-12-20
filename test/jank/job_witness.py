#!/usr/bin/env python3
"""Generate a candidate JOB witness oracle with the Datalevin JVM."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from job import REFERENCE, java_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jvm-root", type=Path, required=True)
    parser.add_argument("--jvm-cp", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error("Use a fresh output path")
    command = java_command(args.jvm_root.resolve(), args.jvm_cp)
    with tempfile.TemporaryDirectory(prefix="job-witness-") as tmp:
        root = Path(tmp)
        subprocess.run([*command, "clojure.main", str(REFERENCE / "witness-jvm.clj"),
                        str(REFERENCE / "witness-fixture.edn"),
                        str(root / "db"), str(root / "miss"), str(output)], check=True)


if __name__ == "__main__":
    main()
