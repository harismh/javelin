"""Check the backlog calculation on a small trace with a delayed writer and reader."""
import unittest
from argparse import Namespace

from coordination import PHASES, breakdown, replay
from mixed import check_mixed, check_refresh, query_times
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

    def test_compactions_are_physical_commits_but_not_user_writes(self):
        self.args.every, self.args.rate = 4, 4
        data = ({"mode": "previous"}, self.writes, self.batches, 0)
        for batch in self.batches:
            if batch["through"] % 4:
                batch.update(refresh="incremental", changed_rows=2, commits=2)
            else:
                batch.update(refresh="full", changed_rows=-1, scanned=3, commits=3)
                batch["start_ns"] += 30_000_000
        events = {"compact": [(4, 901_000_000, 925_000_000, 1),
                              (8, 2_401_000_000, 2_425_000_000, 2)],
                  "read": [(1, 100, 0, 1, 2, 3, 4, 5),
                           (700_000_000, 710_000_000, 2, 2, 1, 5, 4, 3)]}
        stats, windows, boundaries, times = check_mixed(self.args, data, events)
        self.assertEqual(10_000_099, sum(t["total_ns"] for t in times))
        self.assertEqual(8, next(t["total_ns"] for t in times if t["query"] == "current_total"))
        self.assertEqual(10, stats["primary_commit_reads"])
        self.assertEqual(2, stats["full_refreshes"])
        self.assertEqual(8, windows[-1]["served"])
        self.assertEqual(800_000_000, boundaries[0]["lag_ns"])
        self.assertEqual(24_000_000, boundaries[1]["compact_ns"])
        data[0]["mode"] = "mixed"
        with self.assertRaisesRegex(ValueError, "expected refresh"):
            check_mixed(self.args, data, events)
        for batch in self.batches[1::2]:
            batch.update(refresh="incremental", changed_rows=3)
        self.assertEqual(0, check_mixed(self.args, data, events)[0]["full_refreshes"])
        # The fourth write is acknowledged, but its transfer has yet to start.
        events["read"].append((910_000_000, 920_000_000, 4, 1, 2, 3, 4, 5))
        with self.assertRaisesRegex(ValueError, "observation"):
            check_mixed(self.args, data, events)
        events["read"].pop()
        events["read"].append((1_800_000_000, 1_900_000_000, 2, 1, 2, 3, 4, 5))
        with self.assertRaisesRegex(ValueError, "observation"):
            check_mixed(self.args, data, events)
        events["read"].pop()
        events["compact"][0] = (4, 901_000_000, 950_000_000, 1)
        with self.assertRaisesRegex(ValueError, "boundary"):
            check_mixed(self.args, data, events)

    def test_compaction_counts_distinct_entities_after_wraparound(self):
        args = Namespace(rows=7, every=8, batch=2)
        batch = dict(through=8, refresh="incremental", changed_rows=2)
        check_refresh(args, "mixed", batch)  # Rows 7 and 1, plus the term on 1.
        batch["through"] = 24
        with self.assertRaisesRegex(ValueError, "expected refresh"):
            check_refresh(args, "mixed", batch)  # Rows 2 and 3, plus the term on 1.

    def test_reject_missing_or_overlapping_query_times(self):
        for sample in [(0, 5, 0, 2, 2), (0, 5, 0, 1, 1, 1, 1, 2), (0, 5, 0, -1, 1, 1, 1, 1)]:
            with self.assertRaisesRegex(ValueError, "timings"):
                query_times({}, [sample])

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
