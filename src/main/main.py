"""Command-line interface for the ensemble line tracker."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter

from .ensemble import EnsembleDiffEngine
from .features import FEATURE_NAMES
from .ml_supervisor import MLPredictionReport, MLReliabilitySupervisor
from .model_store import ModelCompatibilityError, UntrustedModelError, load_reliability_bundle
from .movement import detect_moved_lines
from .normalize import normalize_file


def _arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Track source lines between two file versions")
    parser.add_argument("old_file", type=Path, help="path to the original file")
    parser.add_argument("new_file", type=Path, help="path to the modified file")
    parser.add_argument("--strategy", choices=("majority", "ml"), default="majority", help="majority baseline or ML reliability weighting")
    parser.add_argument("--model", type=Path, help="trusted reliability model artifact; required for --strategy ml")
    parser.add_argument("--verbose", action="store_true", help="show each judge and vote details")
    parser.add_argument("--no-movement", action="store_true", help="disable moved-line recovery")
    parser.add_argument("--threshold", type=int, default=None, help="override the default strict-majority vote count")
    parser.add_argument("--minimum-candidate-weight", type=float, default=None, help="override the ML model's validation-selected absolute reliability cutoff")
    return parser.parse_args(argv)


def _print_majority_verbose(report, old_lines: list[str], new_count: int) -> None:
    print("Judge and voting details:")
    for old_line, original_content in enumerate(old_lines, start=1):
        record = report.voting.records[old_line]
        print(f"\nOld line {old_line}:")
        print(f"    Original content: {original_content!r}")
        for judge_name, predictions in report.judge_predictions.items():
            proposed = predictions.get(old_line)
            print(f"    {judge_name + ':':<20} {proposed if proposed is not None else 'abstain'}")
        distribution = ", ".join(
            f"{new_line}: {votes}" for new_line, votes in record.candidate_counts.items()
        ) or "none"
        print(f"    Candidate votes: {distribution}")
        print(f"    Winner: {record.winner if record.winner is not None else 'none'}")
        print(f"    Votes: {record.votes_for_winner}/{record.total_judges}")
        print(f"    Confidence: {record.confidence:.0%}")
        print(f"    Status: {'Accepted' if record.accepted else 'Unresolved (' + record.status + ')'}")

    mapped_new = set(report.voting.mapping.values())
    unmatched_new = [line for line in range(1, new_count + 1) if line not in mapped_new]
    print(f"\nUnclaimed new lines: {unmatched_new if unmatched_new else 'none'}")


def _print_ml_verbose(report: MLPredictionReport, old_lines: list[str], new_count: int) -> None:
    print("Per-line learned reliability and weighted voting:")
    for old_line, original_content in enumerate(old_lines, start=1):
        decision = report.voting.decisions[old_line]
        print(f"\nOld line {old_line}:")
        print(f"    Original content: {original_content!r}")
        for judge_name, predictions in report.judge_predictions.items():
            proposed = predictions.get(old_line)
            if proposed is None:
                print(f"    {judge_name + ':':<20} abstain")
                continue
            reliability = report.judge_reliabilities[judge_name][old_line]
            normalized_weight = decision.normalized_judge_weights[judge_name]
            feature_values = report.features[judge_name][old_line]
            print(
                f"    {judge_name + ':':<20} {proposed:<5} "
                f"reliability={reliability:.3f} normalized_weight={normalized_weight:.3f}"
            )
            print("        features: " + ", ".join(
                f"{name}={feature_values[name]:.3f}" for name in FEATURE_NAMES
            ))

        distribution = ", ".join(
            f"new {candidate}: weight={weight:.3f}, share={decision.candidate_shares[candidate]:.1%}"
            for candidate, weight in decision.candidate_weights.items()
        ) or "none"
        print(f"    Weighted vote distribution: {distribution}")
        print(f"    Winner: {decision.winner if decision.winner is not None else 'none'}")
        print(f"    Accepted mapping: {decision.winner if decision.accepted else '-1'}")
        print(f"    Status: {'Accepted' if decision.accepted else 'Unresolved (' + decision.status + ')'}")
        for conflict in report.voting.conflicts:
            if old_line in conflict.old_lines:
                print(
                    f"    Conflict on new line {conflict.new_line}: "
                    f"old lines {list(conflict.old_lines)}; {conflict.status}; "
                    f"winner={conflict.winning_old_line}"
                )

    mapped_new = set(report.voting.mapping.values())
    unmatched_new = [line for line in range(1, new_count + 1) if line not in mapped_new]
    print(f"\nUnclaimed new lines: {unmatched_new if unmatched_new else 'none'}")


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    for label, path in (("Original", args.old_file), ("Modified", args.new_file)):
        if not path.is_file():
            print(f"{label} file does not exist: {path}", file=sys.stderr)
            return 2
    if args.strategy == "ml" and args.model is None:
        print("--strategy ml requires --model PATH to a trusted reliability artifact", file=sys.stderr)
        return 2

    started = perf_counter()
    original_lines = args.old_file.read_text(encoding="utf-8", errors="replace").splitlines()
    old_lines = normalize_file(str(args.old_file))
    new_lines = normalize_file(str(args.new_file))
    if args.strategy == "majority":
        if args.minimum_candidate_weight is not None:
            print("--minimum-candidate-weight is only valid with --strategy ml", file=sys.stderr)
            return 2
        engine = EnsembleDiffEngine(
            threshold=args.threshold,
            movement_detector=None if args.no_movement else detect_moved_lines,
        )
        report = engine.analyze(old_lines, new_lines)
        mapping = report.voting.mapping
    else:
        if args.threshold is not None:
            print("--threshold is for majority mode; ML uses a weighted-share threshold", file=sys.stderr)
            return 2
        try:
            bundle = load_reliability_bundle(args.model, trusted=True)
            engine = MLReliabilitySupervisor(
                bundle,
                use_movement=not args.no_movement,
                minimum_candidate_weight=args.minimum_candidate_weight,
            )
            report = engine.analyze(old_lines, new_lines)
        except (FileNotFoundError, ModelCompatibilityError, UntrustedModelError, RuntimeError, ValueError) as error:
            print(f"Unable to start ML diff: {error}", file=sys.stderr)
            return 2
        mapping = report.voting.mapping
    elapsed = perf_counter() - started

    if args.verbose:
        if args.strategy == "majority":
            _print_majority_verbose(report, original_lines, len(new_lines))
        else:
            _print_ml_verbose(report, original_lines, len(new_lines))
        print("\nFinal mapping:")
    print("Old file line    New file line")
    for old_line in range(1, len(old_lines) + 1):
        print(f"{old_line:<17}{mapping.get(old_line, -1)}")
    if args.verbose:
        print(f"\nTotal execution time: {elapsed * 1000:.3f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
