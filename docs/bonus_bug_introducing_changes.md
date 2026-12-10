# 9. Identification of Bug-Introducing Changes

This section describes a line-tracking version of the SZZ idea: find commits that look like bug fixes, take the source lines those commits remove, and follow each line backward until the commit that introduced it. The follower is the project's line tracker (`src/main/line_tracker.py`), which compares lines after `normalize_line` from `src/main/normalize.py`.

`feature/bonus-task` started at `808a44d` ("Add line-tracking dataset with 77 verified mappings"), the same commit as `upstream/main` on `adriang76/Comp-3110-Project`. No merge from upstream was required. This copy did not contain commits that were missing from upstream. Before that dataset commit was on this remote, local `main` was at `72f0314`.

## Approach

The method has three stages.

1. **Select bug-fix commits.** Every non-merge commit whose subject matches a bug-fix pattern is treated as a possible fix. The default pattern matches `fix`, `fixes`, `fixed`, `fixing`, `bug`, `bugfix`, `hotfix`, `defect`, and `regression` as whole words. Merge commits are skipped. A caller can pass explicit commit ids instead of the pattern.

2. **Collect suspect lines with the line tracker.** For each fix, the tracker compares the file before the fix with the file after the fix. A line from the parent revision is suspect when it has no partner in the fix and, after normalization, still contains a letter or digit. Those are the lines the fix deleted or replaced. Blank lines and punctuation-only lines such as `}` are left out. A line that only changed case or the length of a whitespace run still matches, so a cosmetic edit of that kind does not become a suspect line.

3. **Trace each suspect line to the commit that introduced it.** The file's first-parent history, including renames reported by `git log --follow`, is walked from newest to oldest. At each step the tracker maps the older revision onto the newer one. While the suspect line maps to an older line, the walk continues. The walk stops at the first revision where the line has no older partner. That revision is the candidate bug-introducing commit. Each candidate is checked again by mapping the origin commit to its own parent, and is compared with `git blame -w -M` on the parent of the fix.

```mermaid
flowchart TD
    history[Git history] --> fixes[Select non-merge commits with a bug-fix subject]
    fixes --> track[Line-track the parent revision against the fix]
    track --> suspects[Suspect lines: code lines present before the fix and absent after it]
    suspects --> walk[Walk older revisions of the same file]
    walk --> mapped{Does the normalized line map onto the older revision?}
    mapped -->|yes, including moves and case changes| walk
    mapped -->|no| origin[This revision introduced the line]
    origin --> candidate[Candidate bug-introducing commit]
    candidate --> blame[Compare the candidate with git blame -w -M]
```

## How the approach uses line tracking

`track_lines` normalizes both versions with `normalize_line`, then builds a one-to-one map from old line numbers to new line numbers.

- `difflib.SequenceMatcher` (`autojunk=False`) pairs lines whose normalized text is equal and whose order is preserved. Blank lines are not used as anchors.
- A line that appears once on each side and was left unmatched is paired even if it moved.
- A repeated line, such as `}`, is paired only when the neighboring lines give it a unique mutual context. Otherwise it stays unmatched.

Because the map is built from normalized text, `return Left - Right` and `return left - right` are the same line, and `return  a  -  b` is the same line as `return a - b`. Inserting a space around an operator is a different line: `return a-b` does not match `return a - b`, since the normalizer collapses repeated whitespace and does not delete spaces that were absent. String and character literals keep their original case, so `print("Hello")` does not match `print("hello")`.

SZZ uses that map in both directions. On the fix itself, unmatched parent lines are the lines the fix removed. On the walk backward, the inverse map is how a removed line is recognized in an older revision after a move, a rename, or a case-only edit. The candidate is the commit that added the normalized text the fix later removed.

### Controlled example

`python3 -m src.main.bug_introducing --demo` builds a repository with fixed author dates, so the commit ids below are reproducible. The introducing commit is `6bda34156a9718f6d38accab4304d7d2c41ff0dd` ("introduce arithmetic helpers"). The next commit, `392c6bae22708d80a38bf4cf5ce4cee770ecab9d`, reorders functions and changes case and whitespace. Later commits fix the bugs.

`calc.py` is introduced as:

