"""Command-line interface for the ensemble line tracker."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter

from .ensemble import EnsembleDiffEngine
from .movement import detect_moved_lines
from .normalize import normalize_file


def _arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Track source lines between two file versions")
    parser.add_argument("old_file", type=Path, help="path to the original file")
    parser.add_argument("new_file", type=Path, help="path to the modified file")
    parser.add_argument("--verbose", action="store_true", help="show each judge and vote details")
    parser.add_argument("--no-movement", action="store_true", help="disable moved-line recovery")
    parser.add_argument("--threshold", type=int, default=None, help="override the default strict-majority vote count")
    return parser.parse_args(argv)


def _print_verbose(report, old_count: int, new_count: int) -> None:
    print("Judge and voting details:")
    for old_line in range(1, old_count + 1):
        record = report.voting.records[old_line]
        print(f"\nOld line {old_line}:")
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


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    for label, path in (("Original", args.old_file), ("Modified", args.new_file)):
        if not path.is_file():
            print(f"{label} file does not exist: {path}", file=sys.stderr)
            return 2

    started = perf_counter()
    old_lines = normalize_file(str(args.old_file))
    new_lines = normalize_file(str(args.new_file))
    engine = EnsembleDiffEngine(
        threshold=args.threshold,
        movement_detector=None if args.no_movement else detect_moved_lines,
    )
    report = engine.analyze(old_lines, new_lines)
    elapsed = perf_counter() - started

    if args.verbose:
        _print_verbose(report, len(old_lines), len(new_lines))
        print("\nFinal mapping:")
    print("Old file line    New file line")
    mapping = report.voting.mapping
    for old_line in range(1, len(old_lines) + 1):
        print(f"{old_line:<17}{mapping.get(old_line, -1)}")
    if args.verbose:
        print(f"\nTotal execution time: {elapsed * 1000:.3f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
