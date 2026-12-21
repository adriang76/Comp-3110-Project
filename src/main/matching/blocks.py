"""Recover edited runs, changed identifier spelling and exact line joins."""

import re
from collections import Counter

from ..tokenization import tokenize_line
from .candidates import Mapping, Votes, unique_claims
from .similarity import similarity


def recover_consistent_blocks(
    old: list[str],
    new: list[str],
    accepted: Mapping,
    uncertain: set[int],
    votes: Votes,
    minimum_length: int = 3,
    minimum_similarity: float = 0.60,
) -> Mapping:
    """Accept consecutive proposals only when the entire run is similar enough."""
    reserved = set(accepted.values())
    proposals = {}
    for i in uncertain:
        leaders = votes[i].most_common(2)
        if not leaders:
            continue
        j, support = leaders[0]
        if support < 4 or j in reserved or (len(leaders) > 1 and leaders[1][1] == support):
            continue
        proposals[i] = j

    recovered = {}
    for i, j in proposals.items():
        if proposals.get(i - 1) == j - 1:
            continue  # Only start at the first line of a run.
        size = 1
        while proposals.get(i + size) == j + size:
            size += 1
        if size < minimum_length:
            continue
        total = sum(similarity(old[i + k - 1], new[j + k - 1]).mean for k in range(size))
        if total / size >= minimum_similarity:
            recovered.update({i + k: j + k for k in range(size)})
    return unique_claims(recovered)


def recover_renamed_blocks(
    old: list[str],
    new: list[str],
    accepted: Mapping,
    uncertain: set[int],
    votes: Votes,
    minimum_length: int = 3,
    minimum_votes: int = 3,
    minimum_similarity: float = 0.85,
) -> Mapping:
    """Recover a moved run with a repeated, consistent identifier rename.

    A low vote threshold is safe only when every line moves by the same
    displacement, every line remains highly similar, and the same lexical
    substitution occurs on at least two lines. Punctuation and other token
    classes must remain aligned exactly.
    """
    identifier = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")
    reserved = set(accepted.values())
    proposals = {}
    for source in uncertain:
        leaders = votes[source].most_common(2)
        if not leaders:
            continue
        destination, support = leaders[0]
        if (
            support < minimum_votes
            or destination in reserved
            or (len(leaders) > 1 and leaders[1][1] == support)
        ):
            continue
        proposals[source] = destination

    recovered = {}
    for source, destination in sorted(proposals.items()):
        if proposals.get(source - 1) == destination - 1:
            continue
        size = 1
        while proposals.get(source + size) == destination + size:
            size += 1
        if size < minimum_length:
            continue

        substitutions = Counter()
        valid = True
        forward = {}
        reverse = {}
        for offset in range(size):
            left = tokenize_line(old[source + offset - 1])
            right = tokenize_line(new[destination + offset - 1])
            if len(left) != len(right) or similarity(
                old[source + offset - 1], new[destination + offset - 1]
            ).mean < minimum_similarity:
                valid = False
                break
            for old_token, new_token in zip(left, right):
                if old_token == new_token:
                    continue
                if not identifier.match(old_token) or not identifier.match(new_token):
                    valid = False
                    break
                if forward.setdefault(old_token, new_token) != new_token:
                    valid = False
                    break
                if reverse.setdefault(new_token, old_token) != old_token:
                    valid = False
                    break
                substitutions[(old_token, new_token)] += 1
            if not valid:
                break
        if valid and substitutions and max(substitutions.values()) >= 2:
            recovered.update(
                {source + offset: destination + offset for offset in range(size)}
            )
    return unique_claims(recovered)


def extract_identifiers(line: str, minimum_length: int = 6) -> set[str]:
    return {
        name.lower()
        for name in re.findall(r"[a-zA-Z_][a-zA-Z_0-9]*", line)
        if len(name.replace("_", "")) >= minimum_length
    }


def has_identifier_transformation(left: str, right: str) -> bool:
    names = extract_identifiers(right)
    return any(
        a != b and a.replace("_", "") == b.replace("_", "")
        for a in extract_identifiers(left)
        for b in names
    )


def recover_identifier_transformations(
    old: list[str], new: list[str], accepted: Mapping, uncertain: set[int]
) -> Mapping:
    """Require two consecutive anchors below a candidate header."""
    reserved = set(accepted.values())
    recovered = {}
    for i in uncertain:
        if i + 1 not in accepted:
            continue
        j = accepted[i + 1] - 1
        if accepted.get(i + 2) != j + 2 or not 1 <= j <= len(new) or j in reserved:
            continue
        if has_identifier_transformation(old[i - 1], new[j - 1]):
            recovered[i] = j
    return recovered


