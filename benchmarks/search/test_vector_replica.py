"""Receipt accounting treats repair-only and rollover batches separately."""
import unittest

from vector_replica import summarize


class ReplicaTraceTest(unittest.TestCase):
    def trace(self):
        return "\n".join([
            "write,0,100,ok", "write,500000000,500000100,ok",
            "repair,200,900,published,patch",
            "watermark,300,9,9,9", "watermark,1000000000,13,12,12",
            "sync,live,1,200,9,10,10,incremental,80",
            "sync,live,800,500001000,10,12,12,incremental,600",
            "sync,drain,1000000001,1000005000,12,13,13,full,1000",
            "generation,11,patch", "generation,13,rollover",
            "live,40", "pinned,30", "peak,2", "drain,1,published,base,100,4000",
            *["recall,10"] * 16, "verified,32,9,13,4096,3072,1024,256",
        ])

    def test_physical_lsn_and_refresh_classes(self):
        stats, samples = summarize(self.trace(), 32, 2, 1)
        self.assertEqual([sample[1] - sample[2] for sample in samples], [0, 1])
        self.assertEqual(stats["patch_incremental"], 1)
        self.assertEqual(stats["rollover_full"], 1)
        self.assertEqual(stats["rows_incremental"], 1)
        self.assertEqual(stats["patch_full"], 0)
        self.assertEqual(stats["served_write_lag_p99_ms"], 0.0009)

    def test_discontinuous_serve_trace(self):
        with self.assertRaises(AssertionError):
            summarize(self.trace().replace("800,500001000,10,12", "800,500001000,11,12"), 32, 2, 1)


if __name__ == "__main__":
    unittest.main()
