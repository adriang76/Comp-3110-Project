"""Train and persist one shallow judge-reliability model per diff judge.

Run from the repository root with ``python -m src.main.train_reliability``.
The script creates source-file-separated train/validation/test groups first,
uses only train and validation labels here, and persists the split manifest for
later held-out evaluation.
"""

from __future__ import annotations

import argparse
from collections import Counter
from importlib import metadata
import json
from pathlib import Path
import platform
import random
import statistics
import sysconfig
from time import perf_counter
from typing import Any, Mapping, Sequence

from .features import FEATURE_NAMES, JUDGE_NAMES
from .model_store import (
    SCHEMA_VERSION,
    ConstantProbabilityModel,
    correct_class_probability,
    save_reliability_bundle,
)
from .reliability_data import ReliabilityExample, build_labeled_examples
from .synthetic_data import (
    MutationConfig,
    collect_source_files,
    generate_pairs,
    save_generation_config,
    split_corpus_files,
)


DEFAULT_HYPERPARAMETERS = {
    "max_depth": 4,
    "min_samples_leaf": 25,
    "random_state": 42,
    "class_weight": "balanced",
}


def train_reliability_models(
    training_examples: Sequence[ReliabilityExample],
    validation_examples: Sequence[ReliabilityExample],
    hyperparameters: Mapping[str, Any] | None = None,
    random_seed: int = 42,
    training_corpus_config: Mapping[str, Any] | None = None,
    minimum_candidate_weight: float = 0.5,
    tune_hyperparameters: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Fit eight probability estimators and compute validation diagnostics.

    A single-class or empty judge training set gets a constant-probability
    fallback; otherwise it gets a shallow scikit-learn decision tree.
    """
    if not 0 <= minimum_candidate_weight:
        raise ValueError("minimum_candidate_weight cannot be negative")
    params = dict(DEFAULT_HYPERPARAMETERS)
    if hyperparameters:
        params.update(hyperparameters)
    train_by_judge = _group_examples(training_examples)
    validation_by_judge = _group_examples(validation_examples)
    models: dict[str, Any] = {}
    metrics: dict[str, Any] = {}

    try:
        from sklearn.metrics import accuracy_score, brier_score_loss, f1_score, precision_score, recall_score
        from sklearn.tree import DecisionTreeClassifier
    except ImportError as error:
        raise RuntimeError("scikit-learn is required; install requirements-ml.txt") from error

    for judge_name in JUDGE_NAMES:
        train_rows = train_by_judge.get(judge_name, [])
        validation_rows = validation_by_judge.get(judge_name, [])
        train_X = [_feature_vector(example) for example in train_rows]
        train_y = [example.label for example in train_rows]
        class_distribution = dict(sorted(Counter(train_y).items()))
        started = perf_counter()
        validation_y = [example.label for example in validation_rows]
        validation_X = [_feature_vector(example) for example in validation_rows]

        if len(set(train_y)) < 2:
            constant_probability = float(train_y[0]) if train_y else 0.0
            model = ConstantProbabilityModel(constant_probability, len(FEATURE_NAMES))
            selected_params = {
                "kind": "constant_probability",
                "probability_correct": constant_probability,
            }
        else:
            depth_candidates = _parameter_candidates(int(params["max_depth"]), tune_hyperparameters, leaf=False)
            leaf_candidates = _parameter_candidates(int(params["min_samples_leaf"]), tune_hyperparameters, leaf=True)
            fitted_candidates = []
            for depth in depth_candidates:
                for leaf_size in leaf_candidates:
                    candidate = DecisionTreeClassifier(
                        max_depth=depth,
                        min_samples_leaf=leaf_size,
                        random_state=int(params["random_state"]),
                        class_weight=params.get("class_weight", "balanced"),
                    )
                    candidate.fit(train_X, train_y)
                    probabilities = [
                        correct_class_probability(candidate, row)
                        for row in validation_X
                    ]
                    predicted_labels = [int(value >= 0.5) for value in probabilities]
                    if validation_y:
                        brier = float(brier_score_loss(validation_y, probabilities))
                        f1 = float(f1_score(validation_y, predicted_labels, zero_division=0))
                    else:
                        brier, f1 = float("inf"), 0.0
                    fitted_candidates.append((brier, -f1, depth, leaf_size, candidate))
            _, _, selected_depth, selected_leaf, model = min(
                fitted_candidates,
                key=lambda values: values[:4],
            )
            selected_params = {
                "kind": "decision_tree",
                "max_depth": selected_depth,
                "min_samples_leaf": selected_leaf,
                "random_state": int(params["random_state"]),
                "class_weight": params.get("class_weight", "balanced"),
                "selection_metric": "validation_brier_score_then_f1",
            }
        training_seconds = perf_counter() - started
        models[judge_name] = model

        validation_probabilities = [
            correct_class_probability(model, row)
            for row in validation_X
        ]
        validation_predictions = [int(probability >= 0.5) for probability in validation_probabilities]
        if validation_y:
            accuracy = float(accuracy_score(validation_y, validation_predictions))
            precision = float(precision_score(validation_y, validation_predictions, zero_division=0))
            recall = float(recall_score(validation_y, validation_predictions, zero_division=0))
            brier = float(brier_score_loss(validation_y, validation_probabilities))
        else:
            accuracy = precision = recall = brier = None

        importance_values = list(getattr(model, "feature_importances_", [0.0] * len(FEATURE_NAMES)))
        importance = {
            name: float(value)
            for name, value in zip(FEATURE_NAMES, importance_values)
        }
        tree = getattr(model, "tree_", None)
        metrics[judge_name] = {
            "training_examples": len(train_rows),
            "class_distribution": {
                "incorrect": class_distribution.get(0, 0),
                "correct": class_distribution.get(1, 0),
            },
            "validation_examples": len(validation_rows),
            "validation_class_distribution": {
                "incorrect": Counter(validation_y).get(0, 0),
                "correct": Counter(validation_y).get(1, 0),
            },
            "training_time_seconds": training_seconds,
            "validation_accuracy": accuracy,
            "validation_precision": precision,
            "validation_recall": recall,
            "validation_brier_score": brier,
            "validation_probability_mean": (
                statistics.mean(validation_probabilities) if validation_probabilities else None
            ),
            "feature_importance": importance,
            "tree_depth": int(tree.max_depth) if tree is not None else 0,
            "model_kind": "decision_tree" if tree is not None else "constant_probability",
            "selected_hyperparameters": selected_params,
        }

    bundle: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "model_kind": "per_judge_decision_tree_reliability",
        "feature_names": FEATURE_NAMES,
        "judge_names": JUDGE_NAMES,
        "models": models,
        "hyperparameters": params,
        "hyperparameter_tuning": {
            "enabled": tune_hyperparameters,
            "selection_metric": "validation_brier_score_then_f1",
            "max_depth_candidates": _parameter_candidates(int(params["max_depth"]), tune_hyperparameters, leaf=False),
            "min_samples_leaf_candidates": _parameter_candidates(int(params["min_samples_leaf"]), tune_hyperparameters, leaf=True),
        },
        "per_judge_hyperparameters": {
            name: values["selected_hyperparameters"]
            for name, values in metrics.items()
        },
        "training_corpus_config": dict(training_corpus_config or {}),
        "random_seed": random_seed,
        "dependency_versions": {
            "python": platform.python_version(),
            "scikit-learn": metadata.version("scikit-learn"),
            "joblib": metadata.version("joblib"),
        },
        "validation_metrics": metrics,
        "minimum_candidate_weight": float(minimum_candidate_weight),
        "decision_threshold_selection": "initial default; validation-grid selection is performed by adaptive benchmark tooling",
    }
    return bundle, metrics


def train_from_corpus(
    roots: Sequence[Path],
    extensions: Sequence[str],
    max_files: int,
    examples_per_file: int,
    max_lines: int,
    seed: int,
    hyperparameters: Mapping[str, Any],
    model_path: Path,
    metrics_path: Path,
    generation_config_path: Path,
    tune_hyperparameters: bool = True,
    exclude_roots: Sequence[Path] = (),
) -> dict[str, Any]:
    """Collect, file-split, generate, fit, validate, and persist the model."""
    pipeline_started = perf_counter()
    all_corpus_files = collect_source_files(
        roots or None,
        extensions=extensions,
        exclude_roots=exclude_roots,
    )
    corpus_files = sorted(random.Random(seed).sample(
        all_corpus_files,
        min(max_files, len(all_corpus_files)),
    ))
    if len(corpus_files) < 3:
        raise ValueError(
            f"Need at least three eligible source files for group splits; found {len(corpus_files)}"
        )
    source_splits = split_corpus_files(corpus_files, seed=seed)
    config = MutationConfig()
    save_generation_config(
        generation_config_path,
        corpus_files,
        source_splits,
        seed,
        config,
        examples_per_file,
        max_lines,
        exclude_roots=exclude_roots,
    )

    generated = generate_pairs(
        {"train": source_splits["train"], "validation": source_splits["validation"]},
        examples_per_file=examples_per_file,
        seed=seed,
        config=config,
        max_lines=max_lines,
    )
    training_examples = build_labeled_examples(generated["train"], use_movement=True)
    validation_examples = build_labeled_examples(generated["validation"], use_movement=True)

    corpus_config = {
        "source_roots": [str(path.resolve()) for path in roots],
        "extensions": list(extensions),
        "explicit_exclusion_roots": [str(path.resolve()) for path in exclude_roots],
        "eligible_source_files": len(all_corpus_files),
        "selected_source_files": len(corpus_files),
        "train_source_files": len(source_splits["train"]),
        "validation_source_files": len(source_splits["validation"]),
        "test_source_files_reserved": len(source_splits["test"]),
        "examples_per_file": examples_per_file,
        "max_lines_per_source": max_lines,
        "generation_config_path": str(generation_config_path),
        "test_split_not_generated_or_scored_during_training": True,
    }
    bundle, model_metrics = train_reliability_models(
        training_examples,
        validation_examples,
        hyperparameters=hyperparameters,
        random_seed=seed,
        training_corpus_config=corpus_config,
        tune_hyperparameters=tune_hyperparameters,
    )
    tuned_minimum_weight, threshold_validation_metrics = select_validation_weight_threshold(
        bundle["models"],
        generated["validation"],
    )
    bundle["minimum_candidate_weight"] = tuned_minimum_weight
    bundle["decision_threshold_selection"] = "selected by validation F1; tie-break by precision then higher minimum weight"
    bundle["validation_threshold_metrics"] = threshold_validation_metrics
    save_reliability_bundle(bundle, model_path)

    overall_training_time = sum(
        row["training_time_seconds"] for row in model_metrics.values()
    )
    report = {
        "model_path": str(model_path),
        "generation_config_path": str(generation_config_path),
        "eligible_source_files": len(all_corpus_files),
        "selected_source_files": len(corpus_files),
        "generated_training_pairs": len(generated["train"]),
        "generated_validation_pairs": len(generated["validation"]),
        "training_rows": len(training_examples),
        "validation_rows": len(validation_examples),
        "aggregate_model_training_time_seconds": overall_training_time,
        "total_pipeline_time_seconds": perf_counter() - pipeline_started,
        "random_seed": seed,
        "selected_minimum_candidate_weight": tuned_minimum_weight,
        "validation_threshold_metrics": threshold_validation_metrics,
        "models": model_metrics,
    }
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def select_validation_weight_threshold(
    models: Mapping[str, Any],
    validation_pairs,
    candidates: Sequence[float] = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0),
) -> tuple[float, dict[str, float | int]]:
    """Select an absolute reliability-mass cutoff on held-out validation pairs.

    Predictions and feature vectors are built once. Labels are consulted only
    to choose a threshold; the held-out test file split is never passed here.
    """
    from .adaptive_voting import adaptive_weighted_vote
    from .features import CandidateFeatureExtractor
    from .reliability_data import default_judges, run_judge_predictions
    from .model_store import correct_class_probability

    if not candidates or any(value < 0 for value in candidates):
        raise ValueError("threshold candidates must be a nonempty sequence of nonnegative weights")
    prepared = []
    for pair in validation_pairs:
        old_lines = pair.old_content()
        new_lines = pair.new_content()
        predictions = run_judge_predictions(old_lines, new_lines, default_judges(), use_movement=True)
        extractor = CandidateFeatureExtractor(old_lines, new_lines, predictions)
        reliabilities: dict[str, dict[int, float]] = {name: {} for name in JUDGE_NAMES}
        feature_rows = extractor.extract_all()
        for judge_name in JUDGE_NAMES:
            for old_line, feature_dict in feature_rows[judge_name].items():
                feature_vector = [float(feature_dict[name]) for name in FEATURE_NAMES]
                reliabilities[judge_name][old_line] = correct_class_probability(
                    models[judge_name],
                    feature_vector,
                )
        prepared.append((pair, predictions, reliabilities))

    best_threshold = float(candidates[0])
    best_metrics: dict[str, float | int] | None = None
    best_key: tuple[float, float, float] | None = None
    for candidate_threshold in sorted(set(float(value) for value in candidates)):
        correct = incorrect = positive_ground_truth = accepted = 0
        for pair, predictions, reliabilities in prepared:
            result = adaptive_weighted_vote(
                predictions,
                reliabilities,
                len(pair.old_lines),
                threshold_share=0.5,
                minimum_candidate_weight=candidate_threshold,
            )
            truth = pair.ground_truth
            positive_ground_truth += sum(new_line > 0 for new_line in truth.values())
            accepted += len(result.mapping)
            for old_line, new_line in result.mapping.items():
                if truth.get(old_line, -1) == new_line:
                    correct += 1
                else:
                    incorrect += 1
        missing = max(0, positive_ground_truth - correct)
        precision = correct / accepted if accepted else 0.0
        recall = correct / positive_ground_truth if positive_ground_truth else 1.0
        f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
        metrics: dict[str, float | int] = {
            "validation_correct": correct,
            "validation_incorrect": incorrect,
            "validation_missing": missing,
            "validation_accepted": accepted,
            "validation_precision": precision,
            "validation_coverage": recall,
            "validation_f1": f1,
        }
        key = (f1, precision, candidate_threshold)
        if best_key is None or key > best_key:
            best_key = key
            best_threshold = candidate_threshold
            best_metrics = metrics
    return best_threshold, best_metrics or {}


def _group_examples(examples: Sequence[ReliabilityExample]) -> dict[str, list[ReliabilityExample]]:
    grouped: dict[str, list[ReliabilityExample]] = {}
    for example in examples:
        grouped.setdefault(example.judge_name, []).append(example)
    return grouped


def _feature_vector(example: ReliabilityExample) -> list[float]:
    if tuple(example.features) != FEATURE_NAMES:
        raise ValueError("Training example feature order is incompatible with the model schema")
    return [float(example.features[name]) for name in FEATURE_NAMES]


def _parameter_candidates(base: int, tune: bool, leaf: bool) -> list[int]:
    if not tune:
        return [base]
    if leaf:
        candidates = [max(1, base // 2), base, base * 2]
    else:
        candidates = [max(1, base - 1), base, base + 1]
    return sorted(set(candidates))


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train one reliability model for each diff judge")
    parser.add_argument("--corpus-root", type=Path, action="append", default=[], help="source root; repeat for multiple roots (default: Python standard library)")
    parser.add_argument("--exclude-root", type=Path, action="append", default=[], help="corpus subtree to exclude; repeat for manual/instructor evaluation data")
    parser.add_argument("--extensions", nargs="+", default=[".py"], help="source extensions to collect")
    parser.add_argument("--max-files", type=int, default=18, help="maximum deterministic corpus size")
    parser.add_argument("--examples-per-file", type=int, default=2)
    parser.add_argument("--max-lines", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-depth", type=int, default=4)
    parser.add_argument("--min-samples-leaf", type=int, default=25)
    parser.add_argument("--class-weight", choices=["balanced", "none"], default="balanced")
    parser.add_argument("--no-hyperparameter-tuning", action="store_true", help="fit only the configured tree depth and leaf size")
    parser.add_argument("--model", type=Path, default=Path("models/reliability.joblib"))
    parser.add_argument("--metrics", type=Path, default=Path("results/reliability_training_metrics.json"))
    parser.add_argument("--generation-config", type=Path, default=Path("results/synthetic_generation.json"))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.max_files < 3:
        raise SystemExit("--max-files must be at least three to create group splits")
    if args.class_weight == "none":
        class_weight = None
    else:
        class_weight = "balanced"
    params = {
        "max_depth": args.max_depth,
        "min_samples_leaf": args.min_samples_leaf,
        "random_state": args.seed,
        "class_weight": class_weight,
    }
    actual_roots = args.corpus_root or [Path(sysconfig.get_paths()["stdlib"])]
    report = train_from_corpus(
        actual_roots,
        args.extensions,
        args.max_files,
        args.examples_per_file,
        args.max_lines,
        args.seed,
        params,
        args.model,
        args.metrics,
        args.generation_config,
        not args.no_hyperparameter_tuning,
        args.exclude_root,
    )
    print(json.dumps({key: value for key, value in report.items() if key != "models"}, indent=2))
    for judge_name, values in report["models"].items():
        print(
            f"{judge_name}: n={values['training_examples']} "
            f"classes={values['class_distribution']} "
            f"val_acc={values['validation_accuracy']} "
            f"val_precision={values['validation_precision']} "
            f"val_recall={values['validation_recall']} "
            f"brier={values['validation_brier_score']} depth={values['tree_depth']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