```python
def helper(value):
    return value + 1


def add(left, right):
    return Left - Right
```

The reformat moves `add` above `helper` and lowercases the return line to `return left - right`. The fix `587519ea0ae218051e8837ef441f8cc09025237c` ("fix subtraction bug in add") replaces that line with `return left + right`.

The suspect line in the parent of the fix is `calc.py:2`, `return left - right`. The tracker follows it through the reorder and the case change to `calc.py:6`, `return Left - Right`, in `6bda341`. `git blame -w -M` stops at the reformat, because `-w` ignores whitespace and still sees the case change as a new line. The line tracker and blame disagree here, and the tracker is the one that reaches the commit that added the subtraction.

`area.py` only moves `return width * height - 1`. The fix `1ee4834843dc0d9ba4f9b2bf4943bf3369ff4ae6` deletes the `- 1`. The tracker and blame both report `6bda341`, where the line is line 6. `scaled.py` changes `return  a  -  b` to `return a - b` and is later fixed by `5fcddb80f7bc3f01b4ecc827ca3229c7ee65b30c`. Normalization treats the whitespace run as the same line, and blame `-w` agrees. A changelog commit whose subject is "fix typo in changelog" is selected as a fix and produces no source candidate, because `CHANGELOG.md` is outside the source-extension set.

| Fix | Subject | File and removed line | Origin | Blame agrees |
| --- | --- | --- | --- | --- |
| `587519ea0ae2` | fix subtraction bug in add | `calc.py:2` `return left - right` | `6bda34156a97` `calc.py:6` `return Left - Right` | no |
| `1ee4834843dc` | fix off-by-one in area | `area.py:2` `return width * height - 1` | `6bda34156a97` `area.py:6` same text | yes |
| `5fcddb80f7bc` | fix operator in scaled difference | `scaled.py:2` `return a - b` | `6bda34156a97` `scaled.py:2` `return  a  -  b` | yes |

All three origins were rechecked as additions. The unit test `tests/test_bug_introducing.py` asserts these relationships, including a rename from `old_name.py` to `new_name.py`.

## How the approach was demonstrated and evaluated

Four runs were used. Commands were executed from the repository root with Python 3.12.3 and git 2.43.0.

1. **Unit tests**, including the existing normalization tests:

   ```bash
   python3 -m unittest discover -s tests
   ```

   19 tests passed. The discovery run also imports the existing `tests/test_file.py` script, which prints its normalization samples and does not define a test case.

2. **The checked-in line-mapping dataset** (77 XML rows):

   ```bash
   python3 -m src.main.bug_introducing --score-dataset dataset/mappings
   ```

   A positive gold row is correct when the tracker maps that old line to the annotated new line. A `newLine="-1"` row is correct when the old line is left unmatched. Rows whose normalized text changed are counted separately, because this tracker only pairs equal normalized text.

3. **This repository's own history** at `808a44d`:

   ```bash
   python3 -m src.main.bug_introducing --repo .
   ```

   The six commit subjects are "Add line-tracking dataset with 77 verified mappings", "added main.py", "Implemented the source code for the normalization function and tests", "Add project directory structure", "Initialize project structure", and "Initial commit". None match the bug-fix pattern, so the run reports zero fix commits and zero candidates.

