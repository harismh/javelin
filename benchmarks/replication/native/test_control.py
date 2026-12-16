"""Exercise timing bounds without a live storage workload."""
import unittest

from control import overlap_pairs


class SyncOverlap(unittest.TestCase):
    def test_only_counts_time_inside_both_syncs_for_every_placement(self):
        # Commit [100,200] includes 10 of flush, 60 of fsync, 20 of meta
        # and 10 of unlocated work. Only [120,170] is certainly in fsync.
        native = [dict(start_ns=100, total_wall_ns=100, flush_wall_ns=10,
                       fsync_wall_ns=60, meta_wall_ns=20)]
        sentinel = [dict(write_start_ns=a, write_end_ns=b, sync_end_ns=c)
                    for a, b, c in [(100, 111, 118), (121, 130, 145), (150, 160, 179)]]
        pairs = list(overlap_pairs(native, sentinel))
        self.assertEqual([(15, 170, 180), (10, 170, 180)],
                         [(overlap, lo, hi) for overlap, _, _, lo, hi in pairs])

    def test_short_sync_can_have_no_guaranteed_overlap(self):
        native = [dict(start_ns=100, total_wall_ns=100, flush_wall_ns=10,
                       fsync_wall_ns=5, meta_wall_ns=20)]
        sentinel = [dict(write_end_ns=112, sync_end_ns=135)]
        self.assertEqual([], list(overlap_pairs(native, sentinel)))


if __name__ == "__main__":
    unittest.main()
