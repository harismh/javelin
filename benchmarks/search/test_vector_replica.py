"""Receipt accounting treats repair-only and rollover batches separately."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from vector_maintenance import summarize as phase_summary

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

    def test_reject_incomplete_run(self):
        no_endpoint = self.trace().split("verified,")[0]
        with self.assertRaisesRegex(ValueError, "Incomplete replica trace"):
            summarize(no_endpoint, 32, 2, 1)

    def test_bad_labels_cannot_create_output(self):
        script = Path(__file__).with_name("vector_replica.py")
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "results"
            for labels in (("m14", "../overwrite"), ("m14", "M14")):
                result = subprocess.run(
                    ["python3", script, "a", "b", output, "--labels", *labels],
                    capture_output=True, text=True
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("filename-safe labels", result.stderr)
                self.assertFalse(output.exists())

    def test_diagnostic_counts_edits_and_rejects_partial_output(self):
        complete = ("write,100,200,overload\n"
                    "repair-input,10,24,3\n"
                    "phase-time,10,graph,20,2000020,1000000,25\n"
                    "verified,1024,33,100,4000,2000,10,20\n")
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "probe.log"
            path.write_text(complete)
            [graph] = phase_summary(path)
            self.assertEqual(graph["median_edits"], 25)
            self.assertEqual(graph["wall_p50_ms"], 2)
            self.assertEqual(graph["cpu_per_edit_p50_ms"], 0.04)
            self.assertEqual(graph["refusal_starts_in_phase"], 1)
            for invalid in (complete.split("verified,")[0], complete.replace("phase-time,10", "phase-time,11")):
                path.write_text(invalid)
                with self.assertRaisesRegex(ValueError, "Incomplete maintenance trace"):
                    phase_summary(path)


if __name__ == "__main__":
    unittest.main()
