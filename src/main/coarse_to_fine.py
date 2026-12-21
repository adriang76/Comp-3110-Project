"""Coarse-to-fine line tracking. Only the last pass may reuse a destination."""

from .diff_engine import DiffResult, complete_result, validate_result
from .line_judges import line_judges
from .matching import blocks, candidates, context, similarity
from .matching.candidates import Mapping, Predictions
from .token_judges import token_judges, tokenize_lines


class CoarseToFineEngine:
    """Use confident line matches as anchors for progressively finer comparisons."""

    allow_consolidation = True

    def __init__(self):
        self.line_judges = line_judges()
        self.token_judges = token_judges()

    def collect_line_predictions(self, old_lines: list[str], new_lines: list[str]) -> Predictions:
        return {judge.name: judge.predict(old_lines, new_lines) for judge in self.line_judges}

    def collect_token_predictions(self, old_lines: list[str], new_lines: list[str]) -> Predictions:
        old_tokens = tokenize_lines(old_lines)
        new_tokens = tokenize_lines(new_lines)
        return {
            judge.name: judge.predict_tokens(old_tokens, new_tokens)
            for judge in self.token_judges
        }

    def confidence_gate(
        self, old_lines: list[str], new_lines: list[str], predictions: Predictions
    ) -> tuple[Mapping, set[int]]:
        return candidates.confidence_gate(old_lines, new_lines, predictions, len(self.line_judges))

    def recover_exact(
        self, old_lines: list[str], new_lines: list[str], accepted: Mapping, remaining: set[int]
    ) -> Mapping:
        """Hook for experiments that qualify global exact movement."""
        return candidates.recover_exact_matches(old_lines, new_lines, accepted, remaining)

    def recover_majority(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: candidates.Votes,
    ) -> Mapping:
        """Hook for experiments that qualify majority-vote acceptance."""
        return candidates.refine_uncertain(accepted, remaining, votes)

    def recover_blocks(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: candidates.Votes,
    ) -> Mapping:
        """Hook for experiments that add conservative block evidence."""
        return blocks.recover_consistent_blocks(
            old_lines, new_lines, accepted, remaining, votes
        )

    def recover_similarity_winners(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: candidates.Votes,
    ) -> Mapping:
        """Hook for experiments that resolve non-tie competing candidates."""
        return {}

    def recover_consensus(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        votes: candidates.Votes,
    ) -> Mapping:
        """Hook for experiments that add no-match evidence to consensus."""
        return candidates.recover_consensus(accepted, remaining, votes)

    def recover_projected_edits(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
    ) -> Mapping:
        """Hook for experiments that add no-match evidence to projected edits."""
        return context.recover_modified_lines(old_lines, new_lines, accepted, remaining)

    def recover_from_terminal_anchors(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
        terminal: Mapping,
        votes: candidates.Votes,
    ) -> Mapping:
        """Hook for one bounded pass from confidence-qualified new anchors."""
        return {}

    def recover_consolidations(
        self,
        old_lines: list[str],
        new_lines: list[str],
        accepted: Mapping,
        remaining: set[int],
    ) -> Mapping:
        """Hook for experiments that qualify additional line consolidations."""
        return blocks.recover_consolidated_lines(old_lines, new_lines, accepted)

    def diff(self, old_lines: list[str], new_lines: list[str]) -> DiffResult:
        lines = self.collect_line_predictions(old_lines, new_lines)
        accepted, remaining = self.confidence_gate(old_lines, new_lines, lines)

        def accept(matches: Mapping) -> None:
            accepted.update(matches)
            remaining.difference_update(matches)

        # An exact moved line is stronger evidence than an approximate token match.
        accept(self.recover_exact(old_lines, new_lines, accepted, remaining))
        if remaining:
            # Tokenize whole files, but only vote on unresolved sources.
            predictions = {**lines, **self.collect_token_predictions(old_lines, new_lines)}
            votes = candidates.aggregate_candidates(predictions, len(old_lines))
            accept(self.recover_majority(old_lines, new_lines, accepted, remaining, votes))
            accept(context.recover_duplicates(old_lines, new_lines, accepted, remaining))
            accept(
                self.recover_consensus(old_lines, new_lines, accepted, remaining, votes)
            )
            accept(similarity.recover_voting_ties(old_lines, new_lines, accepted, remaining, votes))

            # A recovered edit can supply the missing context for a repeated brace.
            accept(
                self.recover_projected_edits(
                    old_lines, new_lines, accepted, remaining
                )
            )
            accept(context.recover_duplicates(old_lines, new_lines, accepted, remaining))

            # First recover a block, then use it to locate the header above it.
            accept(self.recover_blocks(old_lines, new_lines, accepted, remaining, votes))
            accept(
                blocks.recover_identifier_transformations(old_lines, new_lines, accepted, remaining)
            )
            # Experimental low-confidence matches are terminal: they must not
            # become anchors for the stronger V11 recovery stages above.
            terminal = self.recover_similarity_winners(
                old_lines, new_lines, accepted, remaining, votes
            )
            accept(terminal)
            accept(
                self.recover_from_terminal_anchors(
                    old_lines,
                    new_lines,
                    accepted,
                    remaining,
                    terminal,
                    votes,
                )
            )

        if remaining:
            accept(
                self.recover_consolidations(
                    old_lines, new_lines, accepted, remaining
                )
            )

        result = complete_result(accepted, old_lines, new_lines)
        validate_result(
            result,
            len(old_lines),
            len(new_lines),
            allow_consolidation=True,
            allow_approximate_consolidation=getattr(
                self, "allow_approximate_consolidation", False
            ),
            old_lines=old_lines,
            new_lines=new_lines,
        )
        return result
