"""Explain V11 decisions without using ground truth as matching evidence.

The tracer deliberately replays :class:`CoarseToFineEngine` stage by stage.
Ground truth is attached only after the engine has finished, for diagnostics.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .coarse_to_fine import CoarseToFineEngine
from .combined_benchmark import instructor_pairs
from .dataset_loader import DatasetPair, load_dataset
from .matching import blocks, candidates, context, similarity
from .matching.candidates import Mapping, Predictions, Votes
from .normalize import normalize_file


@dataclass(frozen=True)
class StageTrace:
    name: str
    proposed: Mapping
    accepted: Mapping


@dataclass(frozen=True)
class DecisionTrace:
    mapping: Mapping
    line_predictions: Predictions
    token_predictions: Predictions
    votes: Votes
    stages: tuple[StageTrace, ...]


def trace_v11(old: list[str], new: list[str]) -> DecisionTrace:
    """Replay V11 and retain proposals from every acceptance stage."""
    engine = CoarseToFineEngine()
    lines = engine.collect_line_predictions(old, new)
    tokens = engine.collect_token_predictions(old, new)
    predictions = {**lines, **tokens}
    votes = candidates.aggregate_candidates(predictions, len(old))
    accepted, remaining = engine.confidence_gate(old, new, lines)
    stages = [StageTrace("confidence_gate", dict(accepted), dict(accepted))]

    def run(name: str, proposed: Mapping) -> None:
        newly_accepted = {
            source: destination
            for source, destination in proposed.items()
            if source in remaining
        }
        accepted.update(newly_accepted)
        remaining.difference_update(newly_accepted)
        stages.append(StageTrace(name, dict(proposed), newly_accepted))

    run("exact_movement", candidates.recover_exact_matches(old, new, accepted, remaining))
    if remaining:
        run("five_of_eight", candidates.refine_uncertain(accepted, remaining, votes))
        run("duplicate_context_1", context.recover_duplicates(old, new, accepted, remaining))
        run("active_consensus", candidates.recover_consensus(accepted, remaining, votes))
        run(
            "voting_tie_similarity",
            similarity.recover_voting_ties(old, new, accepted, remaining, votes),
        )
        run("projected_edit", context.recover_modified_lines(old, new, accepted, remaining))
        run("duplicate_context_2", context.recover_duplicates(old, new, accepted, remaining))
        run(
            "consistent_block",
            blocks.recover_consistent_blocks(old, new, accepted, remaining, votes),
        )
        run(
            "identifier_transformation",
            blocks.recover_identifier_transformations(old, new, accepted, remaining),
        )
    if remaining:
        run("consolidation", blocks.recover_consolidated_lines(old, new, accepted))

    baseline = engine.diff(old, new)[0]
    if accepted != baseline:
        raise AssertionError("Diagnostic replay diverged from V11")
    return DecisionTrace(accepted, lines, tokens, votes, tuple(stages))


def _nearest_anchors(source: int, mapping: Mapping, limit: int = 4) -> list[tuple[int, int]]:
    surrounding = (pair for pair in mapping.items() if pair[0] != source)
    return sorted(surrounding, key=lambda pair: (abs(pair[0] - source), pair[0]))[:limit]


def explain_line(
    old: list[str],
    new: list[str],
    source: int,
    *,
    expected: int | None = None,
    raw_old: list[str] | None = None,
    raw_new: list[str] | None = None,
    trace: DecisionTrace | None = None,
) -> dict[str, object]:
    """Return JSON-serializable evidence for one original line."""
    if not 1 <= source <= len(old):
        raise ValueError(f"Old line {source} is outside 1..{len(old)}")
    trace = trace or trace_v11(old, new)
    predicted = trace.mapping.get(source, -1)
    combined = {**trace.line_predictions, **trace.token_predictions}
    proposals = {name: mapping.get(source) for name, mapping in combined.items()}
    destinations = sorted({value for value in proposals.values() if value is not None})
    if expected is not None and expected > 0:
        destinations = sorted(set(destinations) | {expected})
    if predicted > 0:
        destinations = sorted(set(destinations) | {predicted})

    accepted_stage = None
    stage_rows = []
    for stage in trace.stages:
        if source in stage.accepted:
            accepted_stage = stage.name
        stage_rows.append(
            {
                "stage": stage.name,
                "proposed": stage.proposed.get(source),
                "accepted": stage.accepted.get(source),
            }
        )
    reverse = defaultdict(list)
    for old_line, new_line in trace.mapping.items():
        reverse[new_line].append(old_line)
    expected_owner = reverse.get(expected, []) if expected is not None and expected > 0 else []

    candidate_scores = {}
    for destination in destinations:
        score = similarity.similarity(old[source - 1], new[destination - 1])
        candidate_scores[destination] = {
            "character": round(score.character, 6),
            "token": round(score.token, 6),
            "mean": round(score.mean, 6),
            "votes": trace.votes[source][destination],
            "normalized_text": new[destination - 1],
            "raw_text": raw_new[destination - 1] if raw_new else new[destination - 1],
        }

    generated_expected = bool(
        expected is not None
        and expected > 0
        and (
            expected in trace.votes[source]
            or any(row["proposed"] == expected for row in stage_rows)
        )
    )
    if expected == -1 and predicted != -1:
        failure_class = "false_match_to_deleted_line"
    elif expected is not None and expected > 0 and predicted == -1:
        if expected_owner:
            failure_class = "propagated_destination_conflict"
        elif generated_expected:
            failure_class = "candidate_selection"
        else:
            failure_class = "candidate_generation"
    elif expected is not None and expected > 0 and predicted != expected:
        if expected_owner:
            failure_class = "propagated_destination_conflict"
        elif generated_expected:
            failure_class = "candidate_selection"
        else:
            failure_class = "candidate_generation"
    else:
        failure_class = "correct_or_unscored"

    return {
        "source": source,
        "expected": expected,
        "predicted": predicted,
        "failure_class": failure_class,
        "source_text": old[source - 1],
        "source_raw_text": raw_old[source - 1] if raw_old else old[source - 1],
        "expected_text": new[expected - 1] if expected is not None and expected > 0 else None,
        "predicted_text": new[predicted - 1] if predicted > 0 else None,
        "judge_proposals": proposals,
        "abstentions": sum(value is None for value in proposals.values()),
        "candidate_scores": candidate_scores,
        "accepted_stage": accepted_stage,
        "stage_decisions": stage_rows,
        "nearest_accepted_anchors": _nearest_anchors(source, trace.mapping),
        "correct_destination_generated": generated_expected,
        "correct_destination_owners": expected_owner,
    }


def all_pairs() -> list[tuple[str, DatasetPair]]:
    group = [("Group", pair) for pair in load_dataset("dataset/mappings")]
    eclipse = [
        ("Eclipse", pair)
        for pair, _ in instructor_pairs(Path("eval_dataset/eclipseTest"))
    ]
    return group + eclipse


def find_pair(name: str) -> tuple[str, DatasetPair]:
    matches = [(dataset, pair) for dataset, pair in all_pairs() if pair.name == name]
    if len(matches) != 1:
        choices = ", ".join(pair.name for _, pair in all_pairs())
        raise ValueError(f"Unknown or ambiguous case {name!r}. Choices: {choices}")
    return matches[0]


def diagnose_pair(dataset: str, pair: DatasetPair, errors_only: bool = True) -> list[dict[str, object]]:
    old = normalize_file(str(pair.old_file))
    new = normalize_file(str(pair.new_file))
    raw_old = pair.old_file.read_text(encoding="utf-8").splitlines()
    raw_new = pair.new_file.read_text(encoding="utf-8").splitlines()
    trace = trace_v11(old, new)
    rows = []
    for source, expected in pair.ground_truth:
        if source == -1:
            continue
        row = explain_line(
            old,
            new,
            source,
            expected=expected,
            raw_old=raw_old,
            raw_new=raw_new,
            trace=trace,
        )
        if not errors_only or row["predicted"] != expected:
            row = {"dataset": dataset, "case": pair.name, **row}
            rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="Dataset case name, for example 'GC2 1->2'")
    parser.add_argument("--line", type=int, help="One-based original line (requires --case)")
    parser.add_argument("--all-errors", action="store_true", help="Explain all benchmark errors")
    args = parser.parse_args()
    if args.all_errors:
        rows = [row for dataset, pair in all_pairs() for row in diagnose_pair(dataset, pair)]
    elif args.case:
        dataset, pair = find_pair(args.case)
        rows = diagnose_pair(dataset, pair, errors_only=False)
        if args.line is not None:
            rows = [row for row in rows if row["source"] == args.line]
            if not rows:
                parser.error(f"Line {args.line} is not annotated in {pair.name}")
    else:
        parser.error("choose --all-errors or --case [--line N]")
    print(json.dumps(rows, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
