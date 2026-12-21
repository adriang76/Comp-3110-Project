"""Compare candidate-voting strategies independently of recovery stages."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from .coarse_to_fine import CoarseToFineEngine
from .diagnostics import all_pairs
from .matching.similarity import similarity
from .normalize import normalize_file


def _select(scores: Counter[int]) -> int:
    if not scores:
        return -1
    ranked = scores.most_common()
    if len(ranked) > 1 and abs(ranked[0][1] - ranked[1][1]) < 1e-9:
        return -1
    return ranked[0][0]


def analyze(output: Path = Path("results/voting_strategies.csv")) -> None:
    engine = CoarseToFineEngine()
    records = []
    training = Counter()
    for dataset, pair in all_pairs():
        old = normalize_file(str(pair.old_file))
        new = normalize_file(str(pair.new_file))
        predictions = {
            **engine.collect_line_predictions(old, new),
            **engine.collect_token_predictions(old, new),
        }
        for source, expected in pair.ground_truth:
            if source == -1:
                continue
            proposals = {
                judge: mapping[source]
                for judge, mapping in predictions.items()
                if source in mapping
            }
            records.append((dataset, old, new, source, expected, proposals))
            if dataset == "Group":
                for judge, candidate in proposals.items():
                    training[(judge, "proposed")] += 1
                    training[(judge, "correct")] += candidate == expected

    fixed = {
        judge: training[(judge, "correct")] / training[(judge, "proposed")]
        for judge in {judge for *_, proposals in records for judge in proposals}
    }
    totals = Counter()
    for dataset, old, new, source, expected, proposals in records:
        candidates = set(proposals.values())
        strategies: dict[str, Counter[int]] = {
            "equal": Counter(proposals.values()),
            "fixed_group_precision": Counter(),
            "family_normalized": Counter(),
            "granularity_weighted": Counter(),
            "context_heuristic": Counter(),
        }
        for judge, candidate in proposals.items():
            strategies["fixed_group_precision"][candidate] += fixed[judge]
            strategies["granularity_weighted"][candidate] += (
                1.2 if judge.endswith("-Line") else 1.0
            )
        for family in (("Myers", "Minimal"), ("Patience", "Histogram")):
            active = [
                (judge, candidate)
                for judge, candidate in proposals.items()
                if judge.startswith(family)
            ]
            for _, candidate in active:
                strategies["family_normalized"][candidate] += 1 / len(active)
        for candidate in candidates:
            support = sum(value == candidate for value in proposals.values())
            score = similarity(old[source - 1], new[candidate - 1])
            strategies["context_heuristic"][candidate] = support + score.mean
            if old[source - 1] == new[candidate - 1]:
                strategies["context_heuristic"][candidate] += 0.5
            if new.count(new[candidate - 1]) == 1:
                strategies["context_heuristic"][candidate] += 0.25
        for name, scores in strategies.items():
            predicted = _select(scores)
            totals[(dataset, name, "total")] += 1
            totals[(dataset, name, "correct")] += predicted == expected
            totals[(dataset, name, "abstain")] += predicted == -1

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["dataset", "strategy", "correct", "total", "accuracy", "abstentions"])
        for dataset in ("Group", "Eclipse"):
            for strategy in (
                "equal",
                "fixed_group_precision",
                "family_normalized",
                "granularity_weighted",
                "context_heuristic",
            ):
                total = totals[(dataset, strategy, "total")]
                correct = totals[(dataset, strategy, "correct")]
                writer.writerow(
                    [dataset, strategy, correct, total, correct / total, totals[(dataset, strategy, "abstain")]]
                )
    print(f"Saved {output}")


if __name__ == "__main__":
    analyze()
