"""Shared interface and result validation for interchangeable diff engines.

Engines receive normalized source lines and return one-based line numbers. An
unmatched line is unresolved, not a confirmed deletion or insertion.
"""

from __future__ import annotations

from typing import Protocol

DiffResult = tuple[dict[int, int], list[int], list[int]]


class DiffEngine(Protocol):
    """Protocol implemented by all line-diff algorithms."""

    def diff(self, old_lines: list[str], new_lines: list[str]) -> DiffResult:
        """Return mappings, unmatched old lines, and unmatched new lines."""


def validate_result(
    result: DiffResult,
    old_line_count: int,
    new_line_count: int,
) -> None:
    """Raise ``ValueError`` if a result violates the public interface."""
    if not isinstance(result, tuple) or len(result) != 3:
        raise ValueError("A diff engine must return (mapping, unmatched_old, unmatched_new)")

    mapping, unmatched_old, unmatched_new = result
    if not isinstance(mapping, dict):
        raise ValueError("The line mapping must be a dictionary")
    if not isinstance(unmatched_old, list) or not isinstance(unmatched_new, list):
        raise ValueError("Unmatched line collections must be lists")

    old_values = list(mapping)
    new_values = list(mapping.values())
    if any(type(line) is not int or line < 1 or line > old_line_count for line in old_values):
        raise ValueError("Mapped old line numbers must be valid one-based line numbers")
    if any(type(line) is not int or line < 1 or line > new_line_count for line in new_values):
        raise ValueError("Mapped new line numbers must be valid one-based line numbers")
    if len(set(new_values)) != len(new_values):
        raise ValueError("A new line may be mapped at most once")

    for lines, limit, label in (
        (unmatched_old, old_line_count, "old"),
        (unmatched_new, new_line_count, "new"),
    ):
        if any(type(line) is not int or line < 1 or line > limit for line in lines):
            raise ValueError(f"Unmatched {label} line numbers must be valid one-based line numbers")
        if len(set(lines)) != len(lines):
            raise ValueError(f"An unmatched {label} line may be listed at most once")

    if set(old_values) & set(unmatched_old):
        raise ValueError("An old line cannot be both matched and unmatched")
    if set(new_values) & set(unmatched_new):
        raise ValueError("A new line cannot be both matched and unmatched")
    if set(old_values) | set(unmatched_old) != set(range(1, old_line_count + 1)):
        raise ValueError("Every old line must be either matched or unmatched")
    if set(new_values) | set(unmatched_new) != set(range(1, new_line_count + 1)):
        raise ValueError("Every new line must be either matched or unmatched")


class CustomDiffEngine:
    """Starting point for the project's future custom algorithm.

    Implement ``diff`` here, or create a separate class with the same method.
    The benchmark runner accepts any object implementing :class:`DiffEngine`.
    Keep predictions independent of dataset ground truth.
    """

    def diff(self, old_lines: list[str], new_lines: list[str]) -> DiffResult:
        """Return one-to-one exact matches and unresolved line numbers."""
        raise NotImplementedError("Implement the custom diff algorithm here")
