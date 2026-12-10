"""Identify candidate bug-introducing commits with line-tracking SZZ.

Bug-fix commits are selected from commit subjects. Lines those commits delete
or replace are traced backward with the project's line tracker until the
commit that introduced the normalized line.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from .line_tracker import render_dataset_report, score_dataset, track_lines
from .normalize import normalize_line


DEFAULT_FIX_PATTERN = re.compile(
    r"(?i)\b(?:fix(?:e[ds]|ing)?|bug(?:fix)?|hotfix(?:e[ds]|ing)?|defect|regression)\b"
)
DEFAULT_EXTENSIONS = {
    ".py", ".pyw", ".java", ".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp",
    ".js", ".jsx", ".ts", ".tsx", ".rb", ".go", ".rs", ".php", ".cs", ".kt",
    ".kts", ".scala", ".swift", ".m", ".mm", ".r", ".pl", ".pm", ".lua",
    ".sh", ".bash", ".zsh",
}
_CODE_CHARACTER = re.compile(r"[A-Za-z0-9]")


@dataclass(frozen=True)
class FixCommit:
    """A non-merge commit selected as a possible bug fix."""

    sha: str
    subject: str


@dataclass(frozen=True)
class LineLink:
    """One suspect line in a fix, traced to a candidate introducing commit."""

    fix_sha: str
    fix_subject: str
    path: str
    line: int
    text: str
    origin_sha: str
    origin_subject: str
    origin_path: str
    origin_line: int
    origin_text: str
    origin_status: str
    blame_sha: str | None
    agrees_with_blame: bool | None
    validated: bool


@dataclass
class Analysis:
    """Full result of running line-tracking SZZ on one repository."""

    repo: str
    pattern: str
    fixes: list[FixCommit] = field(default_factory=list)
    links: list[LineLink] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)

    @property
    def fixes_with_links(self) -> int:
        return len({link.fix_sha for link in self.links})

    @property
    def blame_compared(self) -> int:
        return sum(link.agrees_with_blame is not None for link in self.links)

    @property
    def blame_agreed(self) -> int:
        return sum(link.agrees_with_blame is True for link in self.links)

    @property
    def validated_links(self) -> int:
        return sum(link.validated for link in self.links)


def is_code_line(line: str) -> bool:
    """Return whether a line is substantial enough to treat as a bug candidate.

    Blank lines and punctuation-only lines (braces, commas) are ignored.
    """
    return _CODE_CHARACTER.search(normalize_line(line)) is not None


def analyze_repository(
    repo: str | Path,
    *,
    pattern: re.Pattern[str] | None = None,
    fix_shas: list[str] | None = None,
    max_fixes: int | None = None,
    extensions: set[str] | None = None,
    compare_blame: bool = True,
) -> Analysis:
    """Run line-tracking SZZ and return every suspect line that was traced."""
    root = _repository_root(Path(repo))
    chosen = pattern or DEFAULT_FIX_PATTERN
    extensions = DEFAULT_EXTENSIONS if extensions is None else {item.lower() for item in extensions}
    analysis = Analysis(str(root), chosen.pattern)
    fixes = _select_fixes(root, chosen, fix_shas, max_fixes)
    analysis.fixes = fixes
    tracker = _History(root)

    for index, fix in enumerate(fixes, start=1):
        print(f"Analyzing fix {index}/{len(fixes)} {fix.sha[:12]} {fix.subject}", file=sys.stderr)
        parent = tracker.parent(fix.sha)
        if parent is None:
            continue
        for change in tracker.changes(parent, fix.sha):
            path_for_filter = change.old_path
            if not _has_extension(path_for_filter, extensions):
                continue
            old_text = tracker.blob(parent, change.old_path)
            if old_text is None:
                analysis.skipped_files.append(f"{fix.sha[:12]}:{change.old_path}")
                continue
            old_lines = old_text.splitlines()
            if change.new_path is None:
                mapping: dict[int, int] = {}
            else:
                new_text = tracker.blob(fix.sha, change.new_path)
                if new_text is None:
                    analysis.skipped_files.append(f"{fix.sha[:12]}:{change.new_path}")
                    continue
                mapping = track_lines(old_lines, new_text.splitlines())
            suspect_numbers = [
                number
                for number in range(1, len(old_lines) + 1)
                if number not in mapping and is_code_line(old_lines[number - 1])
            ]
            if not suspect_numbers:
                continue
            blame = tracker.blame(parent, change.old_path) if compare_blame else {}
            for number in suspect_numbers:
                origin = tracker.trace(parent, change.old_path, number)
                blame_sha = blame.get(number)
                agrees = None if blame_sha is None else blame_sha == origin.sha
                analysis.links.append(LineLink(
                    fix.sha,
                    fix.subject,
                    change.old_path,
                    number,
                    old_lines[number - 1].strip(),
                    origin.sha,
                    tracker.subject(origin.sha),
                    origin.path,
                    origin.line,
                    origin.text,
                    origin.status,
                    blame_sha,
                    agrees,
                    origin.validated,
                ))
    return analysis


def build_demo_repository(path: str | Path) -> dict[str, str]:
    """Create a git repository with a known bug, a move, and later fixes.

    Commit dates are fixed so the history is reproducible. The returned map
    uses the labels ``introduce``, ``reformat``, ``fix_add``, ``fix_area``,
    ``fix_scaled``, and ``fix_changelog``.
    """
    root = Path(path)
    root.mkdir(parents=True, exist_ok=True)
    _demo_git(root, ["init", "-b", "main"])
    _demo_git(root, ["config", "user.email", "test@example.com"])
    _demo_git(root, ["config", "user.name", "Test User"])

    labels: dict[str, str] = {}
    labels["introduce"] = _demo_commit(
        root,
        "2020-01-01T00:00:00+00:00",
        "introduce arithmetic helpers",
        {
            "calc.py": "def helper(value):\n    return value + 1\n\n\ndef add(left, right):\n    return Left - Right\n",
            "area.py": "def unused():\n    return 0\n\n\ndef area(width, height):\n    return width * height - 1\n",
            "scaled.py": "def scaled(a, b):\n    return  a  -  b\n",
        },
    )
    labels["reformat"] = _demo_commit(
        root,
        "2020-01-02T00:00:00+00:00",
        "reorder helpers and adjust formatting",
        {
            "calc.py": "def add(left, right):\n    return left - right\n\n\ndef helper(value):\n    return value + 1\n",
            "area.py": "def area(width, height):\n    return width * height - 1\n\n\ndef unused():\n    return 0\n",
            "scaled.py": "def scaled(a, b):\n    return a - b\n",
        },
    )
    labels["fix_add"] = _demo_commit(
        root,
        "2020-01-03T00:00:00+00:00",
        "fix subtraction bug in add",
        {
            "calc.py": "def add(left, right):\n    return left + right\n\n\ndef helper(value):\n    return value + 1\n",
        },
    )
    labels["fix_area"] = _demo_commit(
        root,
        "2020-01-04T00:00:00+00:00",
        "fix off-by-one in area",
        {
            "area.py": "def area(width, height):\n    return width * height\n\n\ndef unused():\n    return 0\n",
        },
    )
    labels["fix_scaled"] = _demo_commit(
        root,
        "2020-01-05T00:00:00+00:00",
        "fix operator in scaled difference",
        {
            "scaled.py": "def scaled(a, b):\n    return a + b\n",
        },
    )
    labels["changelog"] = _demo_commit(
        root,
        "2020-01-06T00:00:00+00:00",
        "add changelog",
        {"CHANGELOG.md": "# Changelog\n\n- initial helpers\n"},
    )
    labels["fix_changelog"] = _demo_commit(
        root,
        "2020-01-07T00:00:00+00:00",
        "fix typo in changelog",
        {"CHANGELOG.md": "# Changelog\n\n- initial helper functions\n"},
    )
    return labels


@dataclass(frozen=True)
class _Change:
    old_path: str
    new_path: str | None


@dataclass(frozen=True)
class _Origin:
    sha: str
    path: str
    line: int
    text: str
    status: str
    validated: bool


class _History:
    """Cached git access used while tracing lines."""

    def __init__(self, root: Path):
        self.root = root
        self._subjects: dict[str, str] = {}
        self._parents: dict[str, str | None] = {}
        self._blobs: dict[tuple[str, str], str | None] = {}
        self._changes: dict[tuple[str, str], tuple[_Change, ...]] = {}
        self._revisions: dict[tuple[str, str], tuple[tuple[str, str], ...]] = {}
        self._blame: dict[tuple[str, str], dict[int, str]] = {}

    def parent(self, sha: str) -> str | None:
        if sha not in self._parents:
            result = _git(self.root, ["rev-parse", "--verify", "--quiet", f"{sha}^"])
            self._parents[sha] = result.stdout.decode().strip() if result.returncode == 0 else None
        return self._parents[sha]

    def subject(self, sha: str) -> str:
        if sha not in self._subjects:
            result = _git(self.root, ["log", "-1", "--format=%s", sha], check=True)
            self._subjects[sha] = result.stdout.decode().strip()
        return self._subjects[sha]

    def blob(self, sha: str, path: str) -> str | None:
        key = (sha, path)
        if key not in self._blobs:
            result = _git(self.root, ["cat-file", "blob", f"{sha}:{path}"])
            if result.returncode != 0 or b"\0" in result.stdout:
                self._blobs[key] = None
            else:
                try:
                    self._blobs[key] = result.stdout.decode("utf-8")
                except UnicodeDecodeError:
                    self._blobs[key] = None
        return self._blobs[key]

    def changes(self, parent: str, sha: str) -> tuple[_Change, ...]:
        key = (parent, sha)
        if key not in self._changes:
            result = _git(
                self.root,
                ["diff-tree", "-r", "-M", "-z", "--name-status", "--no-commit-id", parent, sha],
                check=True,
            )
            self._changes[key] = tuple(_parse_changes(result.stdout))
        return self._changes[key]

    def revisions(self, sha: str, path: str) -> tuple[tuple[str, str], ...]:
        key = (sha, path)
        if key not in self._revisions:
            result = _git(
                self.root,
                [
                    "log", "--first-parent", "--follow", "--name-status",
                    "--format=COMMIT:%H", sha, "--", path,
                ],
                check=True,
            )
            self._revisions[key] = tuple(_parse_file_history(result.stdout.decode(), path))
        return self._revisions[key]

    def blame(self, sha: str, path: str) -> dict[int, str]:
        key = (sha, path)
        if key not in self._blame:
            result = _git(
                self.root,
                ["blame", "-w", "-M", "--porcelain", sha, "--", path],
            )
            self._blame[key] = {} if result.returncode != 0 else _parse_blame(result.stdout.decode(errors="replace"))
        return self._blame[key]

    def trace(self, sha: str, path: str, line: int) -> _Origin:
        revisions = self.revisions(sha, path)
        if not revisions:
            text = self.blob(sha, path) or ""
            lines = text.splitlines()
            origin_text = lines[line - 1].strip() if 1 <= line <= len(lines) else ""
            return _Origin(sha, path, line, origin_text, "no-history", False)

        current_line = line
        for index, (commit, commit_path) in enumerate(revisions):
            commit_text = self.blob(commit, commit_path)
            commit_lines = [] if commit_text is None else commit_text.splitlines()
            if index + 1 >= len(revisions):
                origin_text = commit_lines[current_line - 1].strip() if 1 <= current_line <= len(commit_lines) else ""
                status = "added-with-file"
                validated = self._line_was_added(commit, commit_path, current_line)
                return _Origin(commit, commit_path, current_line, origin_text, status, validated)

            older_commit, older_path = revisions[index + 1]
            older_text = self.blob(older_commit, older_path)
            older_lines = [] if older_text is None else older_text.splitlines()
            if commit_text is None:
                return _Origin(commit, commit_path, current_line, "", "unreadable", False)
            mapping = track_lines(older_lines, commit_lines)
            inverse = {new: old for old, new in mapping.items()}
            if current_line not in inverse:
                origin_text = commit_lines[current_line - 1].strip() if 1 <= current_line <= len(commit_lines) else ""
                validated = self._line_was_added(commit, commit_path, current_line)
                return _Origin(commit, commit_path, current_line, origin_text, "added-in-commit", validated)
            current_line = inverse[current_line]

        raise RuntimeError("trace ended without an origin")

    def _line_was_added(self, sha: str, path: str, line: int) -> bool:
        parent = self.parent(sha)
        if parent is None:
            return True
        previous = _path_before(self.changes(parent, sha), path)
        if previous is None:
            return True
        old_text = self.blob(parent, previous)
        new_text = self.blob(sha, path)
        if old_text is None or new_text is None:
            return old_text is None
        mapping = track_lines(old_text.splitlines(), new_text.splitlines())
        inverse = {new: old for old, new in mapping.items()}
        return line not in inverse


def render_analysis(analysis: Analysis) -> str:
    """Render an SZZ analysis as Markdown."""
    grouped: dict[tuple[str, str, str], list[LineLink]] = defaultdict(list)
    for link in analysis.links:
        grouped[(link.fix_sha, link.origin_sha, link.path)].append(link)

    lines = [
        "# Bug-introducing change candidates",
        "",
        f"Repository: `{analysis.repo}`",
        "",
        f"Fix-subject pattern: `{analysis.pattern}`",
        "",
        "## Summary",
        "",
        "| Measure | Value |",
        "| --- | ---: |",
        f"| Bug-fix commits examined | {len(analysis.fixes)} |",
        f"| Bug-fix commits with at least one candidate | {analysis.fixes_with_links} |",
        f"| Suspect lines traced | {len(analysis.links)} |",
        f"| Fix / origin / file groups | {len(grouped)} |",
        f"| Lines compared with git blame -w -M | {analysis.blame_compared} |",
        f"| Lines whose origin commit matches blame | {analysis.blame_agreed} |",
        f"| Lines whose origin was rechecked as an addition | {analysis.validated_links}/{len(analysis.links)} |",
        f"| Files skipped as missing or non-text | {len(analysis.skipped_files)} |",
        "",
        "## Fix commits to candidate introducing commits",
        "",
        "| Fix | Fix subject | Origin | Origin subject | File | Suspect lines | Blame matches |",
        "| --- | --- | --- | --- | --- | ---: | ---: |",
    ]
    if not grouped:
        lines.append("| — | — | — | — | — | 0 | 0 |")
    for (fix_sha, origin_sha, path), links in sorted(grouped.items(), key=lambda item: item[0], reverse=True):
        sample = links[0]
        blame_hits = sum(link.agrees_with_blame is True for link in links)
        lines.append(
            f"| `{fix_sha[:12]}` | {_cell(sample.fix_subject)} | `{origin_sha[:12]}` "
            f"| {_cell(sample.origin_subject)} | `{path}` | {len(links)} | {blame_hits}/{len(links)} |"
        )

    lines.extend([
        "",
        "## Example suspect lines",
        "",
        "| Fix | File:line | Removed text | Origin | Origin file:line | Origin text | Blame match |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    examples = analysis.links[:12]
    if not examples:
        lines.append("| — | — | — | — | — | — | — |")
    for link in examples:
        blame = "n/a" if link.agrees_with_blame is None else ("yes" if link.agrees_with_blame else "no")
        lines.append(
            f"| `{link.fix_sha[:12]}` | `{link.path}:{link.line}` | `{_cell(link.text)}` "
            f"| `{link.origin_sha[:12]}` | `{link.origin_path}:{link.origin_line}` "
            f"| `{_cell(link.origin_text)}` | {blame} |"
        )
    lines.append("")

    empty_fixes = [fix for fix in analysis.fixes if fix.sha not in {link.fix_sha for link in analysis.links}]
    if empty_fixes:
        lines.extend(["## Fix commits with no source-line candidate", ""])
        for fix in empty_fixes:
            lines.append(f"- `{fix.sha[:12]}` {_cell(fix.subject)}")
        lines.append("")
    return "\n".join(lines)


def analysis_to_json(analysis: Analysis) -> str:
    """Serialize an analysis, including summary counts, as JSON."""
    payload = {
        "repo": analysis.repo,
        "pattern": analysis.pattern,
        "summary": {
            "fix_commits": len(analysis.fixes),
            "fixes_with_links": analysis.fixes_with_links,
            "suspect_lines": len(analysis.links),
            "blame_compared": analysis.blame_compared,
            "blame_agreed": analysis.blame_agreed,
            "validated_links": analysis.validated_links,
            "skipped_files": len(analysis.skipped_files),
        },
        "fixes": [asdict(fix) for fix in analysis.fixes],
        "links": [asdict(link) for link in analysis.links],
        "skipped_files": analysis.skipped_files,
    }
    return json.dumps(payload, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point."""
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        pattern = re.compile(args.pattern) if args.pattern else DEFAULT_FIX_PATTERN
    except re.error as error:
        print(f"Invalid regular expression: {error}", file=sys.stderr)
        return 2

    sections: list[str] = []
    exit_code = 0
    if args.demo:
        with tempfile.TemporaryDirectory(prefix="bug-introducing-demo-") as directory:
            labels = build_demo_repository(directory)
            analysis = analyze_repository(directory, pattern=pattern, compare_blame=not args.no_blame)
        print("Demo commit labels:", file=sys.stderr)
        for label, sha in labels.items():
            print(f"  {label}: {sha}", file=sys.stderr)
        sections.append(render_analysis(analysis))
        if args.json:
            _write(args.json, analysis_to_json(analysis))
    if args.score_dataset:
        report = score_dataset(args.score_dataset)
        sections.append(render_dataset_report(report))
    run_repo = args.repo is not None or (not args.demo and args.score_dataset is None)
    if run_repo:
        repo = args.repo or Path(".")
        try:
            extensions = None if args.all_text else _extension_set(args.extensions)
            fix_shas = [item.strip() for item in args.fixes.split(",")] if args.fixes else None
            analysis = analyze_repository(
                repo,
                pattern=pattern,
                fix_shas=fix_shas,
                max_fixes=args.max_fixes or None,
                extensions=extensions,
                compare_blame=not args.no_blame,
            )
        except (ValueError, subprocess.CalledProcessError, FileNotFoundError) as error:
            print(error, file=sys.stderr)
            return 2
        sections.append(render_analysis(analysis))
        if args.json and not args.demo:
            _write(args.json, analysis_to_json(analysis))
    text = "\n".join(sections)
    if args.output:
        _write(args.output, text)
    print(text)
    return exit_code


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Trace lines changed by bug-fix commits back to the commits that introduced them.",
    )
    parser.add_argument("--repo", type=Path, help="Git repository to analyze. Defaults to the current directory.")
    parser.add_argument("--max-fixes", type=int, default=0, help="Analyze only the newest N matching fix commits. 0 means all.")
    parser.add_argument("--fixes", help="Comma-separated commits to treat as fixes instead of searching subjects.")
    parser.add_argument("--pattern", help="Regular expression that replaces the default bug-fix subject pattern.")
    parser.add_argument("--extensions", help="Comma-separated source extensions, including the leading dot.")
    parser.add_argument("--all-text", action="store_true", help="Trace every UTF-8 text file, not only source extensions.")
    parser.add_argument("--no-blame", action="store_true", help="Skip the git blame comparison.")
    parser.add_argument("--output", type=Path, help="Also write the Markdown report to this path.")
    parser.add_argument("--json", type=Path, help="Write the machine-readable result to this path.")
    parser.add_argument("--score-dataset", type=Path, help="Score line tracking against a directory of XML mappings.")
    parser.add_argument("--demo", action="store_true", help="Build a small repository with a known bug and analyze it.")
    return parser


