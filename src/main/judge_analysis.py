"""Measure judge proposal reliability without feeding labels to the engine."""

from __future__ import annotations

import csv
from collections import Counter
from itertools import combinations
from pathlib import Path

from .coarse_to_fine import CoarseToFineEngine
from .diagnostics import all_pairs
from .normalize import normalize_file


def category(old: list[str], new: list[str], source: int, expected: int) -> set[str]:
    labels = set()
    if expected == -1:
        return {"deleted"}
    if old[source - 1] == new[expected - 1]:
        labels.add("unchanged_text")
    else:
        labels.add("modified_text")
    if old.count(old[source - 1]) > 1 or new.count(new[expected - 1]) > 1:
        labels.add("duplicate_text")
    return labels


def collect():
    engine = CoarseToFineEngine()
    stats = Counter()
    agreements = Counter()
    judge_names = [judge.name for judge in engine.line_judges + engine.token_judges]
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
            labels = category(old, new, source, expected) | {"all"}
            for label in labels:
                for judge in judge_names:
                    proposal = predictions[judge].get(source)
                    stats[(dataset, label, judge, "total")] += 1
                    if proposal is None:
                        stats[(dataset, label, judge, "abstain")] += 1
                    else:
                        stats[(dataset, label, judge, "propose")] += 1
                        if proposal == expected:
                            stats[(dataset, label, judge, "correct")] += 1
                    if expected > 0 and proposal == expected:
                        stats[(dataset, label, judge, "generated")] += 1
                    if expected > 0:
                        stats[(dataset, label, judge, "eligible")] += 1
            for left, right in combinations(judge_names, 2):
                a = predictions[left].get(source)
                b = predictions[right].get(source)
                agreements[(dataset, left, right, "total")] += 1
                if a is not None and b is not None:
                    agreements[(dataset, left, right, "both_active")] += 1
                    agreements[(dataset, left, right, "same")] += a == b
                    agreements[(dataset, left, right, "same_wrong")] += (
                        a == b and a != expected
                    )
    return stats, agreements, judge_names


def write_results(folder: Path = Path("results")) -> None:
    stats, agreements, judges = collect()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "judge_reliability.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "dataset",
                "category",
                "judge",
                "total",
                "proposals",
                "correct_proposals",
                "proposal_precision",
                "coverage",
                "abstention_rate",
                "candidate_recall",
            ]
        )
        for dataset in ("Group", "Eclipse"):
            for label in ("all", "unchanged_text", "modified_text", "duplicate_text", "deleted"):
                for judge in judges:
                    total = stats[(dataset, label, judge, "total")]
                    if not total:
                        continue
                    proposed = stats[(dataset, label, judge, "propose")]
                    correct = stats[(dataset, label, judge, "correct")]
                    generated = stats[(dataset, label, judge, "generated")]
                    eligible = stats[(dataset, label, judge, "eligible")]
                    writer.writerow(
                        [
                            dataset,
                            label,
                            judge,
                            total,
                            proposed,
                            correct,
                            correct / proposed if proposed else 0,
                            proposed / total,
                            1 - proposed / total,
                            generated / eligible if eligible else "",
                        ]
                    )
    with (folder / "judge_agreement.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "dataset",
                "left_judge",
                "right_judge",
                "both_active",
                "same_candidate",
                "same_wrong_candidate",
                "agreement_when_active",
                "correlated_error_when_active",
            ]
        )
        for dataset in ("Group", "Eclipse"):
            for left, right in combinations(judges, 2):
                active = agreements[(dataset, left, right, "both_active")]
                same = agreements[(dataset, left, right, "same")]
                wrong = agreements[(dataset, left, right, "same_wrong")]
                writer.writerow(
                    [
                        dataset,
                        left,
                        right,
                        active,
                        same,
                        wrong,
                        same / active if active else 0,
                        wrong / active if active else 0,
                    ]
                )

    print(f"Saved {folder / 'judge_reliability.csv'}")
    print(f"Saved {folder / 'judge_agreement.csv'}")


if __name__ == "__main__":
    write_results()
