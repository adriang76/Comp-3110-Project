import tempfile
import unittest
from pathlib import Path

from src.main.comparison import compare_engine, engine_catalog, render_markdown
from src.main.dataset_loader import DatasetPair


class TestComparativeBenchmark(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.old_file = root / "old.txt"
        self.new_file = root / "new.txt"
        self.old_file.write_text("old one\nold two\n", encoding="utf-8")
        self.new_file.write_text("new one\nnew two\n", encoding="utf-8")
        self.pair = DatasetPair(
            "sample",
            root / "sample.xml",
            self.old_file,
            self.new_file,
            ((1, 1), (2, 2)),
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_catalog_contains_all_thirteen_requested_variants(self):
        engines = engine_catalog()
        self.assertEqual(len(engines), 13)
        self.assertEqual(engines[0][0], "Python difflib baseline")
        self.assertEqual(engines[-1][0], "Full ensemble + movement")

    def test_metrics_and_median_runtime_are_aggregated(self):
        class WrongEngine:
            def diff(self, old_lines, new_lines):
                return {1: 2}, [2], [1]

        result = compare_engine("wrong", WrongEngine(), [self.pair], repeats=3)
        self.assertEqual(result.total_mappings, 2)
        self.assertEqual(result.correct_mappings, 0)
        self.assertEqual(result.incorrect_mappings, 1)
        self.assertEqual(result.missing_predictions, 2)
        self.assertEqual(result.accepted_mappings, 1)
        self.assertEqual(result.unresolved_mappings, 1)
        self.assertEqual(result.precision, 0.0)
        self.assertEqual(result.coverage, 0.0)
        self.assertGreaterEqual(result.median_runtime_seconds, 0.0)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.errors[0][1].expected_new_line, 1)
        self.assertEqual(result.errors[0][1].predicted_new_line, 2)

    def test_markdown_report_includes_experimental_metrics_and_errors(self):
        class WrongEngine:
            def diff(self, old_lines, new_lines):
                return {1: 2}, [2], [1]

        result = compare_engine("wrong", WrongEngine(), [self.pair], repeats=1)
        report = render_markdown([result], repeats=1)
        self.assertIn("Median ms", report)
        self.assertIn("Accepted", report)
        self.assertIn("Unresolved old", report)
        self.assertIn("Incorrect mapping details", report)
        self.assertIn("predicted new line 2", report)


if __name__ == "__main__":
    unittest.main()
