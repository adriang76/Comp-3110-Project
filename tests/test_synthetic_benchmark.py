import unittest

from src.main.synthetic_benchmark import cases, evaluate


class SyntheticBenchmarkTests(unittest.TestCase):
    def test_cases_have_complete_valid_annotations(self):
        for case in cases():
            with self.subTest(case=case.name):
                self.assertEqual(set(case.expected), set(range(1, len(case.old) + 1)))
                self.assertTrue(
                    all(target == -1 or 1 <= target <= len(case.new) for target in case.expected.values())
                )

    def test_v22_improves_on_held_out_transformations(self):
        v11_correct, total, _ = evaluate("v11")
        v22_correct, v22_total, _ = evaluate("v22")
        self.assertEqual(total, v22_total)
        self.assertGreater(v22_correct, v11_correct)


if __name__ == "__main__":
    unittest.main()
