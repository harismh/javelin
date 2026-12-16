"""Check attribution and the time intervals used by the graph benchmark."""
import unittest

import rebuild


class RebuildTest(unittest.TestCase):
    sample = """verified,isolated,257,100,10,88,2,12,34,0
probe,5,6
probe,50,57
probe,95,110
verified,contended,257,100,11,86,3,22,50,3
REBUILD-OK
"""

    def parse(self, text):
        return rebuild.parse(text, "deferred", 1024, 1, ("isolated", "contended"))

    def test_competing_write_extends_beyond_publication(self):
        (isolated, other), trace = self.parse(self.sample)
        self.assertEqual(isolated["total_wal_bytes"], 34)
        self.assertIsNone(other["total_wal_bytes"])
        self.assertEqual(other["probes"], 3)
        self.assertEqual(other["completed_during"], 2)
        self.assertEqual(other["slowest_probe_ns"], 15)
        self.assertEqual(trace[-1]["latency_ns"], 15)

    def test_reject_incomplete_or_overlapping_samples(self):
        for text in [self.sample.replace("REBUILD-OK", "#error"),
                     self.sample.replace(",50,57", ",4,57"),
                     self.sample.replace(",100,10", ",110,10"),
                     self.sample.replace(",22,50,3", ",22,50,2"),
                     self.sample.replace(",12,34", ",12,12")]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.parse(text)

    def test_separate_default_and_deferred_results(self):
        pair, _ = self.parse(self.sample)
        regular = """probe,5,150
verified,contended,257,120,120,0,0,20,32,1
verified,isolated,257,124,124,0,0,20,20,0
REBUILD-OK
"""
        default, _ = rebuild.parse(regular, "default", 1024, 2, ("contended", "isolated"))
        self.assertIsNone(default[0]["publish_ns"])
        self.assertEqual(default[0]["completed_during"], 0)
        another = dict(pair[1], trial=2, slowest_probe_ns=25)
        summaries = list(rebuild.summarize([*pair, *default, another]))
        self.assertEqual(len(summaries), 4)
        self.assertEqual(summaries[1]["slowest_probe_ns"], 20)
