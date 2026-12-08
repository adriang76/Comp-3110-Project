# COMP-3110 Source Line Tracker

This project compares an original source file with a modified version and
proposes one-to-one correspondences between their lines. Public line numbers
are one-based. An old line without an accepted correspondence is displayed as
`-1`; this means **unresolved**, not necessarily deleted. The implementation is
language-independent and does not parse language-specific syntax.

## Ensemble architecture

The prototype has eight judges: four Git diff algorithms at line granularity
and the same four at token granularity. Each judge proposes correspondences;
the voting module accepts a candidate only when it receives a strict majority
(five of eight by default). Judges can abstain. A line with no accepted winner
remains unresolved. Four-judge line-only or token-only ensembles use three
votes as their default threshold.

| Layer | Module | Responsibility |
| --- | --- | --- |
| Normalization | `src/main/normalize.py` | Existing line normalization; retained unchanged. |
| Git integration | `src/main/git_diff.py` | Runs Git no-index diff in a controlled environment and parses unified hunk ranges. |
| Line judges | `src/main/line_judges.py` | Myers, Minimal, Patience and Histogram exact matches plus conservative replacement pairing. |
| Token judges | `src/main/token_judges.py` | Regex tokenization, Git token diffing and token-to-source-line projection. |
| Voting | `src/main/voting.py` | Candidate counts, threshold, confidence, abstention and conflict decisions. |
| Orchestration | `src/main/ensemble.py` | Composes a configurable judge set and returns accepted mappings. |
| Movement | `src/main/movement.py` | Optional order-independent exact matching for moved lines and blocks. |
| Baseline | `src/main/baseline_diff.py` | Python `difflib.SequenceMatcher` reference engine. |
| Dataset/evaluation | `src/main/dataset_loader.py`, `src/main/evaluation.py` | Reads XML labels and scores predictions separately from algorithms. |
| Benchmark | `src/main/comparison.py` | Compares all 13 requested engine variants and saves the report. |

### Git diff algorithms and parser

Git is called through `subprocess` with `--no-index`, `--no-color`,
`--no-ext-diff`, `--no-textconv`, `--unified=0`, and an explicit algorithm.
Git return code 0 means no differences, 1 means differences were found, and
other codes are errors. System/global Git configuration, pager use, and
interactive prompts are disabled. Files are written into an automatically
cleaned temporary directory; originals are read-only.

