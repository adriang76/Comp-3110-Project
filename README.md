# Comp-3110-Project
A Language-Independent Approach for Tracking Source Code Lines

## Setup

Python 3.10 or newer and git are required. No third-party packages are installed.

Run the tests from the repository root. Use `python3` when `python` is not installed:

```bash
python3 -m unittest discover -s tests
```

## Bonus: identifying bug-introducing changes

`src/main/bug_introducing.py` selects bug-fix commits and traces the lines they delete or replace back through history with `src/main/line_tracker.py`. The tracker normalizes lines with `normalize_line` before matching, so a later case or whitespace edit does not hide the commit that introduced the line. Reordered lines are followed when their normalized text is unique, or when neighboring lines make a duplicate unambiguous.

Analyze a repository:

```bash
python3 -m src.main.bug_introducing --repo /path/to/repo --output results/bug_introducing.md --json results/bug_introducing.json
```

Useful options:

- `--max-fixes N` limits the run to the newest N matching commits.
- `--fixes SHA,SHA` analyzes those commits instead of searching commit subjects.
- `--pattern REGEX` replaces the default subject pattern (`fix`, `bug`, `hotfix`, `defect`, `regression`).
- `--extensions .py,.java` overrides the default source extensions.
- `--all-text` includes every UTF-8 text file.
- `--no-blame` skips the `git blame -w -M` comparison.
- `--demo` builds a small repository with a known bug and prints the trace.
- `--score-dataset dataset/mappings` scores the line tracker against the checked-in XML mappings.

The demo and the dataset score:

```bash
python3 -m src.main.bug_introducing --demo
python3 -m src.main.bug_introducing --score-dataset dataset/mappings
```

The write-up for the bonus task is `docs/bonus_bug_introducing_changes.md`.