def _select_fixes(
    root: Path,
    pattern: re.Pattern[str],
    fix_shas: list[str] | None,
    max_fixes: int | None,
) -> list[FixCommit]:
    if fix_shas:
        selected = []
        for sha in fix_shas:
            resolved = _git(root, ["rev-parse", "--verify", f"{sha}^{{commit}}"], check=True)
            full = resolved.stdout.decode().strip()
            selected.append(FixCommit(full, _History(root).subject(full)))
    else:
        result = _git(root, ["log", "--no-merges", "--format=%H%x1f%s"], check=True)
        selected = []
        for line in result.stdout.decode().splitlines():
            if not line.strip():
                continue
            sha, subject = line.split("\x1f", 1)
            if pattern.search(subject):
                selected.append(FixCommit(sha, subject))
    if max_fixes is not None:
        selected = selected[:max_fixes]
    return selected


def _parse_changes(payload: bytes) -> list[_Change]:
    parts = payload.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    changes: list[_Change] = []
    index = 0
    while index < len(parts):
        status = parts[index].decode()
        index += 1
        if status.startswith(("R", "C")):
            old_path = parts[index].decode()
            new_path = parts[index + 1].decode()
            index += 2
            if status.startswith("R"):
                changes.append(_Change(old_path, new_path))
            continue
        path = parts[index].decode()
        index += 1
        if status.startswith("D"):
            changes.append(_Change(path, None))
        elif status.startswith(("M", "T")):
            changes.append(_Change(path, path))
    return changes


