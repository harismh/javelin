"""Replay the checked-in native inventories and reject invalid reader transitions."""
import csv
from pathlib import Path
import unittest

from retention import FIELDS, analyze


RESULTS = Path(__file__).parent / "results" / "retention"


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def events(directory):
    return [["pages", row["reader"], row["phase"], *(row[k] for k in FIELDS)]
            for row in read(directory / "samples.csv")]


class RetentionTest(unittest.TestCase):
    def test_recorded_summaries(self):
        for schedule in ("1024", "256"):
            with self.subTest(schedule=schedule):
                directory = RESULTS / schedule
                saved = read(directory / "summary.csv")
                every, hold, after = (int(saved[0][k]) for k in ("every", "hold", "after"))
                _, summaries = analyze(events(directory), every, hold, after)
                self.assertEqual(len(saved), len(summaries))
                for actual, expected in zip(summaries, saved):
                    self.assertEqual({k: str(v) for k, v in actual.items()},
                                     {k: expected[k] for k in actual})

    def test_reject_invalid_samples(self):
        directory = RESULTS / "1024"
        config = read(directory / "summary.csv")[0]
        params = [int(config[k]) for k in ("every", "hold", "after")]
        for phase, field, problem in (
            ("start", "free_pages", "inventory"),
            ("compact", "oldest_reader_txn", "lifetime"),
            ("release", "active_readers", "lifetime"),
            ("release", "data_bytes", "eligibility"),
            ("first-commit", "last_txn", "commit count"),
            ("first-commit", "first_reused_pages", "page reuse"),
        ):
            with self.subTest(phase=phase, field=field):
                bad = events(directory)
                row = next(e for e in bad if e[1:3] == ["held", phase])
                row[3 + FIELDS.index(field)] = "1000000000"
                with self.assertRaisesRegex(ValueError, problem):
                    analyze(bad, *params)


if __name__ == "__main__":
    unittest.main()
