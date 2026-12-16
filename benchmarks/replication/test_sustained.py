"""Check the backlog calculation on a small trace with a delayed writer and reader."""
import unittest
from argparse import Namespace

from coordination import PHASES, breakdown, replay
from sustained import measure


class Accounting(unittest.TestCase):
    def setUp(self):
        self.args = Namespace(rows=64, writes=8, batch=2, seconds=2)
        # Four scheduled writes per second. At two seconds the primary has
        # acknowledged six and the replica has published the first four.
        self.writes = [(a * 10**6, b * 10**6) for a, b in [
            (10, 100), (255, 300), (504, 600), (750, 900),
            (1100, 1150), (1250, 1800), (1800, 2050), (2100, 2400)]]
        self.batches = [
            dict(through=2*i, start_ns=a * 10**6, published_ns=b * 10**6, captured=2*i,
                 scanned=2, trim_ns=0, wal_before=123, wal_after=123)
            for i, (a, b) in enumerate([(300, 650), (900, 1700), (1800, 2350), (2400, 3100)], 1)]

    def trace(self, mode="cursor"):
        return measure(self.args, {"mode": mode}, self.writes, self.batches, 0, 4)

    def test_backlog_excludes_unacknowledged_writes_and_includes_drain(self):
        stats, windows = self.trace()
        self.assertEqual([0, 2, 0, 0], [w["pending"] for w in windows])
        self.assertEqual([2, 2, 2, 0], [w["backlog"] for w in windows])
        self.assertEqual(3, stats["peak_backlog"])
        self.assertEqual(2, stats["backlog_at_stop"])
        self.assertEqual(0, stats["growth_per_s"])
        self.assertEqual(700_000_000, stats["drain_ns"])
        self.assertEqual(1_200_000_000, stats["lag_p99_ns"])
        self.assertEqual(8, stats["primary_commit_reads"])

    def test_control_and_historical_scan_count(self):
        for b in self.batches:
            b["scanned"] = -1
        stats, _ = self.trace("scan")
        self.assertEqual(28, stats["primary_commit_reads"])
        self.batches = []
        stats, _ = self.trace("writer")
        self.assertEqual(2, stats["pending_at_stop"])
        self.assertNotIn("lag_p99_ns", stats)
        self.assertNotIn("backlog_at_stop", stats)

    def test_reject_early_write(self):
        self.writes[2] = (499_000_000, 600_000_000)
        with self.assertRaisesRegex(ValueError, "deadline"):
            self.trace()

    def test_reject_rescan(self):
        self.batches[2]["scanned"] = 3
        with self.assertRaisesRegex(ValueError, "scan count"):
            self.trace()

    def test_idle_source_starts_after_writes(self):
        with self.assertRaisesRegex(ValueError, "primary was idle"):
            replay(self.args, {}, self.writes, self.batches)
        for b in self.batches:
            b["start_ns"] += 2_100_000_000
            b["published_ns"] += 2_100_000_000
        stats = replay(self.args, {}, self.writes, self.batches)
        self.assertEqual(2_800_000_000, stats["replay_ns"])
        self.assertEqual(800_000_000, stats["sync_p99_ns"])
        self.assertNotIn("lag_p99_ns", stats)

    def test_phase_accounting(self):
        sample = [2] * len(PHASES) + [1] * len(PHASES)
        result = list(breakdown({}, "batch", [sample, sample], [27, 33]))
        self.assertEqual(60, sum(row["total_ns"] for row in result))
        self.assertEqual(2, result[0]["calls"])
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            list(breakdown({}, "batch", [sample], [1]))
        with self.assertRaisesRegex(ValueError, "Missing"):
            list(breakdown({}, "write", [], [27]))


if __name__ == "__main__":
    unittest.main()
