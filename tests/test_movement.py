import unittest

from src.main.ensemble import EnsembleDiffEngine
from src.main.movement import detect_moved_lines


class TestMovementDetection(unittest.TestCase):
    def test_recovers_reordered_unique_lines_without_a_seed_mapping(self):
        mapping = detect_moved_lines(
            ["A", "B", "C", "D"],
            ["C", "D", "A", "B"],
            {},
        )
        self.assertEqual(mapping, {1: 3, 2: 4, 3: 1, 4: 2})

    def test_recovers_moved_block_around_existing_matches(self):
        mapping = detect_moved_lines(
            ["A", "B", "C", "D"],
            ["C", "D", "A", "B"],
            {1: 3, 2: 4},
        )
        self.assertEqual(mapping, {1: 3, 2: 4, 3: 1, 4: 2})

    def test_duplicate_lines_use_neighbor_context(self):
        old = ["a", "dup", "b", "c", "dup", "d"]
        new = ["c", "dup", "d", "a", "dup", "b"]
        mapping = detect_moved_lines(old, new, {})
        self.assertEqual(mapping.get(2), 5)
        self.assertEqual(mapping.get(5), 2)
        self.assertEqual(len(mapping), len(set(mapping.values())))

    def test_ambiguous_duplicates_remain_unresolved(self):
        self.assertEqual(detect_moved_lines(["dup", "dup"], ["dup", "dup"], {}), {})

    def test_does_not_match_blank_lines_as_moved_unique_lines(self):
        self.assertEqual(detect_moved_lines(["", "a"], ["a", ""], {}), {2: 1})

    def test_rejects_non_one_to_one_seed(self):
        with self.assertRaises(ValueError):
            detect_moved_lines(["a", "b"], ["x"], {1: 1, 2: 1})

    def test_can_enable_movement_as_shared_ensemble_postprocessing(self):
        from src.main.movement import detect_moved_lines

        engine = EnsembleDiffEngine(movement_detector=detect_moved_lines)
        mapping, unmatched_old, unmatched_new = engine.diff(
            ["alpha", "beta", "gamma", "delta"],
            ["gamma", "delta", "alpha", "beta"],
        )
        self.assertEqual(mapping, {1: 3, 2: 4, 3: 1, 4: 2})
        self.assertEqual(unmatched_old, [])
        self.assertEqual(unmatched_new, [])


if __name__ == "__main__":
    unittest.main()
