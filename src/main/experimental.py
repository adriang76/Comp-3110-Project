"""Versioned deterministic research engines built on the V11 pipeline."""

from __future__ import annotations

from collections import Counter

from .coarse_to_fine import CoarseToFineEngine
from .matching import blocks, candidates, similarity
from .matching.candidates import Mapping, Votes


class V12DuplicateEngine(CoarseToFineEngine):
    """Experiment A: leave repeated text for bidirectional context recovery."""

    def recover_majority(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: Votes,
    ) -> Mapping:
        proposed = candidates.refine_uncertain(accepted, remaining, votes)
        old_frequency = Counter(old_lines)
        new_frequency = Counter(new_lines)
        return {
            source: destination
            for source, destination in proposed.items()
            if old_frequency[old_lines[source - 1]] == 1
            and new_frequency[new_lines[destination - 1]] == 1
        }


class V13RenamedBlockEngine(CoarseToFineEngine):
    """Experiment B: recover consistent high-similarity renamed blocks."""

    def recover_blocks(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: Votes,
    ) -> Mapping:
        recovered = super().recover_blocks(old_lines, new_lines, accepted, remaining, votes)
        still_unresolved = remaining - recovered.keys()
        renamed = blocks.recover_renamed_blocks(
            old_lines,
            new_lines,
            {**accepted, **recovered},
            still_unresolved,
            votes,
        )
        return {**recovered, **renamed}


class V14SimilarityEngine(V13RenamedBlockEngine):
    """Experiment C1: let two similarity measures override correlated votes."""

    def recover_similarity_winners(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: Votes,
    ) -> Mapping:
        return similarity.recover_clear_similarity_winners(
            old_lines, new_lines, accepted, remaining, votes
        )


class V15StrongCandidateEngine(V14SimilarityEngine):
    """Experiment C2: recover isolated candidates with strong dual similarity."""

    def recover_similarity_winners(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: Votes,
    ) -> Mapping:
        competing = super().recover_similarity_winners(
            old_lines, new_lines, accepted, remaining, votes
        )
        singles = similarity.recover_strong_single_candidates(
            old_lines,
            new_lines,
            {**accepted, **competing},
            remaining - competing.keys(),
            votes,
        )
        return {**competing, **singles}


class V16DeletionGateEngine(V15StrongCandidateEngine):
    """Experiment C3: reject weak four-judge consensus as unresolved."""

    def recover_consensus(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: Votes,
    ) -> Mapping:
        proposed = super().recover_consensus(
            old_lines, new_lines, accepted, remaining, votes
        )
        reliable = {}
        for source, destination in proposed.items():
            if old_lines[source - 1] == new_lines[destination - 1]:
                reliable[source] = destination
                continue
            score = similarity.similarity(
                old_lines[source - 1], new_lines[destination - 1]
            )
            if score.character >= 0.50 and score.token >= 0.45:
                reliable[source] = destination
        return reliable


class V17ConsistentDeletionGateEngine(V16DeletionGateEngine):
    """Experiment C4: apply the dual-similarity gate to projected edits too."""

    @staticmethod
    def _reliable_edits(
        old_lines: list[str], new_lines: list[str], proposed: Mapping
    ) -> Mapping:
        reliable = {}
        for source, destination in proposed.items():
            score = similarity.similarity(
                old_lines[source - 1], new_lines[destination - 1]
            )
            if score.character >= 0.50 and score.token >= 0.45:
                reliable[source] = destination
        return reliable

    def recover_projected_edits(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
    ) -> Mapping:
        proposed = super().recover_projected_edits(
            old_lines, new_lines, accepted, remaining
        )
        return self._reliable_edits(old_lines, new_lines, proposed)


class V18BoundedIterationEngine(V17ConsistentDeletionGateEngine):
    """Experiment E: one refinement pass from multi-judge terminal anchors."""

    def recover_from_terminal_anchors(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        terminal: Mapping,
        votes: Votes,
    ) -> Mapping:
        trusted_terminal = {
            source: destination
            for source, destination in terminal.items()
            if votes[source][destination] >= 2
        }
        if not trusted_terminal:
            return {}
        anchors = {
            source: destination
            for source, destination in accepted.items()
            if source not in terminal or source in trusted_terminal
        }
        proposed = super().recover_projected_edits(
            old_lines, new_lines, anchors, remaining
        )
        return self._reliable_edits(old_lines, new_lines, proposed)


class V19PluralityEngine(V18BoundedIterationEngine):
    """Experiment D1: accept a high-similarity 3-1-or-better plurality."""

    def recover_similarity_winners(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: Votes,
    ) -> Mapping:
        prior = super().recover_similarity_winners(
            old_lines, new_lines, accepted, remaining, votes
        )
        pluralities = similarity.recover_clear_vote_pluralities(
            old_lines,
            new_lines,
            {**accepted, **prior},
            remaining - prior.keys(),
            votes,
        )
        return {**prior, **pluralities}


class V20ApproximateConsolidationEngine(V19PluralityEngine):
    """Experiment B2: recover a two-line rewrite inside ordered anchors."""

    allow_approximate_consolidation = True

    def recover_consolidations(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
    ) -> Mapping:
        exact = super().recover_consolidations(
            old_lines, new_lines, accepted, remaining
        )
        approximate = blocks.recover_bounded_approximate_consolidations(
            old_lines,
            new_lines,
            {**accepted, **exact},
            remaining - exact.keys(),
        )
        return {**exact, **approximate}


class V21ConflictAwareExactEngine(V20ApproximateConsolidationEngine):
    """Experiment D2: defer exact movement contradicted by token consensus."""

    def __init__(self) -> None:
        super().__init__()
        self._early_token_predictions = None

    def collect_line_predictions(self, old_lines: list[str], new_lines: list[str]):
        self._early_token_predictions = None
        return super().collect_line_predictions(old_lines, new_lines)

    def collect_token_predictions(self, old_lines: list[str], new_lines: list[str]):
        if self._early_token_predictions is not None:
            predictions = self._early_token_predictions
            self._early_token_predictions = None
            return predictions
        return super().collect_token_predictions(old_lines, new_lines)

    @staticmethod
    def qualify_exact(proposed: Mapping, token_predictions) -> Mapping:
        proposed_destinations = set(proposed.values())
        qualified = {}
        for source, destination in proposed.items():
            alternatives = Counter(
                mapping[source]
                for mapping in token_predictions.values()
                if source in mapping and mapping[source] != destination
            )
            strong_alternative = any(
                support >= 3 and candidate not in proposed_destinations
                for candidate, support in alternatives.items()
            )
            if not strong_alternative:
                qualified[source] = destination
        return qualified

    def recover_exact(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
    ) -> Mapping:
        proposed = super().recover_exact(old_lines, new_lines, accepted, remaining)
        if not proposed:
            return proposed
        token_predictions = super().collect_token_predictions(old_lines, new_lines)
        self._early_token_predictions = token_predictions
        return self.qualify_exact(proposed, token_predictions)


class V22SubsequenceConsolidationEngine(V21ConflictAwareExactEngine):
    """Experiment B3: retain a nearby statement compressed into one line."""

    def recover_consolidations(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
    ) -> Mapping:
        prior = super().recover_consolidations(
            old_lines, new_lines, accepted, remaining
        )
        subsequences = blocks.recover_subsequence_consolidations(
            old_lines,
            new_lines,
            {**accepted, **prior},
            remaining - prior.keys(),
        )
        return {**prior, **subsequences}
