"""Comparative evaluation for adaptive, static, majority, and oracle voting."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import statistics
from time import perf_counter
from typing import Any, Mapping, Sequence

from .adaptive_voting import adaptive_weighted_vote
from .baseline_diff import BaselineDiffEngine
from .dataset_loader import DatasetPair, load_dataset
from .features import FEATURE_NAMES, JUDGE_NAMES, CandidateFeatureExtractor
from .git_diff import DIFF_ALGORITHMS
from .model_store import correct_class_probability, load_reliability_bundle
from .movement import detect_moved_lines
from .normalize import normalize_file, normalize_line
from .reliability_data import default_judges
from .synthetic_data import MutationConfig, SyntheticPair, generate_pairs
from .token_judges import GitTokenJudge
from .train_reliability import select_validation_weight_threshold
from .voting import aggregate_votes


@dataclass(frozen=True)
class BenchmarkCase:
    """One comparison with labels kept separate from algorithm inputs."""

    name: str
    split: str
    old_lines: tuple[str, ...]
    new_lines: tuple[str, ...]
    ground_truth: Mapping[int, int]
    categories_by_old_line: Mapping[int, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class CaseMeasurement:
    """Metrics and runtime for one method on one pair."""

    method: str
    correct: int
    incorrect: int
    missing: int
    evaluated_mappings: int
    accepted: int
    unresolved_old: int
    candidate_hits: int
    deletions: int
    unresolved_deleted: int
    runtime_seconds: float
    ml_inference_overhead_seconds: float
    category_counts: Mapping[str, tuple[int, int, int]]


@dataclass(frozen=True)
class BenchmarkRow:
    """Aggregate metrics for one strategy on one dataset split."""

    split: str
    method: str
    evaluated_mappings: int
    correct: int
    incorrect: int
    accuracy: float
    accepted: int
    precision: float
    coverage: float
    unresolved_old: int
    false_deletion_predictions: int
    candidate_recall: float
    runtime_median_seconds: float
    ml_inference_overhead_seconds: float
    deletions: int
    unresolved_deleted: int
    category_metrics: Mapping[str, Mapping[str, float | int]]


METHOD_ORDER = (
    "Python difflib baseline",
    *[f"{algorithm.title()}-Line" for algorithm in DIFF_ALGORITHMS],
    *[f"{algorithm.title()}-Token" for algorithm in DIFF_ALGORITHMS],
    "Strict majority (8)",
    "Equal active-voter weight",
    "Static training-accuracy weight",
    "ML per-line adaptive weight",
    "Candidate oracle upper bound",
)


def cases_from_synthetic(pairs: Sequence[SyntheticPair], split: str) -> list[BenchmarkCase]:
    """Convert ID-tracked test pairs to normalized evaluation cases."""
    cases = []
    category_by_id: dict[str, set[str]] = {
        "move_line": {"moved"},
        "move_block": {"moved"},
        "modify_line": {"modified"},
        "rename_identifier": {"modified"},
        "modify_expression": {"modified"},
        "modify_whitespace": {"modified"},
        "duplicate_line": {"duplicated"},
        "duplicate_block": {"duplicated"},
        "delete_line": {"deleted"},
    }
    for index, pair in enumerate(pairs, start=1):
        categories: dict[int, set[str]] = {}
        for event in pair.events:
            for original_id in event.original_ids:
                categories.setdefault(original_id, set()).update(category_by_id.get(event.category, set()))
        per_line = {}
        for old_line, source in enumerate(pair.old_lines, start=1):
            labels = categories.get(source.original_id, set()) if source.original_id is not None else set()
            if not labels:
                labels = {"unchanged"}
            per_line[old_line] = tuple(sorted(labels))
        cases.append(BenchmarkCase(
            f"synthetic-{index}:{Path(pair.source_id).name}",
            split,
            tuple(normalize_line(line) for line in pair.old_content()),
            tuple(normalize_line(line) for line in pair.new_content()),
            dict(pair.ground_truth),
            per_line,
        ))
    return cases


def cases_from_dataset(pairs: Sequence[DatasetPair], split: str) -> list[BenchmarkCase]:
    """Convert XML-mapped files without exposing their labels to judges."""
    return [BenchmarkCase(
        pair.name,
        split,
        tuple(normalize_file(str(pair.old_file))),
        tuple(normalize_file(str(pair.new_file))),
        {old: new for old, new in pair.ground_truth if old > 0},
        {},
    ) for pair in pairs]


def load_heldout_synthetic_cases(config_path: str | Path) -> list[BenchmarkCase]:
    """Regenerate only reserved test-file mutations from a training manifest."""
    config_file = Path(config_path).expanduser().resolve()
    if not config_file.is_file():
        raise FileNotFoundError(f"Synthetic generation manifest not found: {config_file}")
    payload = json.loads(config_file.read_text(encoding="utf-8"))
    split_files = payload.get("splits", {})
    train_files = set(split_files.get("train", []))
    validation_files = set(split_files.get("validation", []))
    test_files = set(split_files.get("test", []))
    if not test_files:
        raise ValueError("Synthetic manifest has no held-out test source files")
    if (train_files & test_files) or (validation_files & test_files) or (train_files & validation_files):
        raise ValueError("Synthetic source-file splits overlap; refusing to evaluate leaky data")
    missing = [path for path in test_files if not Path(path).is_file()]
    if missing:
        raise FileNotFoundError(
            "Held-out corpus files are unavailable; rerun training with a local corpus and preserve its manifest"
        )
    mutation = payload["mutation_config"]
    mutation_config = MutationConfig(
        mutation_rate=mutation["mutation_rate"],
        min_mutations=mutation["min_mutations"],
        max_mutations=mutation["max_mutations"],
        mutation_rates=mutation["mutation_rates"],
    )
    generated = generate_pairs(
        {"test": [Path(path) for path in sorted(test_files)]},
        examples_per_file=payload["examples_per_file"],
        seed=payload["seed"],
        config=mutation_config,
        max_lines=payload["max_lines"],
    )
    return cases_from_synthetic(generated["test"], "Held-out synthetic test")


def benchmark_cases(
    cases: Sequence[BenchmarkCase],
    bundle: Mapping[str, Any],
    repeats: int = 3,
    use_movement: bool = True,
) -> list[BenchmarkRow]:
    """Run all strategies with common judge predictions on each comparison."""
    if repeats < 1:
        raise ValueError("repeats must be at least one")
    if tuple(bundle.get("judge_names", ())) != JUDGE_NAMES:
        raise ValueError("Model bundle judge order does not match the benchmark")
    cases_by_split: dict[str, list[BenchmarkCase]] = {}
    for case in cases:
        cases_by_split.setdefault(case.split, []).append(case)

    repeated: dict[tuple[str, str], list[list[CaseMeasurement]]] = {}
    for split_name, split_cases in cases_by_split.items():
        for method in METHOD_ORDER:
            repeated[(split_name, method)] = []
        for _ in range(repeats):
            per_method: dict[str, list[CaseMeasurement]] = {method: [] for method in METHOD_ORDER}
            for case in split_cases:
                measurements = _evaluate_case(case, bundle, use_movement)
                for method, measurement in measurements.items():
                    per_method[method].append(measurement)
            for method, values in per_method.items():
                repeated[(split_name, method)].append(values)

    rows: list[BenchmarkRow] = []
    for split_name in cases_by_split:
        for method in METHOD_ORDER:
            runs = repeated[(split_name, method)]
            first = runs[0]
            totals = _aggregate_counts(first)
            timing_totals = [sum(result.runtime_seconds for result in run) for run in runs]
            overhead_totals = [sum(result.ml_inference_overhead_seconds for result in run) for run in runs]
            rows.append(_make_row(
                split_name,
                method,
                totals,
                statistics.median(timing_totals),
                statistics.median(overhead_totals),
            ))
    return rows


def _evaluate_case(
    case: BenchmarkCase,
    bundle: Mapping[str, Any],
    use_movement: bool,
) -> dict[str, CaseMeasurement]:
    old_lines = list(case.old_lines)
    new_lines = list(case.new_lines)
    timings: dict[str, float] = {}
    predictions: dict[str, dict[int, int]] = {}
    judges = default_judges()
    for judge in judges:
        started = perf_counter()
        result = judge.diff(old_lines, new_lines)
        mapping = dict(result[0])
        if use_movement:
            mapping = detect_moved_lines(old_lines, new_lines, mapping)
        timings[judge.name] = perf_counter() - started
        predictions[judge.name] = mapping

    started = perf_counter()
    baseline = BaselineDiffEngine().diff(old_lines, new_lines)[0]
    baseline_time = perf_counter() - started

    methods: dict[str, tuple[dict[int, int], float, float]] = {}
    methods["Python difflib baseline"] = (baseline, baseline_time, 0.0)
    for judge_name in JUDGE_NAMES:
        methods[judge_name] = (predictions[judge_name], timings[judge_name], 0.0)

    all_judge_time = sum(timings.values())
    started = perf_counter()
    majority = aggregate_votes(predictions, len(old_lines), threshold=5)
    majority_vote_time = perf_counter() - started
    methods["Strict majority (8)"] = (majority.mapping, all_judge_time + majority_vote_time, 0.0)

    equal_weights = {
        name: {old_line: 1.0 for old_line in mappings}
        for name, mappings in predictions.items()
    }
    started = perf_counter()
    equal_active = adaptive_weighted_vote(
        predictions,
        equal_weights,
        len(old_lines),
        threshold_share=0.5,
        minimum_candidate_weight=float(bundle.get("minimum_candidate_weight", 0.5)),
    )
    equal_time = perf_counter() - started
    methods["Equal active-voter weight"] = (equal_active.mapping, all_judge_time + equal_time, 0.0)

    static_weights = _static_training_weights(bundle)
    per_line_static = {
        name: {old_line: static_weights[name] for old_line in mappings}
        for name, mappings in predictions.items()
    }
    started = perf_counter()
    static = adaptive_weighted_vote(
        predictions,
        per_line_static,
        len(old_lines),
        threshold_share=0.5,
        minimum_candidate_weight=float(bundle.get("minimum_candidate_weight", 0.5)),
    )
    static_time = perf_counter() - started
    methods["Static training-accuracy weight"] = (static.mapping, all_judge_time + static_time, 0.0)

    ml_started = perf_counter()
    feature_extractor = CandidateFeatureExtractor(old_lines, new_lines, predictions)
    features = feature_extractor.extract_all()
    ml_weights: dict[str, dict[int, float]] = {name: {} for name in JUDGE_NAMES}
    for judge_name in JUDGE_NAMES:
        for old_line, feature_dict in features[judge_name].items():
            vector = [float(feature_dict[name]) for name in FEATURE_NAMES]
            ml_weights[judge_name][old_line] = correct_class_probability(bundle["models"][judge_name], vector)
    ml = adaptive_weighted_vote(
        predictions,
        ml_weights,
        len(old_lines),
        threshold_share=0.5,
        minimum_candidate_weight=float(bundle.get("minimum_candidate_weight", 0.5)),
    )
    ml_overhead = perf_counter() - ml_started
    methods["ML per-line adaptive weight"] = (ml.mapping, all_judge_time + ml_overhead, ml_overhead)

    oracle_started = perf_counter()
    candidate_oracle = {
        old_line: expected_new
        for old_line, expected_new in case.ground_truth.items()
        if expected_new > 0 and any(old_line in mapping and mapping[old_line] == expected_new for mapping in predictions.values())
    }
    oracle_time = perf_counter() - oracle_started
    methods["Candidate oracle upper bound"] = (candidate_oracle, all_judge_time + oracle_time, 0.0)

    candidate_hit_lines = {
        old_line
        for old_line, expected_new in case.ground_truth.items()
        if expected_new > 0
        and any(mapping.get(old_line) == expected_new for mapping in predictions.values())
    }
    output: dict[str, CaseMeasurement] = {}
    for method, (mapping, runtime, ml_overhead_seconds) in methods.items():
        output[method] = _measure_mapping(
            case,
            method,
            mapping,
            candidate_hit_lines,
            runtime,
            ml_overhead_seconds,
        )
    return output


def _measure_mapping(
    case: BenchmarkCase,
    method: str,
    mapping: Mapping[int, int],
    candidate_hit_lines: set[int],
    runtime: float,
    ml_overhead: float,
) -> CaseMeasurement:
    positive_truth = {old: new for old, new in case.ground_truth.items() if old > 0 and new > 0}
    correct = sum(mapping.get(old) == new for old, new in positive_truth.items())
    incorrect = sum(
        1 for old, new in mapping.items()
        if old not in positive_truth or positive_truth[old] != new
    )
    missing = len(positive_truth) - correct
    categories: dict[str, tuple[int, int, int]] = {}
    category_names = {
        category
        for old, labels in case.categories_by_old_line.items()
        if old in positive_truth
        for category in labels
    }
    for category in category_names:
        old_lines = {
            old for old, labels in case.categories_by_old_line.items()
            if category in labels and old in positive_truth
        }
        total = len(old_lines)
        category_correct = sum(mapping.get(old) == positive_truth[old] for old in old_lines)
        category_incorrect = sum(old in mapping and mapping[old] != positive_truth[old] for old in old_lines)
        categories[category] = (total, category_correct, category_incorrect)
    return CaseMeasurement(
        method,
        int(correct),
        int(incorrect),
        int(missing),
        len(positive_truth),
        len(mapping),
        len(case.old_lines) - len(mapping),
        sum(old in candidate_hit_lines for old in positive_truth),
        sum(new == -1 for new in case.ground_truth.values()),
        sum(new == -1 and old not in mapping for old, new in case.ground_truth.items()),
        runtime,
        ml_overhead,
        categories,
    )


def _static_training_weights(bundle: Mapping[str, Any]) -> dict[str, float]:
    weights = {}
    metrics = bundle.get("validation_metrics", {})
    for judge_name in JUDGE_NAMES:
        distribution = metrics.get(judge_name, {}).get("class_distribution", {})
        correct = distribution.get("correct", 0)
        total = correct + distribution.get("incorrect", 0)
        weights[judge_name] = correct / total if total else 0.0
    return weights


def _aggregate_counts(measurements: Sequence[CaseMeasurement]) -> dict[str, Any]:
    fields = (
        "correct", "incorrect", "missing", "evaluated_mappings", "accepted",
        "unresolved_old", "candidate_hits", "deletions",
        "unresolved_deleted",
    )
    totals = {field: sum(getattr(measurement, field) for measurement in measurements) for field in fields}
    category_counts: dict[str, list[int]] = {}
    for measurement in measurements:
        for category, counts in measurement.category_counts.items():
            bucket = category_counts.setdefault(category, [0, 0, 0])
            for index, value in enumerate(counts):
                bucket[index] += value
    totals["category_counts"] = category_counts
    return totals


def _make_row(
    split_name: str,
    method: str,
    totals: Mapping[str, Any],
    runtime_seconds: float,
    ml_overhead_seconds: float,
) -> BenchmarkRow:
    correct = totals["correct"]
    incorrect = totals["incorrect"]
    evaluated = totals["evaluated_mappings"]
    accepted = totals["accepted"]
    precision = correct / accepted if accepted else 0.0
    accuracy = correct / evaluated if evaluated else 1.0
    coverage = correct / evaluated if evaluated else 1.0
    candidate_recall = totals["candidate_hits"] / evaluated if evaluated else 1.0
    category_metrics: dict[str, dict[str, float | int]] = {}
    for category, (count, category_correct, category_incorrect) in totals["category_counts"].items():
        category_metrics[category] = {
            "evaluated": count,
            "correct": category_correct,
            "incorrect": category_incorrect,
            "accuracy": category_correct / count if count else 1.0,
        }
    return BenchmarkRow(
        split_name,
        method,
        evaluated,
        correct,
        incorrect,
        accuracy,
        accepted,
        precision,
        coverage,
        totals["unresolved_old"],
        0,  # Unmatched output is unresolved; no strategy asserts a deletion.
        candidate_recall,
        runtime_seconds,
        ml_overhead_seconds,
        totals["deletions"],
        totals["unresolved_deleted"],
        category_metrics,
    )


def render_markdown(rows: Sequence[BenchmarkRow], repeats: int, training_metrics: Mapping[str, Any] | None = None) -> str:
    """Render aggregate results, category metrics, and model training evidence."""
    lines = [
        "# ML Adaptive Ensemble Comparative Evaluation",
        "",
        f"Repeated runs: **{repeats}**. Runtimes are medians over repeated totals. "
        "Git subprocesses and movement processing are included; ML inference overhead is reported separately.",
        "",
        "A mapping is counted against positive old-to-new annotations. Deletions are reported separately. "
        "Unmatched lines are unresolved, not confirmed deletions; therefore false confirmed-deletion predictions are zero.",
        "Candidate oracle is a per-old-line upper bound: it uses ground truth only to select among judge candidates and ignores global one-to-one conflicts.",
        "",
        "| Evaluation | Method | Evaluated | Correct | Incorrect | Accuracy | Accepted | Precision | Coverage | Unresolved old | False deletions | Candidate recall | Median ms | ML overhead ms | GT deletions | Deleted unresolved |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| {row.split} | {row.method} | {row.evaluated_mappings} | {row.correct} | {row.incorrect} "
            f"| {row.accuracy:.2%} | {row.accepted} | {row.precision:.2%} | {row.coverage:.2%} "
            f"| {row.unresolved_old} | {row.false_deletion_predictions} | {row.candidate_recall:.2%} "
            f"| {row.runtime_median_seconds * 1000:.3f} | {row.ml_inference_overhead_seconds * 1000:.3f} "
            f"| {row.deletions} | {row.unresolved_deleted} |"
        )
    lines.extend(["", "## Synthetic performance by mutation category", ""])
    category_rows = [row for row in rows if row.category_metrics]
    if category_rows:
        lines.extend([
            "| Evaluation | Method | Category | Lines | Correct | Incorrect | Accuracy |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: |",
        ])
        for row in category_rows:
            for category, metrics in sorted(row.category_metrics.items()):
                lines.append(
                    f"| {row.split} | {row.method} | {category} | {metrics['evaluated']} "
                    f"| {metrics['correct']} | {metrics['incorrect']} | {metrics['accuracy']:.2%} |"
                )
    else:
        lines.append("No synthetic category annotations were available.")

    if training_metrics is not None:
        lines.extend(["", "## Training and validation evidence", ""])
        lines.append(f"- Model-fit training time (sum over eight models): {training_metrics.get('aggregate_model_training_time_seconds', 0):.6f} seconds.")
        lines.append(f"- End-to-end training pipeline time: {training_metrics.get('total_pipeline_time_seconds', 0):.3f} seconds.")
        lines.append(f"- Validation-selected minimum candidate weight: {training_metrics.get('selected_minimum_candidate_weight', 'unknown')}.")
        lines.append("")
        lines.append("| Judge | Train n | Incorrect | Correct | Validation accuracy | Precision | Recall | Brier | Depth |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for judge_name, values in training_metrics.get("models", {}).items():
            distribution = values.get("class_distribution", {})
            lines.append(
                f"| {judge_name} | {values.get('training_examples', 0)} "
                f"| {distribution.get('incorrect', 0)} | {distribution.get('correct', 0)} "
                f"| {_format_percentage(values.get('validation_accuracy'))} "
                f"| {_format_percentage(values.get('validation_precision'))} "
                f"| {_format_percentage(values.get('validation_recall'))} "
                f"| {_format_number(values.get('validation_brier_score'))} "
                f"| {values.get('tree_depth', 0)} |"
            )
    return "\n".join(lines).rstrip() + "\n"


def _format_percentage(value: Any) -> str:
    return "n/a" if value is None else f"{float(value):.2%}"


def _format_number(value: Any) -> str:
    return "n/a" if value is None else f"{float(value):.4f}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark adaptive voting against voting baselines")
    parser.add_argument("--model", type=Path, required=True, help="explicit path to a trusted reliability artifact")
    parser.add_argument("--mappings-dir", type=Path, default=Path("dataset/mappings"))
    parser.add_argument("--synthetic-config", type=Path, default=Path("results/synthetic_generation.json"))
    parser.add_argument("--training-metrics", type=Path, default=Path("results/reliability_training_metrics.json"))
    parser.add_argument("--instructor-mappings-dir", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=Path("results/adaptive_benchmark.md"))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--no-movement", action="store_true")
    args = parser.parse_args(argv)

    bundle = load_reliability_bundle(args.model, trusted=True)
    cases = load_heldout_synthetic_cases(args.synthetic_config)
    group_pairs = load_dataset(args.mappings_dir)
    cases.extend(cases_from_dataset(group_pairs, "Group XML dataset"))
    if args.instructor_mappings_dir is not None:
        if args.instructor_mappings_dir.is_dir():
            cases.extend(cases_from_dataset(load_dataset(args.instructor_mappings_dir), "Instructor dataset"))
        else:
            print(f"Instructor dataset unavailable; skipped: {args.instructor_mappings_dir}")

    rows = benchmark_cases(cases, bundle, args.repeats, use_movement=not args.no_movement)
    training_metrics = None
    if args.training_metrics.is_file():
        training_metrics = json.loads(args.training_metrics.read_text(encoding="utf-8"))
    report = render_markdown(rows, args.repeats, training_metrics)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(report, end="")
    print(f"Saved adaptive benchmark to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
