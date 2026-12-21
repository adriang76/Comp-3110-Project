# V12–V22 Coarse-to-Fine Line Tracking Research Report

## Result

The strongest deterministic engine is V22. It improves Eclipse from 269/298
(90.27%) to 284/298 (95.30%), preserves Group at 75/77 (97.40%), and improves
the combined historical score from 344/375 to 359/375 (95.73%). Every gain is
an existing V11 error recovered; no previously correct historical annotation
regresses.

The independent synthetic suite is reported separately: V11 scores 118/127
(92.91%) and V22 scores 120/127 (94.49%). The lower independent result is an
important limitation and prevents treating 95.30% as an expected unseen-data
accuracy.

## Architecture

```mermaid
flowchart TD
    A[Normalized old/new lines] --> B[4 line-level Git judges]
    B --> C[Unique unanimous anchors]
    C --> D[Exact movement]
    D --> E[4 cached token-level Git judges]
    E --> F[5-of-8 and active consensus]
    F --> G[Duplicate/context and edit projection]
    G --> H[Block and identifier-substitution recovery]
    H --> I[Terminal confidence tier: similarity, plurality, strong singles]
    I --> J[One bounded high-confidence anchor pass]
    J --> K[Exact and bounded approximate consolidation]
    K --> L[Validated mapping; unresolved/deletion externally -1]
```

V22 stays language independent: it uses normalized text, lexical tokens,
relative line positions, Git proposals, similarity, and accepted mappings. It
does not parse an AST or inspect ground-truth labels at runtime.

## Retained refinements and ablation

| Version | Added refinement | Group | Eclipse | Net Eclipse gain |
| --- | --- | ---: | ---: | ---: |
| V11 | Submitted baseline | 75/77 | 269/298 | — |
| V13 | Consistent moved block with repeated identifier substitution | 75/77 | 272/298 | +3 |
| V14 | Terminal dual-similarity winner with confidence floor | 75/77 | 274/298 | +2 |
| V15 | Strong two-vote single candidate | 75/77 | 275/298 | +1 |
| V16 | Weak-consensus no-match gate | 75/77 | 277/298 | +2 |
| V17 | Same no-match gate for projected edits | 75/77 | 278/298 | +1 |
| V18 | One pass from newly recovered multi-judge anchors | 75/77 | 279/298 | +1 |
| V19 | High-similarity 3-1 plurality | 75/77 | 280/298 | +1 |
| V20 | Anchor-bounded approximate two-line consolidation | 75/77 | 282/298 | +2 |
| V21 | Token-conflict reconsideration of exact movement | 75/77 | 283/298 | +1 |
| V22 | Nearby token-subsequence consolidation | 75/77 | 284/298 | +1 |

Two approaches were explicitly rejected. Deferring every repeated-text
majority gained one Eclipse mapping but broke two Group mappings. Allowing
similarity winners to become immediate anchors gained three mappings and broke
three others. The retained confidence tier makes those matches terminal; only
new matches supported by at least two judges can drive one bounded pass.

## Error reduction

V11 had 12 missed correspondences, 11 wrong destinations, and eight false
matches to deleted lines. V22 has three missed correspondences, eight wrong
destinations, and five false matches to deleted lines across both historical
datasets. The detailed V11 inventory and per-line evidence are in
`research/error_analysis.md`.

## Judge reliability and weighting

`results/judge_reliability.csv` and `results/judge_agreement.csv` record
proposal precision, coverage, abstention, candidate recall, and pairwise
correlated errors. Eclipse token judges cover roughly 70–79% of annotations,
versus 51–55% for line judges. Precision reverses by observable case: line
judges are particularly reliable on unchanged text, while token judges have
better recall on modified text. Myers/Minimal and several same-granularity
pairs agree almost perfectly when both are active, so raw vote counts
overstate independent evidence.