4. **A public project with real fix commits.** [pallets/itsdangerous](https://github.com/pallets/itsdangerous) was cloned and analyzed at `672971d66a2ef9f85151e53283113f33d642dabd` ("Merge branch 'stable'", 2025-06-14). The command finished in about 12 seconds:

   ```bash
   git clone https://github.com/pallets/itsdangerous.git
   git -C itsdangerous checkout 672971d66a2ef9f85151e53283113f33d642dabd
   python3 -m src.main.bug_introducing --repo itsdangerous \
     --output results/itsdangerous_bug_introducing.md \
     --json results/itsdangerous_bug_introducing.json
   ```

   An independent count of `git log --no-merges --format=%s` with the same regular expression also returned 44 subjects. The saved Markdown and JSON are the output of that run.

Accuracy against a labeled bug dataset was measured on the demo repository, where the introducing commit is known. On itsdangerous, every candidate was checked mechanically in two ways: the origin commit really adds the normalized line, and the origin commit is compared with `git blame -w -M`. A sample of those results was then read in the diffs.

## Results and limitations

### Line tracker against the 77 mappings

| File | Positive gold | Correct | Wrong | Missing | Same text | Changed text | Deletions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ValidAnagram | 10 | 6 | 0 | 4 | 6/6 | 0/4 | 0/0 |
| calculator | 14 | 11 | 2 | 1 | 11/13 | 0/1 | 0/0 |
| counter | 12 | 8 | 3 | 1 | 8/11 | 0/1 | 0/0 |
| mincostclimbingstairs | 17 | 12 | 0 | 5 | 12/15 | 0/2 | 3/5 |
| perfectsquares | 19 | 13 | 0 | 6 | 13/13 | 0/6 | 0/0 |
| **Total** | **72** | **50** | **5** | **17** | **50/58** | **0/14** | **3/5** |

The 72 positive rows and 5 deletion rows are the 77 mappings. All 14 rows whose text actually changed were missed, which is the tracker's exact-match rule. Examples are `count++` to `count += 1`, `return multiply(value, value);` to `return value * value;`, and `for i in range(len(s)):` to `for char in s:`.

Of the 58 rows whose normalized text is unchanged, 50 are correct. The 8 misses are duplicate delimiters: five `}` lines mapped to the wrong brace, two `}` lines left unmatched, and one `else{` left unmatched (`mincostclimbingstairs` old line 18). The two deletion misses are the same kind of line (`}` and `else{`) paired with a similar delimiter that remained. Distinct statements that kept their normalized text, including the moved calculator methods and the swapped `return dp[...]` lines in `mincostclimbingstairs`, were mapped correctly. `tests/test_line_tracker.py` locks these counts.

### Demo repository, where the introducing commit is known

| Measure | Value |
| --- | ---: |
| Bug-fix commits examined | 4 |
| Fixes with a source candidate | 3 |
| Suspect lines | 3 |
| Lines traced to the known introducing commit | 3/3 |
| Lines matching `git blame -w -M` | 2/3 |
| Origins rechecked as additions | 3/3 |

The single blame disagreement is the case change in `calc.py`, described above. The move and the whitespace-run edit agree with blame. The changelog typo is the fix with no source candidate.

### itsdangerous at `672971d`

| Measure | Value |
| --- | ---: |
| Bug-fix commits examined | 44 |
| Bug-fix commits with at least one candidate | 31 |
| Bug-fix commits with no source candidate | 13 |
| Suspect lines traced | 187 |
| Fix / origin / file groups | 69 |
| Distinct origin commits | 37 |
| Lines compared with `git blame -w -M` | 187 |
| Lines whose origin matches blame | 174 |
| Origins rechecked as additions | 187/187 |
| Files skipped as missing or non-text | 0 |

174 of 187 lines agree with blame. Every origin passed the addition check: the normalized line does not map out of that commit's parent. The full 69-row table is `results/itsdangerous_bug_introducing.md`. The line-level records are `results/itsdangerous_bug_introducing.json`.

The 13 fixes with no source candidate are documentation, changelog, or CI changes, for example "fix pr link", "Fix Issue Tracker link in README", and "fix pip cache and runner os".

The 13 blame disagreements fall into two groups, both inspected from the result file and from git:

- **Five lines stop on a merge.** First-parent history says the line appeared in the merge. Blame follows the merged branch. `876ce6ff93e2` ("fix mypy/flake8 findings") reports merge `4559e76d632e` ("Merge pull request #186 from pallets/typing") for three `serializer.py` signatures; that merge's second parent is the blame commit `aed5b260111c` ("add typing with mypy"). `c294b2fb4744` reports merge `bc88e945d31c`, whose second parent is blame commit `69a3bca75828`. `1e3a10002994` reports merge `8e611d7373ac` ("Merge pull request #107"); blame commit `0635526a8291` ("split into modules") is an ancestor of that merge's second parent.
- **Eight lines are copies of an older identical line.** The tracker marks the new copy as added. `git blame -w -M` attributes it to the earlier copy. In `f1ecd770cb0d`, `secret_key = 'predictable-key'` is added inside the new test `test_serializer_kwargs` by `07cfb648bd40`. The same string is already on line 41 of `tests.py` in the initial commit `b393ac71cb83`, which is what blame reports. In `86b11dbb9ceb`, the docstring line `failed because the signature is expired.  This exception is a subclass` is added by `753a814f1067` and already occurs in the initial `itsdangerous.py`.

### Lines that were read in the diffs

| Fix | Removed line | Origin found by the tracker | Blame | What the diff shows |
| --- | --- | --- | --- | --- |
| `8ce5ea36aea7` fix default salt bug in make_signer | `salt is self.salt` | `c609bd4d5ef2` adds that statement in `make_signer` | agrees | The fix changes `is` to `=`. The introducing diff contains `+ salt is self.salt`. |
| `d5b350b46bc2` Fixed a bug that caused the library not to accept unicode strings | `value = signed_value.encode('utf-8')` | `b393ac71cb83` Initial version | agrees | The fix assigns the encoded bytes to `signed_value` instead of `value`. |
| `59f3bf7877e2` Fixed an issue with wrong timezones being used for EPOCH calculation | `EPOCH = time.mktime((2011, 1, 1, 0, 0, 0, 0, 0, 0))` | `b393ac71cb83` Initial version | agrees | The fix replaces that call with `EPOCH = 1293840000`. |
| `0631049e93b8` Fixed a bug in Python 2.6 | `s = s.encode(encoding, errors=errors)` | `819d6d31bafc` py3 compat: manually fix unicode/bytes | agrees | The fix calls `s.encode(encoding, errors)` without the keyword. |
| `13963243459d` load_payload: fix wrong compression check | `if payload[0] == b'.':` | `819d6d31bafc` | agrees | The fix uses `payload.startswith(b'.')`. |
| `876ce6ff93e2` fix mypy/flake8 findings | `def dump(...)` | merge `4559e76d632e` | `aed5b260111c`, the merge's second parent | The signature arrived on the merged typing branch. |
| `f1ecd770cb0d` fix tests, pickle doesn't support sort_keys | `secret_key = 'predictable-key'` | `07cfb648bd40`, which adds the new test | initial commit, where the same string already exists | The tracker follows this copy. Blame follows the earlier copy. |

The salt-bug row is the clearest real case. The line the fix deletes is a comparison used where an assignment was required, the tracker and blame name the same introducing commit, and that commit's diff is the one that added `salt is self.salt`.

### Limitations

- The fix list is a subject-line heuristic. On itsdangerous it includes typo fixes, docstring edits, typing cleanups, and test repairs along with behavioral bugs. A subject such as "ignore flake8-bugbear B905" or "without fix_unicode for now" does not match, because `bug` and `fix` are not whole words there. Keywords that appear only in the commit body are also ignored. There is no link to an issue tracker, so a commit that fixes a bug without using these words is never selected.
- The tracker pairs equal normalized text. A bug that was later edited, even by inserting spaces around an operator, is attributed to that later edit. Changed lines in the 77-row dataset are all missed for the same reason.
- Repeated delimiters are ambiguous. `}` is ignored when choosing suspect lines. `else{` still contains letters, so a mismatched `else{` can become a suspect line.
- First-parent history reports a merge when the line arrived from the merged branch. Five itsdangerous disagreements are this case.
- `git blame -w -M` can assign a new duplicate of an existing line to the older copy. Eight disagreements are this case. The addition check still passes for the commit the tracker reports.
- Whole-file copies are not treated as edits of the source file. Renames are followed. History that deletes a file and adds it again stops at the re-add.
- Only UTF-8 source files with the default extensions are traced. Binary files and other text, such as Markdown, are skipped unless `--all-text` or `--extensions` is set.

## Running it

From the repository root:

```bash
python3 -m unittest discover -s tests
python3 -m src.main.bug_introducing --demo
python3 -m src.main.bug_introducing --score-dataset dataset/mappings
python3 -m src.main.bug_introducing --repo /path/to/repo --output results/bug_introducing.md --json results/bug_introducing.json
```

`--max-fixes N` keeps the newest N matching commits. `--fixes SHA,SHA` analyzes those commits even when the subject does not match. `--no-blame` skips the blame comparison. Details are in the repository README.
