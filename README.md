# Comp-3110-Project

A language-independent approach for tracking source-code lines between file
versions. The diff infrastructure provides a conservative exact-line baseline
and a reusable evaluation harness; it does not attempt to implement the final
custom matching algorithm.

## Diff engine modules

- `src/main/diff_engine.py` defines the `DiffEngine` protocol and the public
	result contract: `(mapping, unmatched_old, unmatched_new)`. Mapping keys and
	values and all unmatched line numbers are one-based. A matched line is used
	at most once. Unmatched lines are unresolved, not confirmed deletions or
	additions. `CustomDiffEngine` is an intentionally unimplemented starting
	point.
- `src/main/baseline_diff.py` implements `BaselineDiffEngine` using
	`difflib.SequenceMatcher(autojunk=False)`. It returns exact matching blocks
	and expects normalized input lines.
- `src/main/dataset_loader.py` discovers `*.xml` files, resolves the declared
	source paths relative to each XML file, reads annotations, and validates
	structure, duplicate lines, and file bounds. `-1` is accepted as a missing
	side. Ground-truth files are never rewritten.
- `src/main/evaluation.py` normalizes source files with the existing
	`normalize_file` function, times only the engine call with
	`time.perf_counter()`, and computes per-pair/aggregate metrics. Detailed
	mismatch rows use original source text.
- `src/main/benchmark.py` is the command-line runner and loads custom engine
	classes by import path.

## Run the baseline

Run commands from the repository root:

```sh
python3 -m src.main.benchmark
```

The default `partial` mode scores exact correspondences only. Its precision is
correct predicted correspondences divided by all predicted correspondences;
coverage and mapping accuracy are correct correspondences divided by annotated
positive old-to-new correspondences. Explicit ground-truth `-1` rows are
reported in the total annotation count but are not scored as predictions in
partial mode. Unmatched lines remain unresolved.

For standalone scoring, where every unmatched old line is temporarily treated
as `(oldLine, -1)` and every unmatched new line as `(-1, newLine)`, run:

```sh
python3 -m src.main.benchmark --mode standalone
```

Use `--detailed` to print mismatched old/new line numbers and original source
text. Use `--mappings-dir PATH` to select another directory of XML mapping
files.

## Test

```sh
python3 -m unittest discover -s tests -v
```

This runs the existing normalization unit tests and the added diff, loader, and
evaluation tests. `tests/test_file.py` is an existing normalization display
script rather than a unittest test case; run it separately with
`PYTHONPATH=. python3 tests/test_file.py` if its sample output is needed.

## Benchmark another algorithm

Implement a class with the same `diff(old_lines, new_lines)` method and return
the required three-tuple. Keep it independent of the dataset annotations. Run
it without changing the loader or evaluator by passing its import path:

```sh
python3 -m src.main.benchmark --engine my_package.my_diff:MyDiffEngine
```

The engine must return a complete partition of each input: every line is
either matched once or listed once as unmatched. `validate_result` checks this
contract along with valid one-based indexes and target uniqueness. The custom
algorithm can also be added to `src/main/diff_engine.py`'s starter class; the
class is deliberately left unimplemented.

## Baseline results and observations

On the five XML-mapped dataset pairs present during implementation, one local
run of `python3 -m src.main.benchmark` produced:

| Mode | Annotated rows | Correct | Incorrect | Missing | Accuracy | Precision | Coverage | Engine time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Partial | 77 | 43 | 6 | 29 | 59.72% | 87.76% | 59.72% | 0.488 ms |
| Standalone | 77 | 46 | 64 | 31 | 59.74% | 41.82% | 59.74% | 0.445 ms |

These are a one-run, machine-specific timing snapshot; execution time covers
only calls to the diff engine, not file loading, normalization, or reporting.
The partial-mode denominator is 72 positive old-to-new annotations (five
explicit deletion rows are excluded from matching coverage); standalone uses
all 77 annotation rows.

The loader found five pairs with valid source paths and in-bounds annotations.
The supplied mappings include reordered/moved lines and explicit `-1`
deletions, but no `oldLine="-1"` insertion rows. This means standalone scoring
can count inferred inserted lines as incorrect when the XML does not annotate
them. The files are small, so runtime comparisons are preliminary. Mapping
quality is influenced by the annotation choices, particularly around moved
and modified lines.

## Limitations and assumptions

- `SequenceMatcher` identifies ordered exact matches only. It does not
	recognize a moved block or a modified line as a correspondence; repeated
	lines may also be paired differently from the ground truth.
- Engines receive normalized lines. The existing normalizer lowercases code
	outside literals and collapses whitespace; it is language-independent but
	not a parser and can equate source lines that differ in formatting/case.
- XML paths are interpreted relative to each mapping XML. Positive line
	numbers must be unique on each side; `-1` is a sentinel and may repeat.
- The pre-existing `src/main/main.py` remains untouched. It is a normalization
	prototype referencing example paths not present in the current dataset; use
	the benchmark module for diff experiments.