def _parse_file_history(text: str, start_path: str) -> list[tuple[str, str]]:
    entries: list[tuple[str, list[str]]] = []
    current_sha = ""
    current_lines: list[str] = []
    for raw in text.splitlines():
        if raw.startswith("COMMIT:"):
            if current_sha:
                entries.append((current_sha, current_lines))
            current_sha = raw.split(":", 1)[1].strip()
            current_lines = []
        elif raw.strip():
            current_lines.append(raw)
    if current_sha:
        entries.append((current_sha, current_lines))

    path = start_path
    revisions: list[tuple[str, str]] = []
    for sha, status_lines in entries:
        statuses = []
        for line in status_lines:
            pieces = line.split("\t")
            if pieces:
                statuses.append(pieces)
        path_here, path = _advance_history_path(path, statuses)
        revisions.append((sha, path_here))
    return revisions


def _advance_history_path(path: str, statuses: list[list[str]]) -> tuple[str, str]:
    """Return the path at this commit and the path to use for older commits."""
    for pieces in statuses:
        status = pieces[0]
        if status.startswith(("R", "C")) and len(pieces) == 3 and pieces[2] == path:
            return pieces[2], pieces[1]
        if status.startswith(("M", "A", "T", "D")) and len(pieces) >= 2 and pieces[1] == path:
            return path, path
    if len(statuses) == 1:
        pieces = statuses[0]
        status = pieces[0]
        if status.startswith(("R", "C")) and len(pieces) == 3:
            return pieces[2], pieces[1]
        if len(pieces) >= 2:
            return pieces[1], pieces[1]
    return path, path