The shared unified-diff parser interprets hunk coordinates, including
zero-length insertion/deletion ranges and no-trailing-newline markers. It
recovers exact equal runs between hunks and reports changed regions. Myers,
Minimal, Patience and Histogram are the algorithms provided by Git; see the
[Git diff documentation](https://git-scm.com/docs/git-diff).

### Line-level judges

Each line judge normalizes input through the existing `normalize_line` and
calls the selected Git algorithm. Exact lines outside changed hunks are mapped
directly. Inside replacement regions, a character-sequence similarity score is
used; only unique mutual-best candidates above a conservative threshold are
paired. The judges do not force every deletion to an addition. Repeated or weak
similarities may be left unresolved.

### Token-level judges

The tokenizer preserves identifiers, numbers, punctuation, and multi-character
operators as tokens. Each token keeps its one-based source line number. Git
compares flattened one-token-per-line streams, then matching token positions
are projected back to source lines. Candidate scores divide matched-token
counts by the geometric mean of the two line token counts, so long lines do
not win merely by containing more tokens. Candidates require sufficient
overlap and a unique mutual-best score.

This is our implementation of token-level diffing and source-line projection;
it is **not** a direct reproduction of CodeMapper's word-level processing.

### Movement and vote decisions

Movement recovery can be enabled or disabled. It first recovers exact content
unique on both unmatched sides. Repeated content is considered only when
surrounding context yields a unique mutual-best match; ambiguous duplicate
lines stay unresolved. The same movement postprocessor can run after each
judge, so the resulting eight votes are **not statistically independent**.

For each old line, the vote report records every judge's proposal/abstention,
candidate counts, winner, confidence (`winning votes / all judges`), and status.
Candidate ties are not broken by line position. Accepted results are one-to-one.
At experimental thresholds below strict majority, collisions between old
lines are resolved deterministically by vote support, confidence, then old
line number. No neural network, global weighted optimization, or Hungarian
algorithm is used.

## Run the program

From the repository root:

```sh
python3 -m src.main.main dataset/original/calculator_v1.java dataset/modified/calculator_v2.java
```

The default output is an old-line-to-new-line table. Unresolved old lines show
`-1`. Add `--verbose` for per-judge predictions, candidate vote counts,
confidence, decision status, final table, and elapsed time. Movement detection
is enabled for the CLI by default; pass `--no-movement` to disable it. The
`--threshold N` option changes the required vote count for experiments.

## Tests and benchmarks

Run all unit tests with:

```sh
python3 -m unittest discover -s tests -v
```

Run the SequenceMatcher baseline evaluation with:

```sh
python3 -m src.main.benchmark
python3 -m src.main.benchmark --mode standalone --detailed
```

Run the comparative benchmark with three timing repetitions (default), across
all XML pairs, and save a Markdown report:

```sh
python3 -m src.main.comparison --repeats 3 --output results/ensemble_benchmark.md
```

The comparison includes: Python difflib; four individual line judges; four
individual token judges; four-judge line and token ensembles; the full eight-
judge ensemble; and the full ensemble with movement. Runtimes are medians of
the total per-dataset engine-call time over repeated runs. Git subprocess and
temporary-file overhead are included; dataset file loading and the evaluator's
input normalization are outside the timed interval. The CLI's elapsed time
includes its own input reading and normalization.

## Experimental results

The committed run evaluated all five current dataset pairs, containing 77
annotation rows (72 positive old-to-new correspondences; the other five rows
are explicit deletions). Ground truth is loaded only by evaluation and never
passed to an engine. The report below reflects three timing repetitions on the
development machine; accuracy values are deterministic for the current inputs,
while timings are machine-specific.

| Engine | Correct | Incorrect | Missing | Accuracy / Coverage | Precision | Median ms | Accepted | Unresolved old |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Python difflib baseline | 43 | 6 | 29 | 59.72% | 87.76% | 0.370 | 49 | 28 |
| Myers-Line | 57 | 4 | 15 | 79.17% | 93.44% | 50.237 | 61 | 16 |
| Minimal-Line | 57 | 4 | 15 | 79.17% | 93.44% | 49.972 | 61 | 16 |
| Patience-Line | 55 | 3 | 17 | 76.39% | 94.83% | 50.429 | 58 | 19 |
| Histogram-Line | 55 | 3 | 17 | 76.39% | 94.83% | 48.748 | 58 | 19 |
| Myers-Token | 47 | 22 | 25 | 65.28% | 68.12% | 48.949 | 69 | 8 |
| Minimal-Token | 47 | 22 | 25 | 65.28% | 68.12% | 46.864 | 69 | 8 |
| Patience-Token | 56 | 7 | 16 | 77.78% | 88.89% | 47.776 | 63 | 14 |
| Histogram-Token | 56 | 7 | 16 | 77.78% | 88.89% | 48.990 | 63 | 14 |
| Four-judge line ensemble | 54 | 2 | 18 | 75.00% | 96.43% | 209.623 | 56 | 21 |
| Four-judge token ensemble | 47 | 7 | 25 | 65.28% | 87.04% | 197.387 | 54 | 23 |
| Full eight-judge ensemble | 51 | 3 | 21 | 70.83% | 94.44% | 430.016 | 54 | 23 |
| Full ensemble + movement | 60 | 3 | 12 | **83.33%** | 95.24% | 417.315 | 63 | 14 |

The full ensemble without movement performed worse than the line-only judges on
this small corpus. Token judges also had more false positives with Myers and
Minimal, often due to repeated punctuation/brace tokens aligning across
reordered methods. Movement recovery improved the full ensemble's measured
coverage and accuracy here, but the result is preliminary and not evidence of
general superiority. All incorrect mapping details are in
[results/ensemble_benchmark.md](results/ensemble_benchmark.md).

## Baseline and extensibility

`src/main/baseline_diff.py` uses Python's `SequenceMatcher(autojunk=False)` for
ordered exact blocks; it does not independently detect moves or changed-line
correspondence. Its measured partial accuracy was 59.72% with 87.76% precision
on this dataset. `src/main/diff_engine.py` defines the shared engine result
contract and retains an unimplemented custom-engine starter. Benchmark
evaluation accepts interchangeable engines without passing them ground truth.

## Limitations and assumptions

- The dataset has only five small pairs and no `oldLine="-1"` insertion
	annotations. Evaluation coverage only measures positive old-to-new labels;
	standalone baseline mode temporarily treats unresolved lines as `-1`.
- The current XML labels contain moved, repeated, and modified lines, but may
	encode different intended correspondences for repeated braces or reordered
	code. A semantically plausible mapping can therefore be scored as incorrect.
- The existing normalizer lowercases and collapses whitespace outside literal
	handling. It is language-independent but can erase meaningful
	case/formatting distinctions. It is not a parser.
- A regex tokenizer is intentionally simple; string literal tokenization,
	Unicode identifiers, language-specific numeric forms, and comments are not
	parsed semantically.
- Similarity thresholds are conservative prototype defaults, not tuned to
	maximize these five examples. Token judges and Git implementations are
	correlated, and the shared movement pass further reduces independence.
- Git must be installed and available on `PATH`. Git-backed approaches are
	much slower than in-process `difflib` on tiny files because each judge starts
	subprocesses.
- Unmatched new lines are not printed as rows in the old-to-new CLI table; use
	verbose mode to see unclaimed new line numbers.

## References

- Hu, H. and Pradel, M., “CodeMapper: A Language-Agnostic Approach to Mapping
	Code Regions Across Commits,” [arXiv:2511.05205](https://arxiv.org/abs/2511.05205).
	The paper's code-mapping problem and diff/movement/similarity stages inspired
	this prototype. Our line/token judges and majority voting are a different
	implementation; this is not a direct reproduction or a claim of research
	novelty.
- [Git `diff` documentation](https://git-scm.com/docs/git-diff) for the four
	algorithm options.
- [Python `difflib` documentation](https://docs.python.org/3/library/difflib.html)
	for the baseline matcher.