def _matching_spans(
    tokens: list[list[str]], anchor: int, target: tuple[str, ...], accepted: Mapping
):
    """Yield contiguous spans containing exactly one anchor and no empty lines."""
    for start in range(anchor, 0, -1):
        if not tokens[start - 1] or (start != anchor and start in accepted):
            break
        combined = []
        for end in range(start, len(tokens) + 1):
            if not tokens[end - 1] or (end != anchor and end in accepted):
                break
            combined.extend(tokens[end - 1])
            if len(combined) >= len(target):
                if end >= anchor and end > start and tuple(combined) == target:
                    yield range(start, end + 1)
                # Earlier starts can only add tokens before this anchor.
                if end <= anchor:
                    return
                break


def recover_consolidated_lines(
    old_lines: list[str], new_lines: list[str], accepted: Mapping, minimum_tokens: int = 6
) -> Mapping:
    """Allow a shared target only for an unambiguous exact join around an anchor."""
    old_tokens = [tokenize_line(line) for line in old_lines]
    new_tokens = [tuple(tokenize_line(line)) for line in new_lines]
    frequency = Counter(new_tokens)
    proposals = {}
    for anchor, j in accepted.items():
        target = new_tokens[j - 1]
        if len(target) < minimum_tokens or frequency[target] != 1:
            continue
        spans = list(_matching_spans(old_tokens, anchor, target, accepted))
        if len(spans) == 1:
            proposals[j] = spans[0]

    claims = Counter(i for span in proposals.values() for i in span)
    recovered = {}
    for j, span in proposals.items():
        if all(claims[i] == 1 for i in span):
            recovered.update({i: j for i in span if i not in accepted})
    return recovered


def recover_bounded_approximate_consolidations(
    old_lines: list[str],
    new_lines: list[str],
    accepted: Mapping,
    uncertain: set[int],
) -> Mapping:
    """Join two sources only inside an anchor-bounded compressed interval."""
    reserved = set(accepted.values())
    proposed_spans = {}
    ordered_anchors = sorted(accepted.items())
    for source in sorted(uncertain):
        span = (source, source + 1)
        if span[1] not in uncertain or any(not old_lines[i - 1].strip() for i in span):
            continue
        before = [pair for pair in ordered_anchors if pair[0] < span[0]]
        after = [pair for pair in ordered_anchors if pair[0] > span[1]]
        if not before or not after:
            continue
        left = before[-1]
        right = after[0]
        if left[1] >= right[1]:
            continue
        # Consolidation is meaningful only when the bounded target interval is
        # smaller than the bounded source interval.
        if right[1] - left[1] >= right[0] - left[0]:
            continue
        destinations = [
            j
            for j in range(left[1] + 1, right[1])
            if j not in reserved and new_lines[j - 1].strip()
        ]
        combined = " ".join(old_lines[i - 1] for i in span)
        ranked = [(j, similarity(combined, new_lines[j - 1])) for j in destinations]
        ranked.sort(key=lambda pair: pair[1].mean, reverse=True)
        if not ranked:
            continue
        destination, score = ranked[0]
        if (
            score.character < 0.75
            or score.token < 0.70
            or score.mean < 0.75
            or (len(ranked) > 1 and score.mean - ranked[1][1].mean < 0.10)
        ):
            continue
        target_tokens = set(tokenize_line(new_lines[destination - 1]))
        if any(len(target_tokens & set(tokenize_line(old_lines[i - 1]))) < 2 for i in span):
            continue
        proposed_spans[span] = destination

    claims = Counter(destination for destination in proposed_spans.values())
    recovered = {}
    for span, destination in proposed_spans.items():
        if claims[destination] == 1:
            recovered.update({source: destination for source in span})
    return recovered


def recover_subsequence_consolidations(
    old_lines: list[str],
    new_lines: list[str],
    accepted: Mapping,
    uncertain: set[int],
    maximum_source_gap: int = 2,
) -> Mapping:
    """Attach a nearby unresolved token subsequence to an accepted target.

    This models a multiline statement compressed to one line when an
    intervening source-only statement disappears. The additional source must
    occur within two lines, contribute at least two consecutive target tokens,
    and jointly remain strongly similar to the target.
    """
    proposals = {}
    for anchor, destination in accepted.items():
        target = tokenize_line(new_lines[destination - 1])
        if len(target) < 4:
            continue
        for source in range(anchor + 1, min(len(old_lines), anchor + maximum_source_gap) + 1):
            if source not in uncertain:
                continue
            addition = tokenize_line(old_lines[source - 1])
            if len(addition) < 2 or len(addition) >= len(target):
                continue
            is_subsequence = any(
                target[start : start + len(addition)] == addition
                for start in range(len(target) - len(addition) + 1)
            )
            if not is_subsequence:
                continue
            combined = old_lines[anchor - 1] + " " + old_lines[source - 1]
            score = similarity(combined, new_lines[destination - 1])
            if score.character >= 0.70 and score.token >= 0.70:
                proposals.setdefault(source, []).append(destination)
    return {
        source: destinations[0]
        for source, destinations in proposals.items()
        if len(set(destinations)) == 1
    }
