import unittest

from src.main.features import (
    FEATURE_NAMES,
    CandidateFeatureExtractor,
    extract_candidate_features,
)


class TestCandidateFeatures(unittest.TestCase):
    def setUp(self):
        self.old = ["int total = a + b;", "return total;", "int total = a + b;"]
        self.new = ["// inserted", "int result = a + b;", "return result;", "int total = a + b;"]
        self.predictions = {
            "Myers-Line": {1: 2, 2: 3, 3: 4},
            "Minimal-Line": {1: 2, 2: 3},
            "Patience-Line": {1: 4, 3: 2},
            "Histogram-Line": {},
            "Myers-Token": {1: 2, 2: 3, 3: 4},
            "Minimal-Token": {1: 2},
            "Patience-Token": {1: 2, 2: 3},
            "Histogram-Token": {1: 4, 3: 2},
        }

    def test_feature_order_is_stable_and_all_features_are_numeric(self):
        features = extract_candidate_features(self.old, self.new, self.predictions, 1, 2)
        self.assertEqual(tuple(features), FEATURE_NAMES)
        self.assertEqual(len(features), 20)
        self.assertTrue(all(isinstance(value, float) for value in features.values()))

    def test_candidate_exact_match_and_similarity_features(self):
        features = extract_candidate_features(self.old, self.new, self.predictions, 1, 4)
        self.assertEqual(features["candidate_exact_match"], 1.0)
        self.assertEqual(features["character_similarity"], 1.0)
        self.assertEqual(features["token_similarity"], 1.0)
        self.assertEqual(features["token_overlap"], 1.0)

    def test_features_use_per_line_judge_agreement_and_abstentions(self):
        features = extract_candidate_features(self.old, self.new, self.predictions, 1, 2)
        self.assertEqual(features["candidate_agreement_ratio"], 5 / 8)
        self.assertEqual(features["distinct_candidate_ratio"], 2 / 8)
        self.assertEqual(features["abstaining_judge_ratio"], 1 / 8)
        self.assertEqual(features["line_judge_agreement_ratio"], 2 / 4)
        self.assertEqual(features["token_judge_agreement_ratio"], 3 / 4)

    def test_context_and_neighbor_features_use_only_observable_predictions(self):
        features = extract_candidate_features(self.old, self.new, self.predictions, 2, 3)
        self.assertGreater(features["previous_context_similarity"], 0)
        self.assertGreater(features["next_context_similarity"], 0)
        self.assertGreater(features["neighbor_agreement_ratio"], 0)

    def test_repeated_calculations_are_cached(self):
        extractor = CandidateFeatureExtractor(self.old, self.new, self.predictions)
        extractor.extract(1, 2)
        cache_size = len(extractor._char_similarity_cache)
        extractor.extract(1, 2)
        self.assertEqual(len(extractor._char_similarity_cache), cache_size)

    def test_training_batch_and_inference_vectors_share_feature_order(self):
        extractor = CandidateFeatureExtractor(self.old, self.new, self.predictions)
        training_shape = extractor.extract_all()["Myers-Line"][1]
        inference_shape = extractor.extract(1, self.predictions["Myers-Line"][1])
        self.assertEqual(list(training_shape), list(inference_shape))
        self.assertEqual(extractor.vector(1, 2), [inference_shape[name] for name in FEATURE_NAMES])

    def test_empty_and_punctuation_lines_are_handled(self):
        features = extract_candidate_features([""], ["!!!"], {}, 1, 1)
        self.assertEqual(features["old_is_empty"], 1.0)
        self.assertEqual(features["old_punctuation_ratio"], 0.0)
        self.assertEqual(features["token_similarity"], 0.0)
        punct = extract_candidate_features(["!!!"], ["!!!"], {}, 1, 1)
        self.assertEqual(punct["candidate_exact_match"], 1.0)
        self.assertEqual(punct["old_punctuation_ratio"], 1.0)

    def test_invalid_line_numbers_are_rejected(self):
        with self.assertRaises(ValueError):
            extract_candidate_features(self.old, self.new, self.predictions, 0, 1)
        with self.assertRaises(ValueError):
            extract_candidate_features(self.old, self.new, self.predictions, 1, 5)


if __name__ == "__main__":
    unittest.main()
