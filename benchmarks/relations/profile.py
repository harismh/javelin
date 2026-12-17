#!/usr/bin/env python3
"""Start a macOS stack sample at the first warm invocation of a native case."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("case")
    parser.add_argument("report", type=Path)
    parser.add_argument("seconds", type=int)
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error("sample duration must be at least one second")
    report = args.report.resolve()
    report.parent.mkdir(parents=True, exist_ok=True)
    workload = Path(__file__).resolve().with_name("workload.edn")
    sampler = None
    with TemporaryDirectory(dir=report.parent) as scratch:
        command = [args.binary.resolve(), args.data.resolve(), workload,
                   args.case, "direct", "2", scratch]
        with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as app:
            for line in app.stdout:
                print(line, end="", flush=True)
                if line == "begin,1\n":
                    sampler = subprocess.Popen(
                        ["/usr/bin/sample", str(app.pid), str(args.seconds), "5", "-file", report])
            code = app.wait()
        sampled = sampler.wait() if sampler is not None else 1
        if code or sampled:
            raise SystemExit(code or sampled)


if __name__ == "__main__":
    main()
