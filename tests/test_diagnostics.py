import unittest

from src.main.coarse_to_fine import CoarseToFineEngine
from src.main.diagnostics import explain_line, trace_v11


class DiagnosticTests(unittest.TestCase):
    def test_trace_replays_v11(self):
        old = ["increment() {", "count++;", "}"]
        new = ["start", "increment() {", "count += 1;", "}"]
        trace = trace_v11(old, new)
        self.assertEqual(trace.mapping, CoarseToFineEngine().diff(old, new)[0])
        self.assertEqual(trace.mapping, {1: 2, 2: 3, 3: 4})

    def test_explanation_separates_ground_truth_from_runtime(self):
        row = explain_line(["removed"], [], 1, expected=-1)
        self.assertEqual(row["failure_class"], "correct_or_unscored")
        self.assertEqual(row["expected"], -1)
        self.assertEqual(row["predicted"], -1)
        self.assertIn("judge_proposals", row)


if __name__ == "__main__":
    unittest.main()
