import unittest
from collections import Counter

from src.main.experimental import (
    V12DuplicateEngine,
    V13RenamedBlockEngine,
    V14SimilarityEngine,
    V15StrongCandidateEngine,
    V16DeletionGateEngine,
    V17ConsistentDeletionGateEngine,
    V18BoundedIterationEngine,
    V19PluralityEngine,
    V20ApproximateConsolidationEngine,
    V21ConflictAwareExactEngine,
    V22SubsequenceConsolidationEngine,
)
from src.main.matching.blocks import (
    recover_bounded_approximate_consolidations,
    recover_renamed_blocks,
    recover_subsequence_consolidations,
)
from src.main.matching.similarity import (
    recover_clear_similarity_winners,
    recover_clear_vote_pluralities,
    recover_strong_single_candidates,
)


class DuplicateExperimentTests(unittest.TestCase):
    def test_majority_defers_repeated_text(self):
        engine = V12DuplicateEngine()
        old = ["header", "}", "other", "}"]
        new = ["header", "}", "moved", "}"]
        votes = {line: Counter() for line in range(1, len(old) + 1)}
        votes[2][4] = 8
        self.assertEqual(engine.recover_majority(old, new, {}, set(votes), votes), {})

    def test_majority_keeps_unique_text(self):
        engine = V12DuplicateEngine()
        votes = {1: Counter({2: 8})}
        self.assertEqual(engine.recover_majority(["unique"], ["new", "unique"], {}, {1}, votes), {1: 2})


class RenamedBlockExperimentTests(unittest.TestCase):
    def test_three_vote_block_needs_repeated_consistent_rename(self):
        old = ["int ptr1 = alloc();", "copy(ptr1, data);", "use(ptr1);"]
        new = ["start", "int ptr = alloc();", "copy(ptr, data);", "use(ptr);"]
        votes = {line: Counter({line + 1: 3}) for line in range(1, 4)}
        self.assertEqual(
            recover_renamed_blocks(old, new, {}, set(votes), votes),
            {1: 2, 2: 3, 3: 4},
        )

    def test_isolated_or_inconsistent_renames_are_rejected(self):
        old = ["use(first);", "use(first);", "use(first);"]
        new = ["use(one);", "use(two);", "use(three);"]
        votes = {line: Counter({line: 3}) for line in range(1, 4)}
        self.assertEqual(recover_renamed_blocks(old, new, {}, set(votes), votes), {})
        self.assertEqual(
            recover_renamed_blocks(old[:2], new[:2], {}, {1, 2}, {1: votes[1], 2: votes[2]}),
            {},
        )

    def test_engine_keeps_v11_as_base(self):
        self.assertIsInstance(V13RenamedBlockEngine(), V13RenamedBlockEngine)


class SimilarityExperimentTests(unittest.TestCase):
    def test_both_metrics_can_override_correlated_vote_count(self):
        old = ["alpha beta gamma delta epsilon"]
        new = ["alpha beta gamma delta zeta", "alpha beta omega theta"]
        votes = {1: Counter({2: 3, 1: 1})}
        self.assertEqual(recover_clear_similarity_winners(old, new, {}, {1}, votes), {1: 1})

    def test_one_metric_disagreement_abstains(self):
        old = ["alpha beta"]
        new = ["alpha zeta", "alpha beta extra"]
        votes = {1: Counter({1: 3, 2: 1})}
        self.assertEqual(recover_clear_similarity_winners(old, new, {}, {1}, votes), {})

    def test_engine_includes_renamed_block_experiment(self):
        self.assertIsInstance(V14SimilarityEngine(), V13RenamedBlockEngine)

    def test_strong_two_vote_single_candidate_is_accepted(self):
        votes = {1: Counter({1: 2})}
        self.assertEqual(
            recover_strong_single_candidates(
                [
                    "return this.expressionType = arrayElementBinding = "
                    "((ArrayBinding) arrayTb).elementsType(scope);"
                ],
                ["this.resolvedType = ((ArrayBinding) arrayType).elementsType(scope);"],
                {},
                {1},
                votes,
            ),
            {1: 1},
        )

    def test_weak_or_one_vote_single_candidate_is_rejected(self):
        self.assertEqual(
            recover_strong_single_candidates(
                ["alpha beta"], ["alpha gamma"], {}, {1}, {1: Counter({1: 2})}
            ),
            {},
        )
        self.assertEqual(
            recover_strong_single_candidates(
                ["alpha beta gamma"],
                ["alpha beta gamma"],
                {},
                {1},
                {1: Counter({1: 1})},
            ),
            {},
        )

    def test_v15_includes_similarity_experiment(self):
        self.assertIsInstance(V15StrongCandidateEngine(), V14SimilarityEngine)


