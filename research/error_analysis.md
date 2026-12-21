# V11 Error Analysis

## Method and baseline

This analysis uses V11 at commit `ab3b1b42f05cfa6aca298df0beeb9cb81102b106`.
The runtime engine receives only the two normalized source files. Ground-truth
XML is read afterward by `src.main.diagnostics` to score and explain the
result; it is never supplied to matching rules.

The reproduced baseline is 75/77 (97.40%) on Group, 269/298 (90.27%) on
Eclipse, and 344/375 (91.73%) combined. The 31 errors have the same outcome
breakdown reported in the paper: 12 missed correspondences, 11 wrong
destinations, and eight false matches to deleted lines.

The diagnostic replay records the proposal from all eight judges, character
and token similarity, the acceptance stage, nearby accepted mappings, whether
the expected destination was generated, and whether another source reserved
it. Run it for one annotation or the complete error set:

```sh
python3.10 -m src.main.diagnostics --case "GC2 1->2" --line 1739
python3.10 -m src.main.diagnostics --all-errors
```

## Failure inventory

`Generated` means that at least one judge or recovery stage proposed the
annotated destination. The final column identifies the first-principles
failure, not merely the final incorrect outcome.

| Dataset case | Old | Expected | V11 | Accepted at | Generated | Root failure |
| --- | ---: | ---: | ---: | --- | :---: | --- |
| calculator | 13 | 13 | 16 | five-of-eight | no | Duplicate brace: all judges align it with the wrong moved method |
| mincostclimbingstairs | 9 | 8 | -1 | unresolved | yes | Two sources tie while claiming the same rewritten destination |
| ASTResolving | 114 | 112 | 110 | active consensus | no | Four correlated token judges prefer a structurally similar declaration |
| ASTResolving | 115 | 112 | -1 | unresolved | yes | Correct 3-1 plurality is rejected because a competitor exists |
| ArrayReference | 177 | 167 | -1 | unresolved | yes | Strong candidate has only two line-judge votes |
| BuildPathsPropertyPage | 56 | 59 | -1 | unresolved | no | Correct rewrite is absent; two token judges propose a nearby line |
| BuildPathsPropertyPage | 57 | 60 | -1 | unresolved | yes | Correct 4-2 plurality is rejected because a competitor exists |
| BuildPathsPropertyPage | 63 | -1 | 53 | exact movement | n/a | Globally unique equal text is unrelated at its new location |
| CompilationUnitDocumentProvider | 199 | 192 | 188 | five-of-eight | no | All judges choose the wrong repeated `try` line |
| CompilationUnitDocumentProvider | 206 | -1 | 199 | active consensus | n/a | Four token judges agree on weak structural overlap |
| DeltaProcessor | 2019 | -1 | 2083 | active consensus | n/a | Renamed declaration looks like a correspondence but is annotated deleted |
| DeltaProcessor | 2028 | -1 | 2089 | five-of-eight | n/a | All judges align a structurally parallel replacement annotated deleted |
| FontData | 95 | 91 | -1 | unresolved | yes | One correct vote loses to three correlated token votes despite better similarity |
| FontData | 96 | 93 | 98 | five-of-eight | no | Repeated substring statements are aligned to the wrong parsing block |
| FontData | 97 | 95 | 100 | five-of-eight | no | Normalized duplicate has indistinguishable local text |
| FontData | 98 | 96 | 101 | five-of-eight | no | Normalized duplicate has indistinguishable local text |
| GC | 2188 | -1 | 2151 | active consensus | n/a | Four line judges force a low-similarity hunk replacement |
| GC2 | 1739 | 1749 | -1 | unresolved | yes | Three token judges find moved `ptr1` to `ptr` block; threshold is four |
| GC2 | 1740 | 1750 | -1 | unresolved | yes | Same three-line renamed block |
| GC2 | 1741 | 1751 | -1 | unresolved | yes | Same three-line renamed block |
| PluginSearchScope | 73 | 65 | -1 | unresolved | no | Two source lines consolidate into a rewritten destination; no candidate |
| PluginSearchScope | 74 | 65 | -1 | unresolved | no | Same non-exact consolidation |
| RefreshLocal | 92 | 64 | 65 | five-of-eight | no | Annotation tracks the retained `else`; judges track the retained condition |
| RefreshLocal | 94 | 67 | 68 | five-of-eight | no | Same split-line/restructure ambiguity |
| ResourceCompareInput | 83 | 149 | 140 | five-of-eight | no | Text evidence favors 140; expected 149 is reserved by old line 94 |
| TabFolder | 242 | -1 | 240 | five-of-eight | n/a | Similar initialization is mistaken for a correspondence |
| TabFolder | 244 | 244 | 203 | exact movement | yes | Exact duplicate elsewhere is accepted before the edited destination |
| TabFolder | 246 | 244 | -1 | unresolved | no | Exact two-to-one line join is not supported because only one source is anchored |
| TabFolder | 250 | -1 | 246 | five-of-eight | n/a | Similar native-memory statement reserves a later correct destination |
| TabFolder | 251 | 246 | -1 | unresolved | yes | Correct destination was reserved by incorrect old line 250 |
| asdf | 9 | -1 | 7 | active consensus | n/a | Character similarity masks very low token similarity |

