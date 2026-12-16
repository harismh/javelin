"""Guard the benchmark against failed children and misleading aggregates."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import benchmark


class ReopenTests(unittest.TestCase):
    def child(self, script, action="open", mode="rebuild"):
        with TemporaryDirectory() as root, patch.object(benchmark, "footprint", return_value=1234):
            path = Path(root) / "probe.py"
            path.write_text(script)
            return benchmark.run(SimpleNamespace(binary=sys.executable), mode, path, action, "text", 100)

    def test_barrier_precedes_probe(self):
        result = self.child("""import sys
print("opened", flush=True)
assert sys.stdin.read(1) == "!"
print("verified,10,20,0")
""")
        self.assertEqual(result, (10, 20, 30, 1234, None))

    def test_zero_exit_with_jank_error_is_invalid(self):
        with self.assertRaises(RuntimeError):
            self.child('print("verified,100,0,0,20"); print("#error during close")', "prepare")

    def test_missing_footprint_barrier_is_invalid(self):
        with self.assertRaises(RuntimeError):
            self.child('print("verified,10,20,0")')

    def test_saved_mode_requires_encoded_bytes(self):
        with self.assertRaises(RuntimeError):
            self.child('print("verified,100,10,0,20")', "prepare", "saved")

    def test_median_of_paired_observations(self):
        results = []
        for n, elapsed, probe in [(100, 1, 10), (100, 10, 1), (100, 5, 5), (200, 0, 1)]:
            row = dict.fromkeys(benchmark.FIELDS)
            row.update(workload="text", rows=n, mode="rebuild",
                       open_ns=elapsed, probe_ns=probe, open_and_probe_ns=elapsed + probe)
            results.append(row)
        first, second = benchmark.medians(results)
        self.assertEqual(first["open_and_probe_ns"], 11)
        self.assertEqual(first["trials"], 3)
        self.assertIsNone(first["vector_batch_ns"])
        self.assertEqual(second["open_and_probe_ns"], 1)
