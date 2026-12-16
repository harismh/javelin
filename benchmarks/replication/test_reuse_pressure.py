"""Check paired admissions and native page inventory in saved trials."""
import csv
from pathlib import Path
import unittest

from reuse_pressure import BATCH, EVERY, INVENTORY, STEP, WRITES, collect

RESULTS = Path(__file__).parent / "results" / "reuse-pressure"


def read(name):
    with (RESULTS / name).open(newline="") as source:
        return list(csv.DictReader(source))


def events(summary):
    mib = int(summary["map_mib"])
    crossing = int(summary["crossing_writes"])
    steps = {(int(r["writes"]), r["phase"]): r for r in read("steps.csv")
             if int(r["map_mib"]) == mib}
    inventory = {(int(r["writes"]), r["phase"]): r for r in read("inventory.csv")
                 if int(r["map_mib"]) == mib}

    def step(n, phase):
        row = steps[n, phase]
        return ["step", phase, str(n), row["result"], *(row[k] for k in STEP)]

    def inv(n, phase):
        row = inventory[n, phase]
        return ["inventory", phase, str(n), *(row[k] for k in INVENTORY)]

    for n in range(0, WRITES, BATCH):
        if n < crossing:
            yield step(n, "held")
        else:
            yield inv(n, "before")
            yield step(n, "guard")
            yield step(n, "retry")
            yield inv(n, "after")
        yield step(n, "renewed")
    yield ["verified", str(mib), summary["start_lsn"], str(WRITES), str(EVERY),
           str(BATCH), summary["threshold_bytes"]]


class ReusePressureTest(unittest.TestCase):
    def test_recorded_trials(self):
        summaries = read("summary.csv")
        self.assertEqual([int(r["map_mib"]) for r in summaries], [8, 16, 32])
        for expected in summaries:
            mib = int(expected["map_mib"])
            with self.subTest(mib=mib):
                actual, _, _ = collect(mib, list(events(expected)))
                self.assertEqual({k: str(v) for k, v in actual.items()}, expected)
                self.assertGreater(actual["guarded_refusals"], 1)
                self.assertEqual(actual["guarded_refusals"], actual["successful_retries"])
                self.assertEqual(actual["retries_with_observed_reuse"], actual["successful_retries"])
                self.assertEqual(actual["high_water_growth_pages"], 0)

    def test_reject_invalid_pairs(self):
        summary = read("summary.csv")[0]
        for kind, phase, field, value in (
            ("step", "guard", "remaining_bytes", "0"),
            ("step", "retry", "oldest_txn", "0"),
            ("step", "retry", "result", "full"),
            ("inventory", "before", "eligible_free_pages", "0"),
            ("inventory", "after", "high_water_pages", "9999999"),
            ("inventory", "after", "last_txn", "0"),
        ):
            with self.subTest(kind=kind, phase=phase, field=field):
                trace = list(events(summary))
                row = next(r for r in trace if r[:2] == [kind, phase])
                if field == "result":
                    row[3] = value
                else:
                    fields = STEP if kind == "step" else INVENTORY
                    row[(4 if kind == "step" else 3) + fields.index(field)] = value
                with self.assertRaises(ValueError):
                    collect(int(summary["map_mib"]), trace)

    def test_missing_verification(self):
        summary = read("summary.csv")[0]
        with self.assertRaisesRegex(ValueError, "verification"):
            collect(int(summary["map_mib"]), list(events(summary))[:-1])


if __name__ == "__main__":
    unittest.main()