## Cross-cutting findings

The diagnostic categories are:

| Category | Count | Interpretation |
| --- | ---: | --- |
| Candidate generation | 12 | The expected target never enters any proposal set, often because correlated diffs choose the same duplicate |
| Candidate selection | 9 | The expected target exists but a threshold, competing candidate, or early exact match prevents acceptance |
| Propagated conflict | 2 | An earlier wrong assignment reserves the later source's correct target |
| False match to deleted line | 8 | Similarity/agreement is treated as correspondence evidence without enough no-match evidence |

Agreement is highly correlated. All eight votes are not eight independent
observations: calculator, CompilationUnitDocumentProvider, DeltaProcessor,
RefreshLocal, and TabFolder show unanimous wrong proposals. Conversely, the
GC2 block has only three votes but exceptionally strong character/token
similarity (means from 0.95 to 0.97), consistent displacement, and a repeated
`ptr1 -> ptr` substitution.

V11 also accepts repeated exact text at `five_of_eight` before its
bidirectional context rule runs. This makes the context rule unable to repair
calculator, FontData, and CompilationUnitDocumentProvider. Exact movement has
the same issue for the duplicated TabFolder condition. The two propagated
errors demonstrate why low-confidence assignments must be provisional.

Deletion is the hardest semantic distinction. Some false matches have weak
evidence and should be rejected (`GC`, `asdf`, and
CompilationUnitDocumentProvider 206), but others are textually convincing
replacements. A safe deletion rule therefore needs context, margins, and
bidirectional/block consistency rather than a single global similarity cutoff.

## Pre-implementation hypotheses

1. **Defer ambiguous duplicates.** Do not accept a repeated source/target text
   solely through majority voting or global exact movement. Let a wider,
   displacement-aware, bidirectional context stage resolve it. This should
   address calculator and several repeated-block errors without weakening
   unique anchors.
2. **Recover consistent renamed blocks.** Accept a run of at least three
   consecutive, high-similarity proposals with a consistent displacement and
   consistent identifier substitution even when only three judges support
   each line. This directly targets GC2 while requiring substantially more
   evidence than an isolated three-vote candidate.
3. **Resolve clear pluralities.** For unresolved candidates with competing
   proposals, combine vote support, character/token similarity, local anchors,
   and the margin over alternatives. This may recover ASTResolving 115,
   BuildPathsPropertyPage 57, and FontData 95.
4. **Introduce explicit no-match evidence.** Reject isolated candidates when
   character and token evidence disagree strongly or surrounding anchors
   contradict the proposed displacement. Keep unresolved and confident
   deletion distinct internally, while both remain `-1` externally.
5. **Reconsider local conflicts.** Treat low-confidence mappings as
   provisional. Re-optimize only a small connected ambiguous component and
   preserve the validated consolidation exception. This may repair TabFolder
   250/251 without imposing global order.
6. **Iterate reliable recovery only.** Re-run duplicate, projected-edit, and
   renamed-block recovery until no mapping changes, with a strict iteration
   cap and monotonic confidence tiers. This can use new anchors without letting
   weak proposals cascade.

Each hypothesis will be evaluated independently against the pinned V11 output.
An experiment is retained only if its recovered mappings and regressions are
reported separately and it remains language independent.
