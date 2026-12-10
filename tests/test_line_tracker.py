import unittest
from pathlib import Path

from src.main.line_tracker import score_dataset, track_lines
from src.main.normalize import normalize_line


ROOT = Path(__file__).resolve().parents[1]


class TestLineTracker(unittest.TestCase):

    def test_case_and_whitespace_runs_still_match(self):
        mapping = track_lines(["  Return  A  -  B;  "], ["return a - b;"])
        self.assertEqual(mapping, {1: 1})

    def test_inserting_spaces_around_an_operator_is_a_different_line(self):
        self.assertEqual(track_lines(["return a-b"], ["return a - b"]), {})

    def test_string_literal_case_is_preserved(self):
        old = ['print("Hello")']
        new = ['print("hello")']
        self.assertNotEqual(normalize_line(old[0]), normalize_line(new[0]))
        self.assertEqual(track_lines(old, new), {})

    def test_insertion_and_deletion(self):
        old = ["alpha", "removed", "omega"]
        new = ["alpha", "added", "omega"]
        mapping = track_lines(old, new)
        self.assertEqual(mapping, {1: 1, 3: 3})
        self.assertNotIn(2, mapping)

    def test_blank_lines_are_not_anchors(self):
        mapping = track_lines(["keep", "   ", "tail"], ["keep", "", "tail"])
        self.assertEqual(mapping, {1: 1, 3: 3})

    def test_moved_calculator_methods_follow_identical_lines(self):
        old = (ROOT / "dataset/original/calculator_v1.java").read_text(encoding="utf-8").splitlines()
        new = (ROOT / "dataset/modified/calculator_v2.java").read_text(encoding="utf-8").splitlines()
        mapping = track_lines(old, new)
        self.assertEqual(mapping[2], 5)
        self.assertEqual(mapping[3], 6)
        self.assertEqual(mapping[8], 2)
        self.assertEqual(mapping[9], 3)
        self.assertNotIn(12, mapping)

    def test_swapped_return_lines_follow_content(self):
        old = (ROOT / "dataset/original/mincostclimbingstairs_v1.cpp").read_text(encoding="utf-8").splitlines()
        new = (ROOT / "dataset/modified/mincostclimbingstairs_v2.cpp").read_text(encoding="utf-8").splitlines()
        mapping = track_lines(old, new)
        self.assertEqual(mapping[16], 15)
        self.assertEqual(mapping[19], 12)

    def test_duplicate_lines_stay_one_to_one(self):
        old = ["a", "b", "a", "c"]
        new = ["c", "a", "b", "a"]
        mapping = track_lines(old, new)
        self.assertEqual(len(mapping.values()), len(set(mapping.values())))
        self.assertEqual(mapping[2], 3)
        self.assertEqual(mapping[4], 1)
        self.assertEqual({mapping[1], mapping[3]}, {2, 4})

    def test_dataset_score_matches_the_checked_in_mappings(self):
        report = score_dataset(ROOT / "dataset/mappings")
        self.assertEqual(len(report.files), 5)
        accounted = sum(item.correct + item.wrong + item.missing for item in report.files)
        self.assertEqual(accounted, report.positive)
        # 77 XML rows: 72 correspondences and 5 deletions. Same-text misses are
        # duplicate braces or else-blocks, not distinct statements.
        self.assertEqual(report.positive, 72)
        self.assertEqual(report.correct, 50)
        self.assertEqual(report.same_text, 58)
        self.assertEqual(report.same_text_correct, 50)
        self.assertEqual(report.changed_text, 14)
        self.assertEqual(report.deletions, 5)
        self.assertEqual(report.deletions_correct, 3)


class TestDatasetExpectations(unittest.TestCase):

    def test_changed_text_is_not_forced_into_a_match(self):
        report = score_dataset(ROOT / "dataset/mappings")
        self.assertGreater(report.changed_text, 0)
        self.assertEqual(report.changed_text_correct, 0)


if __name__ == "__main__":
    unittest.main()