Equal voting remains the baseline. Fixed global, family-normalized, and
granularity-only weights cannot express the observed case dependence and do
not address missing candidates. V22 therefore uses context-dependent
deterministic gates: dual similarity, repeated substitution, candidate margin,
confidence tier, and local block consistency. Abstentions never count as votes
against a candidate.

The isolated proposal-selection comparison confirms that weighting helps only
modestly and remains far below the full pipeline:

| Strategy | Group | Eclipse |
| --- | ---: | ---: |
| Equal | 62/77 (80.52%) | 251/298 (84.23%) |
| Fixed weights from Group proposal precision | 64/77 (83.12%) | 256/298 (85.91%) |
| Algorithm-family normalized | 62/77 (80.52%) | 255/298 (85.57%) |
| Granularity weighted | 64/77 (83.12%) | 256/298 (85.91%) |
| Context-dependent similarity/uniqueness | 63/77 (81.82%) | 257/298 (86.24%) |
| Full V22 pipeline | 75/77 (97.40%) | 284/298 (95.30%) |

These selectors choose only among the eight raw judge proposals and therefore
measure voting, not recovery. `results/voting_strategies.csv` also reports
abstentions. Fixed weights are learned only from Group before being reported on
Eclipse; the result is still historical-development evidence, not a held-out
generalization estimate.

## ML decision

No ML engine is recommended. The 33 historical pairs already influenced V11
and the V12–V22 experiments. Splitting them by file family leaves too few
independent groups for training, threshold selection, model selection, and a
credible final test. The synthetic suite has only nine generated families and
is not a substitute for independently annotated real projects. Training a
tree or logistic model now would produce a numerically reportable result but
not defensible evidence of generalization.

The feature extraction and judge reliability tables make a later grouped ML
study possible. It should use CodeMapper-style independently annotated
projects converted under a predeclared line-mapping protocol, with projects—not
lines—as folds. ML dependencies should remain optional.

## External data

The CodeMapper artifact publishes two 100-pair multilingual datasets, but its
task maps arbitrary character regions and scores exact/partial overlap. It is
not a complete mapping for every original line, so its headline metrics are
not directly comparable. LHDiff's public tool accepts file pairs, but a public
complete ground-truth line-pair corpus was not identified. The repository's
synthetic benchmark is therefore the only new compatible evaluation in this
iteration, and is labeled accordingly.

## Remaining limitations

- Duplicate semantic blocks can defeat all eight judges (calculator,
  CompilationUnitDocumentProvider, FontData).
- Textually convincing replacements may be annotated as deletion
  (DeltaProcessor and TabFolder), which similarity alone cannot distinguish.
- Anchorless exact consolidation and a large moved/renamed synthetic block
  remain unresolved.
- Approximate consolidation is deliberately limited to bounded intervals or a
  nearby token subsequence; it is not a general split/merge solver.
- V22's early token conflict check can move token work earlier for files with
  exact movement, though cached streams prevent duplicate tokenization.

## Runtime

On the recorded Intel Mac environment, the fair post-refactor five-run medians
are 12.53 seconds for V11 and 14.72 seconds for V22 across all 33 pairs. V22 is
about 17.5% slower than V11 and 10.0 times slower than the 1.47-second Myers
baseline in the same V22 run. The original pre-refactor V11 reproduction was
13.18 seconds. Token streams are now constructed once and reused across the
four token judges, but Git subprocess alignment remains the dominant cost.

The V22 timing wrapper reports 4.73 seconds inside the ordinary token-collection
hook; this excludes token work deliberately executed earlier by the exact-match
conflict check. Total engine time is therefore the reliable comparison metric.

## Reproduction

```sh
python3.10 -m unittest discover -s tests -v
python3.10 -m src.main.combined_benchmark --engine v11 --detailed
python3.10 -m src.main.combined_benchmark --engine v22 --detailed
python3.10 -m src.main.synthetic_benchmark
python3.10 -m src.main.judge_analysis
python3.10 runtime_benchmark.py --engine v22 --runs 5
python3.10 -m src.bonus.benchmark
```
