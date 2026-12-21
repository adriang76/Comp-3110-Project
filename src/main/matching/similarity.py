"""Use both characters and tokens when judging edited lines."""

from difflib import SequenceMatcher
from typing import NamedTuple

from ..tokenization import tokenize_line
from .candidates import Mapping, Votes, unique_claims


class Similarity(NamedTuple):
    character: float
    token: float

    @property
    def mean(self) -> float:
        return (self.character + self.token) / 2


def similarity(left: str, right: str) -> Similarity:
    return Similarity(
        SequenceMatcher(None, left, right, autojunk=False).ratio(),
        SequenceMatcher(None, tokenize_line(left), tokenize_line(right), autojunk=False).ratio(),
    )


def best_edit(
    text: str,
    candidates: list[int],
    new: list[str],
    *,
    require_both: bool = False,
    minimum_similarity: float = 0.60,
    minimum_margin: float = 0.10,
) -> int | None:
    """A voting tie needs agreement on both measures as well as a clear lead."""
    ranked = [(j, similarity(text, new[j - 1])) for j in candidates]
    if not ranked:
        return None
    ranked.sort(key=lambda pair: pair[1].mean, reverse=True)
    winner, best = ranked[0]
    if best.mean < minimum_similarity:
        return None
    if len(ranked) > 1 and best.mean - ranked[1][1].mean < minimum_margin:
        return None
    if require_both and any(
        best.character <= s.character or best.token <= s.token for _, s in ranked[1:]
    ):
        return None
    return winner


def recover_voting_ties(
    old: list[str], new: list[str], accepted: Mapping, uncertain: set[int], votes: Votes
) -> Mapping:
    reserved = set(accepted.values())
    proposals = {}
    for i in uncertain:
        if sorted(votes[i].values()) == [4, 4]:
            winner = best_edit(old[i - 1], list(votes[i]), new, require_both=True)
            if winner is not None and winner not in reserved:
                proposals[i] = winner
    return unique_claims(proposals)


def recover_clear_similarity_winners(
    old: list[str], new: list[str], accepted: Mapping, uncertain: set[int], votes: Votes
) -> Mapping:
    """Resolve competing proposals only when both similarity measures agree.

    Unlike ``recover_voting_ties``, judge counts need not tie. This recognizes
    that several correlated algorithms can support the same weaker candidate.
    """
    reserved = set(accepted.values())
    proposals = {}
    for source in uncertain:
        if len(votes[source]) < 2:
            continue
        winner = best_edit(old[source - 1], list(votes[source]), new, require_both=True)
        if winner is None or winner in reserved:
            continue
        # A lone judge can overrule a correlated plurality only with especially
        # strong content evidence. This keeps weak one-vote outliers terminal.
        winner_score = similarity(old[source - 1], new[winner - 1]).mean
        if votes[source][winner] == 1 and winner_score < 0.75:
            continue
        proposals[source] = winner
    return unique_claims(proposals)


def recover_strong_single_candidates(
    old: list[str],
    new: list[str],
    accepted: Mapping,
    uncertain: set[int],
    votes: Votes,
    minimum_votes: int = 2,
    minimum_similarity: float = 0.70,
    minimum_mean: float = 0.75,
) -> Mapping:
    """Accept a lone candidate only when independent content evidence is high."""
    reserved = set(accepted.values())
    proposals = {}
    for source in uncertain:
        if len(votes[source]) != 1:
            continue
        destination, support = next(iter(votes[source].items()))
        score = similarity(old[source - 1], new[destination - 1])
        if (
            support >= minimum_votes
            and destination not in reserved
            and score.character >= minimum_similarity
            and score.token >= minimum_similarity
            and score.mean >= minimum_mean
        ):
            proposals[source] = destination
    return unique_claims(proposals)


def recover_clear_vote_pluralities(
    old: list[str],
    new: list[str],
    accepted: Mapping,
    uncertain: set[int],
    votes: Votes,
    minimum_votes: int = 3,
    minimum_vote_margin: int = 2,
) -> Mapping:
    """Recover a clear 3-1-or-better plurality with strong dual similarity."""
    reserved = set(accepted.values())
    proposals = {}
    for source in uncertain:
        leaders = votes[source].most_common(2)
        if len(leaders) < 2:
            continue
        destination, support = leaders[0]
        if support < minimum_votes or support - leaders[1][1] < minimum_vote_margin:
            continue
        score = similarity(old[source - 1], new[destination - 1])
        if (
            destination not in reserved
            and score.character >= 0.65
            and score.token >= 0.65
            and score.mean >= 0.70
        ):
            proposals[source] = destination
    return unique_claims(proposals)
