"""Independent, reproducible language-agnostic transformation scenarios."""

from __future__ import annotations

from dataclasses import dataclass

from .engines import ENGINE_TYPES, create_engine
from .normalize import normalize_line


@dataclass(frozen=True)
class SyntheticCase:
    name: str
    old: tuple[str, ...]
    new: tuple[str, ...]
    expected: dict[int, int]


def cases() -> tuple[SyntheticCase, ...]:
    large_prefix = tuple(f"slot_{i} = value_{i};" for i in range(1, 101))
    moved_old = ("int handle1 = allocate(size);", "copy(handle1, data);", "use(handle1);")
    moved_new = ("int handle = allocate(size);", "copy(handle, data);", "use(handle);")
    return (
        SyntheticCase(
            "insertion_and_deletion",
            ("open();", "remove();", "close();"),
            ("prepare();", "open();", "close();"),
            {1: 2, 2: -1, 3: 3},
        ),
        SyntheticCase(
            "modified_identifier",
            ("int total = left + right;", "return total;"),
            ("int result = left + right;", "return result;"),
            {1: 1, 2: 2},
        ),
        SyntheticCase(
            "moved_renamed_block",
            moved_old + ("finish();",),
            ("finish();", "start();") + moved_new,
            {1: 3, 2: 4, 3: 5, 4: 1},
        ),
        SyntheticCase(
            "duplicate_with_context",
            ("first();", "}", "second();", "}"),
            ("second();", "}", "first();", "}"),
            {1: 3, 2: 4, 3: 1, 4: 2},
        ),
        SyntheticCase(
            "exact_consolidation",
            ("calculate(", "price,", "tax);"),
            ("calculate(price, tax);",),
            {1: 1, 2: 1, 3: 1},
        ),
        SyntheticCase(
            "bounded_rewrite_consolidation",
            (
                "before();",
                "if (external == enabled",
                "&& !models[i].enabled())",
                "after();",
            ),
            (
                "before();",
                "else if (external == enabled && candidate.enabled())",
                "after();",
            ),
            {1: 1, 2: 2, 3: 2, 4: 3},
        ),
        SyntheticCase(
            "subsequence_consolidation",
            ("if (i == index) {", "offset = -1;", "continue;"),
            ("if (i == index) continue;",),
            {1: 1, 2: -1, 3: 1},
        ),
        SyntheticCase(
            "unrelated_deletion",
            ("integerthisthingisawesome x;",),
            ("integerthisthingisawesomenotit y;",),
            {1: -1},
        ),
        SyntheticCase(
            "large_moved_renamed_block",
            large_prefix + moved_old,
            moved_new + large_prefix,
            {
                **{line: line + 3 for line in range(1, 101)},
                101: 1,
                102: 2,
                103: 3,
            },
        ),
    )


def evaluate(engine_name: str) -> tuple[int, int, list[tuple[str, int, int, int]]]:
    engine = create_engine(engine_name)
    correct = total = 0
    errors = []
    for case in cases():
        old = [normalize_line(line) for line in case.old]
        new = [normalize_line(line) for line in case.new]
        mapping = engine.diff(old, new)[0]
        for source, expected in case.expected.items():
            predicted = mapping.get(source, -1)
            total += 1
            correct += predicted == expected
            if predicted != expected:
                errors.append((case.name, source, expected, predicted))
    return correct, total, errors


def main() -> None:
    print(f"{'Engine':<8} {'Correct':>8} {'Total':>8} {'Accuracy':>10}")
    for name in ENGINE_TYPES:
        correct, total, errors = evaluate(name)
        print(f"{name:<8} {correct:8} {total:8} {correct / total:10.2%}")
        for case, source, expected, predicted in errors:
            print(
                f"  {case}: old {source}, expected {expected}, predicted {predicted}"
            )


if __name__ == "__main__":
    main()