class DeletionGateExperimentTests(unittest.TestCase):
    def test_weak_consensus_is_rejected(self):
        engine = V16DeletionGateEngine()
        votes = {1: Counter({1: 4})}
        self.assertEqual(
            engine.recover_consensus(
                ["integerthisthingisawesome x;"],
                ["integerthisthingisawesomenotit y;"],
                {},
                {1},
                votes,
            ),
            {},
        )


class IterationExperimentTests(unittest.TestCase):
    def test_only_multi_judge_terminal_mapping_becomes_anchor(self):
        engine = V18BoundedIterationEngine()
        old = ["if (project != null) {", "create(old);"]
        new = ["if (project == null) {", "return create(new);"]
        terminal = {2: 2}
        accepted = dict(terminal)
        self.assertEqual(
            engine.recover_from_terminal_anchors(
                old,
                new,
                accepted,
                {1},
                terminal,
                {1: Counter(), 2: Counter({2: 4})},
            ),
            {1: 1},
        )
        self.assertEqual(
            engine.recover_from_terminal_anchors(
                old,
                new,
                accepted,
                {1},
                terminal,
                {1: Counter(), 2: Counter({2: 1})},
            ),
            {},
        )

    def test_clear_three_to_one_plurality(self):
        self.assertEqual(
            recover_clear_vote_pluralities(
                ["return statement.getType().resolveBinding();"],
                [
                    "return ((Declaration) declaration).getType().resolveBinding();",
                    "declaration = fragment.getParent();",
                ],
                {},
                {1},
                {1: Counter({1: 3, 2: 1})},
            ),
            {1: 1},
        )
        self.assertIsInstance(V19PluralityEngine(), V18BoundedIterationEngine)


class ApproximateConsolidationExperimentTests(unittest.TestCase):
    def test_two_line_rewrite_inside_compressed_anchors(self):
        old = [
            "before",
            "if (external == enabled",
            "&& !models[i].enabled())",
            "after",
        ]
        new = [
            "before",
            "else if (external == enabled && candidate.enabled())",
            "after",
        ]
        self.assertEqual(
            recover_bounded_approximate_consolidations(
                old, new, {1: 1, 4: 3}, {2, 3}
            ),
            {2: 2, 3: 2},
        )
        self.assertTrue(V20ApproximateConsolidationEngine.allow_approximate_consolidation)


class ExactConflictExperimentTests(unittest.TestCase):
    def test_unreserved_token_consensus_defers_exact_candidate(self):
        predictions = {
            name: {1: 4}
            for name in ("Myers-Token", "Minimal-Token", "Patience-Token")
        }
        self.assertEqual(
            V21ConflictAwareExactEngine.qualify_exact({1: 2}, predictions), {}
        )

    def test_alternative_reserved_by_another_exact_match_is_ignored(self):
        predictions = {
            name: {1: 3}
            for name in ("Myers-Token", "Minimal-Token", "Patience-Token")
        }
        self.assertEqual(
            V21ConflictAwareExactEngine.qualify_exact({1: 2, 4: 3}, predictions),
            {1: 2, 4: 3},
        )


class SubsequenceConsolidationExperimentTests(unittest.TestCase):
    def test_nearby_statement_can_join_compressed_target(self):
        old = ["if (i == index) {", "offset = -1;", "continue;"]
        new = ["if (i == index) continue;"]
        self.assertEqual(
            recover_subsequence_consolidations(old, new, {1: 1}, {2, 3}),
            {3: 1},
        )
        self.assertIsInstance(
            V22SubsequenceConsolidationEngine(), V21ConflictAwareExactEngine
        )

    def test_exact_consensus_remains_accepted(self):
        engine = V16DeletionGateEngine()
        votes = {1: Counter({1: 4})}
        self.assertEqual(
            engine.recover_consensus(["same"], ["same"], {}, {1}, votes),
            {1: 1},
        )

    def test_projected_edit_uses_same_gate(self):
        engine = V17ConsistentDeletionGateEngine()
        self.assertEqual(
            engine._reliable_edits(
                ["integerthisthingisawesome x;"],
                ["integerthisthingisawesomenotit y;"],
                {1: 1},
            ),
            {},
        )


if __name__ == "__main__":
    unittest.main()
