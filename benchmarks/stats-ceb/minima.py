"""Check the two run orders of minimum-bench and summarize prepared calls."""
import argparse
import csv
from pathlib import Path
from statistics import median


CASES = ("score", "views", "votes", "links")
ENGINES = ("before", "javelin")


def collect(folder):
    rows = []
    for engine in ENGINES:
        for order in (1, 2):
            with (folder / f"{engine}-{order}.csv").open() as stream:
                batch = list(csv.DictReader(stream))
            expected = [(r + 1, CASES[(r + i) % len(CASES)]) for r in range(8)
                        for i in range(len(CASES))]
            if [(int(row["round"]), row["case"]) for row in batch] != expected:
                raise ValueError(f"Incorrect case order for {engine}-{order}")
            rows.extend(dict(engine=engine, order=order, **row) for row in batch)
    return rows


def summarize(rows):
    timings = {}
    for row in rows:
        engine, name = row["engine"], row["case"]
        shape = "sparse-self" if name == "score" else "sparse-pair"
        if engine == "before":
            shape = "masks"
        key = engine, name, int(row["order"]), int(row["round"])
        calls, ns = int(row["queries"]), int(row["elapsed_ns"])
        if key in timings or row["shape"] != shape or calls != 40 or ns <= 0:
            raise ValueError(f"Invalid batch {row}")
        timings[key] = ns / (1000 * calls)
    if len(timings) != len(ENGINES) * len(CASES) * 2 * 8:
        raise ValueError("Expected eight rounds per case in each build and order")
    for name in CASES:
        before, after = (median(timings[engine, name, order, r] for order in (1, 2)
                                for r in range(1, 9)) for engine in ENGINES)
        yield name, round(before, 3), round(after, 3), round(before / after, 4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--collect", action="store_true", help="Combine four native recordings")
    args = parser.parse_args()
    path = args.folder / "rounds.csv"
    if args.collect:
        rows = collect(args.folder)
    else:
        with path.open() as stream:
            rows = list(csv.DictReader(stream))
    summary = list(summarize(rows))
    if args.collect:
        with path.open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    with (args.folder / "summary.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["case", "before_us", "javelin_us", "speedup"])
        writer.writerows(summary)


if __name__ == "__main__":
    main()