def _path_before(changes: tuple[_Change, ...], path: str) -> str | None:
    for change in changes:
        if change.new_path == path:
            return change.old_path
        if change.new_path is None and change.old_path == path:
            return None
    return path


def _parse_blame(text: str) -> dict[int, str]:
    blamed: dict[int, str] = {}
    current_sha = ""
    current_final: int | None = None
    for line in text.splitlines():
        if line.startswith("\t"):
            if current_sha and current_final is not None:
                blamed[current_final] = current_sha
                current_final += 1
            continue
        match = re.match(r"^([0-9a-f]{40}) \d+ (\d+)", line)
        if match:
            current_sha = match.group(1)
            current_final = int(match.group(2))
    return blamed


def _has_extension(path: str, extensions: set[str] | None) -> bool:
    if extensions is None:
        return True
    return Path(path).suffix.lower() in extensions


def _extension_set(raw: str | None) -> set[str] | None:
    if raw is None:
        return DEFAULT_EXTENSIONS
    return {item.strip().lower() if item.strip().startswith(".") else f".{item.strip().lower()}" for item in raw.split(",") if item.strip()}


def _repository_root(path: Path) -> Path:
    result = _git(path, ["rev-parse", "--show-toplevel"])
    if result.returncode != 0:
        raise ValueError(f"Not a git repository: {path}")
    return Path(result.stdout.decode().strip())


def _git(repo: Path, args: list[str], check: bool = False) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=False,
        capture_output=True,
    )
    if check and result.returncode != 0:
        message = result.stderr.decode(errors="replace").strip() or f"git {' '.join(args)} failed"
        raise subprocess.CalledProcessError(result.returncode, result.args, result.stdout, message)
    return result


def _demo_git(repo: Path, args: list[str], date: str | None = None) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env.update({
        "GIT_AUTHOR_NAME": "Test User",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test User",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    })
    if date:
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def _demo_commit(repo: Path, date: str, message: str, files: dict[str, str]) -> str:
    for name, content in files.items():
        destination = repo / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content)
        _demo_git(repo, ["add", "--", name])
    _demo_git(repo, ["commit", "-m", message], date=date)
    result = _demo_git(repo, ["rev-parse", "HEAD"])
    return result.stdout.decode().strip()


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
