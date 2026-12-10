"""Map source lines between two file versions.

Matching uses the project's line normalization, so a line still corresponds
after a case or whitespace change. Ordered matches come from
``difflib.SequenceMatcher``. Lines that were reordered are recovered
afterward when their normalized text is unique, or when neighboring lines
make a duplicate unambiguous.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET

from difflib import SequenceMatcher

from .normalize import normalize_line


def track_lines(old_lines: list[str], new_lines: list[str]) -> dict[int, int]:
    """Return a one-based map from old line numbers to new line numbers.

    Only lines with the same normalized text are paired. Blank lines are left
    unmatched. Every old line and every new line appears at most once.
    """
    old_norm = [normalize_line(line) for line in old_lines]
    new_norm = [normalize_line(line) for line in new_lines]
    mapping = _ordered_matches(old_norm, new_norm)
    mapping = _recover_moves(old_norm, new_norm, mapping)
    if len(mapping.values()) != len(set(mapping.values())):
        raise RuntimeError("line tracker produced a mapping that is not one-to-one")
    return mapping


def unmatched_old_lines(old_lines: list[str], mapping: dict[int, int]) -> list[int]:
    """Return one-based old line numbers that have no corresponding new line."""
    return [number for number in range(1, len(old_lines) + 1) if number not in mapping]


def _ordered_matches(old_norm: list[str], new_norm: list[str]) -> dict[int, int]:
    matcher = SequenceMatcher(None, old_norm, new_norm, autojunk=False)
    mapping: dict[int, int] = {}
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            old_number = block.a + offset + 1
            new_number = block.b + offset + 1
            if not old_norm[old_number - 1]:
                continue
            mapping[old_number] = new_number
    return mapping


def _recover_moves(
    old_norm: list[str],
    new_norm: list[str],
    mapping: dict[int, int],
) -> dict[int, int]:
    """Pair normalized lines that an ordered diff left unmatched because they moved."""
    recovered = dict(mapping)
    old_frequency = Counter(old_norm)
    new_frequency = Counter(new_norm)
    changed = True
    while changed:
        changed = False
        used_old = set(recovered)
        used_new = set(recovered.values())
        old_by_content: dict[str, list[int]] = defaultdict(list)
        new_by_content: dict[str, list[int]] = defaultdict(list)
        for number, content in enumerate(old_norm, start=1):
            if content and number not in used_old:
                old_by_content[content].append(number)
        for number, content in enumerate(new_norm, start=1):
            if content and number not in used_new:
                new_by_content[content].append(number)

        for content in old_by_content.keys() & new_by_content.keys():
            old_candidates = old_by_content[content]
            new_candidates = new_by_content[content]
            if len(old_candidates) == len(new_candidates) == 1:
                recovered[old_candidates[0]] = new_candidates[0]
                changed = True

        if changed:
            continue

        used_old = set(recovered)
        used_new = set(recovered.values())
        old_candidates = [
            number for number, text in enumerate(old_norm, start=1) if text and number not in used_old
        ]
        new_candidates = [
            number for number, text in enumerate(new_norm, start=1) if text and number not in used_new
        ]
        scores: dict[tuple[int, int], int] = {}
        for old_number in old_candidates:
            for new_number in new_candidates:
                if old_norm[old_number - 1] != new_norm[new_number - 1]:
                    continue
                score = _context_score(
                    old_number,
                    new_number,
                    old_norm,
                    new_norm,
                    recovered,
                    old_frequency,
                    new_frequency,
                )
                if score > 0:
                    scores[(old_number, new_number)] = score

        for old_number, new_number in _unique_mutual_best(scores, old_candidates, new_candidates).items():
            if old_number not in recovered and new_number not in recovered.values():
                recovered[old_number] = new_number
                changed = True

    return dict(sorted(recovered.items()))


def _context_score(
    old_number: int,
    new_number: int,
    old_lines: list[str],
    new_lines: list[str],
    mapping: dict[int, int],
    old_frequency: Counter[str],
    new_frequency: Counter[str],
) -> int:
    score = 0
    for distance in (1, 2):
        for direction in (-1, 1):
            old_neighbor = old_number + direction * distance
            new_neighbor = new_number + direction * distance
            if not (1 <= old_neighbor <= len(old_lines) and 1 <= new_neighbor <= len(new_lines)):
                continue
            mapped_neighbor = mapping.get(old_neighbor)
            if mapped_neighbor == new_neighbor:
                score += 4 if distance == 1 else 2
            elif (
                old_lines[old_neighbor - 1]
                and old_lines[old_neighbor - 1] == new_lines[new_neighbor - 1]
                and old_frequency[old_lines[old_neighbor - 1]] == 1
                and new_frequency[new_lines[new_neighbor - 1]] == 1
            ):
                score += 2 if distance == 1 else 1
    return score


def _unique_mutual_best(
    scores: dict[tuple[int, int], int],
    old_candidates: list[int],
    new_candidates: list[int],
) -> dict[int, int]:
    def select(candidates: list[tuple[int, int]]) -> int | None:
        if not candidates:
            return None
        candidates.sort(key=lambda item: (-item[1], item[0]))
        if len(candidates) > 1 and candidates[0][1] == candidates[1][1]:
            return None
        return candidates[0][0]

    old_best: dict[int, int] = {}
    for old_number in old_candidates:
        chosen = select([
            (new_number, score)
            for (candidate_old, new_number), score in scores.items()
            if candidate_old == old_number
        ])
        if chosen is not None:
            old_best[old_number] = chosen

    new_best: dict[int, int] = {}
    for new_number in new_candidates:
        chosen = select([
            (old_number, score)
            for (old_number, candidate_new), score in scores.items()
            if candidate_new == new_number
        ])
        if chosen is not None:
            new_best[new_number] = chosen

    return {
        old_number: new_number
        for old_number, new_number in old_best.items()
        if new_best.get(new_number) == old_number
    }


@dataclass(frozen=True)
class FileScore:
    """How the tracker agrees with one XML ground-truth file."""

    name: str
    positive: int
    correct: int
    wrong: int
    missing: int
    same_text: int
    same_text_correct: int
    changed_text: int
    changed_text_correct: int
    deletions: int
    deletions_correct: int


@dataclass(frozen=True)
class MappingMismatch:
    """One ground-truth row the tracker did not reproduce."""

    name: str
    old_line: int
    gold_new_line: int
    predicted_new_line: int | None
    same_text: bool
    old_text: str
    gold_text: str


@dataclass(frozen=True)
class DatasetReport:
    """Aggregate line-tracking score for a directory of XML mappings."""

    files: tuple[FileScore, ...]
    mismatches: tuple[MappingMismatch, ...]

    @property
    def positive(self) -> int:
        return sum(item.positive for item in self.files)

    @property
    def correct(self) -> int:
        return sum(item.correct for item in self.files)

    @property
    def same_text(self) -> int:
        return sum(item.same_text for item in self.files)

    @property
    def same_text_correct(self) -> int:
        return sum(item.same_text_correct for item in self.files)

    @property
    def changed_text(self) -> int:
        return sum(item.changed_text for item in self.files)

    @property
    def changed_text_correct(self) -> int:
        return sum(item.changed_text_correct for item in self.files)

    @property
    def deletions(self) -> int:
        return sum(item.deletions for item in self.files)

    @property
    def deletions_correct(self) -> int:
        return sum(item.deletions_correct for item in self.files)


def score_dataset(mappings_dir: str | Path) -> DatasetReport:
    """Score the tracker against XML line mappings.

    Rows with ``newLine="-1"`` are treated as deletions. Rows with both line
    numbers positive are correspondences. The tracker only pairs equal
    normalized text, so a gold row whose text changed is expected to be missed.
    """
    directory = Path(mappings_dir)
    if not directory.is_dir():
        raise FileNotFoundError(f"Mapping directory does not exist: {directory}")

    file_scores: list[FileScore] = []
    mismatches: list[MappingMismatch] = []
    for mapping_file in sorted(directory.glob("*.xml")):
        file_scores.append(_score_mapping_file(mapping_file, mismatches))
    return DatasetReport(tuple(file_scores), tuple(mismatches))


def _score_mapping_file(mapping_file: Path, mismatches: list[MappingMismatch]) -> FileScore:
    root = ET.parse(mapping_file).getroot()
    if root.tag != "lineMapping":
        raise ValueError(f"Unexpected XML root <{root.tag}> in {mapping_file}")
    old_file = (mapping_file.parent / root.attrib["oldFile"]).resolve()
    new_file = (mapping_file.parent / root.attrib["newFile"]).resolve()
    old_lines = old_file.read_text(encoding="utf-8").splitlines()
    new_lines = new_file.read_text(encoding="utf-8").splitlines()
    mapping = track_lines(old_lines, new_lines)
    old_norm = [normalize_line(line) for line in old_lines]
    new_norm = [normalize_line(line) for line in new_lines]

    positive = correct = wrong = missing = 0
    same_text = same_text_correct = 0
    changed_text = changed_text_correct = 0
    deletions = deletions_correct = 0

    for element in root:
        if element.tag != "mapping":
            continue
        old_line = int(element.attrib["oldLine"])
        new_line = int(element.attrib["newLine"])
        if old_line < 1:
            continue
        if new_line < 1:
            deletions += 1
            if old_line not in mapping:
                deletions_correct += 1
            else:
                mismatches.append(MappingMismatch(
                    mapping_file.stem,
                    old_line,
                    new_line,
                    mapping[old_line],
                    False,
                    old_lines[old_line - 1].strip(),
                    "",
                ))
            continue

        positive += 1
        predicted = mapping.get(old_line)
        texts_match = old_norm[old_line - 1] == new_norm[new_line - 1] and bool(old_norm[old_line - 1])
        if texts_match:
            same_text += 1
        else:
            changed_text += 1
        if predicted == new_line:
            correct += 1
            if texts_match:
                same_text_correct += 1
            else:
                changed_text_correct += 1
        else:
            if predicted is None:
                missing += 1
            else:
                wrong += 1
            mismatches.append(MappingMismatch(
                mapping_file.stem,
                old_line,
                new_line,
                predicted,
                texts_match,
                old_lines[old_line - 1].strip(),
                new_lines[new_line - 1].strip(),
            ))

    return FileScore(
        mapping_file.stem,
        positive,
        correct,
        wrong,
        missing,
        same_text,
        same_text_correct,
        changed_text,
        changed_text_correct,
        deletions,
        deletions_correct,
    )


def render_dataset_report(report: DatasetReport) -> str:
    """Render a dataset score as a Markdown table."""
    lines = [
        "# Line-tracking score against the project dataset",
        "",
        "The tracker pairs lines with the same normalized text and can follow reordered lines.",
        "Gold rows whose text changed are listed separately because this tracker does not pair edited lines.",
        "",
        "| File | Positive gold | Correct | Wrong | Missing | Same text correct | Changed text correct | Deletions correct |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in report.files:
        lines.append(
            f"| {item.name} | {item.positive} | {item.correct} | {item.wrong} | {item.missing} "
            f"| {item.same_text_correct}/{item.same_text} | {item.changed_text_correct}/{item.changed_text} "
            f"| {item.deletions_correct}/{item.deletions} |"
        )
    lines.append(
        f"| **Total** | {report.positive} | {report.correct} | "
        f"{sum(item.wrong for item in report.files)} | {sum(item.missing for item in report.files)} "
        f"| {report.same_text_correct}/{report.same_text} | {report.changed_text_correct}/{report.changed_text} "
        f"| {report.deletions_correct}/{report.deletions} |"
    )
    lines.append("")
    return "\n".join(lines)
