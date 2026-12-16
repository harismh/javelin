"""Recheck the recorded replica transitions and warning intervals."""
import csv
from pathlib import Path
import unittest

from pressure import FIELDS, MODES, collect

RESULTS = Path(__file__).parent / "results" / "pressure"


def read(file):
    with (RESULTS / file).open(newline="") as source:
        return list(csv.DictReader(source))


def events(summary):
    samples = read("attempts.csv")
    for mode in MODES:
        for row in samples:
            if row["map_mib"] == summary["map_mib"] and row["mode"] == mode:
                yield ["attempt", mode, row["writes"], row["result"], *(row[k] for k in FIELDS)]
        yield ["finished", mode, summary[f"{mode}_resume"], summary[f"{mode}_final_bytes"], summary["final_lsn"]]
    yield ["verified", summary["map_mib"], summary["start_lsn"], summary["final_writes"], "1024", "32", "512"]


class PressureTest(unittest.TestCase):
    def test_summaries(self):
        saved = read("summary.csv")
        self.assertEqual([int(s["map_mib"]) for s in saved], [8, 16, 32])
        for expected in saved:
            mib = int(expected["map_mib"])
            with self.subTest(mib=mib):
                actual, _ = collect(mib, list(events(expected)))
                self.assertEqual({k: str(v) for k, v in actual.items()}, expected)

    def test_reject_broken_transitions(self):
        first = read("summary.csv")[0]
        for result, key, value in (("ok", "oldest_revision", "0"),
                                   ("full", "durable_lsn", "0"),
                                   ("paused", "served_lsn", "0"),
                                   ("paused", "readers", "2"),
                                   ("paused", "remaining_bytes", "0")):
            with self.subTest(result=result, key=key):
                trace = list(events(first))
                row = next(r for r in reversed(trace) if r[0] == "attempt" and r[3] == result)
                row[4 + FIELDS.index(key)] = value
                with self.assertRaises(ValueError):
                    collect(8, trace)

    def test_missing_trailer(self):
        with self.assertRaisesRegex(ValueError, "verification"):
            collect(8, list(events(read("summary.csv")[0]))[:-1])


if __name__ == "__main__":
    unittest.main()
