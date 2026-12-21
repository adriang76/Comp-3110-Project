# Research Log

## 2026-12-20 — V11 reproduction

- Created branch `research/v12-coarse-to-fine` at baseline commit
  `ab3b1b42f05cfa6aca298df0beeb9cb81102b106`.
- The shell's default Python 3.9.12 cannot import V11's evaluated `X | None`
  annotations. Reproduction uses installed Python 3.10.17, consistent with the
  README's Python 3.10+ requirement.
- Git: 2.23.0. Hardware: 2019 Intel MacBook Pro, 2.4 GHz quad-core Core i5,
  8 GB RAM. OS: macOS 15.7.9.
- All 62 baseline tests pass under Python 3.10.17.
- Accuracy exactly reproduces the report: Group 75/77, Eclipse 269/298,
  checked Eclipse 257/286, combined 344/375.
- Local five-run median: Myers 1.3269 s, V11 13.1836 s, line judges 4.1934 s,
  token judges 8.6293 s. Token work is 65.5% of V11 judge time. Absolute time
  differs from the report's newer Linux/Git environment, while the roughly
  tenfold V11/Myers ratio is reproduced.
- Added a diagnostic replay and classified all 31 errors before changing the
  matching algorithm. See `research/error_analysis.md`.

## Experiment queue

| ID | Hypothesis | Status | Result |
| --- | --- | --- | --- |
| A | Defer every duplicate majority | Rejected | +1 Eclipse, -2 Group; frequency alone is too broad |
| B | Recover high-confidence moved blocks with consistent identifier substitutions | Retained (V13) | +3 Eclipse, no regressions |
| C1 | Let dual similarity resolve correlated competing votes | Revised | Early anchors caused three regressions; terminal confidence tier retained |
| C2 | Recover strong two-vote single candidates | Retained (V15) | +1 Eclipse, no regressions |
| C3/C4 | Add explicit no-match evidence to consensus and projected edits | Retained (V16/V17) | +3 Eclipse, no regressions |
| D1 | Clear 3-1 plurality with dual-similarity floor | Retained (V19) | +1 Eclipse, no regressions |
| D2 | Defer exact movement contradicted by token consensus | Retained (V21) | +1 Eclipse, no regressions |
| E | One bounded pass from multi-judge terminal anchors | Retained (V18) | +1 Eclipse, no regressions |
| B2/B3 | Bounded approximate and subsequence consolidation | Retained (V20/V22) | +3 Eclipse, no regressions |

## 2026-12-20 — Deterministic result

- V22 reaches Group 75/77 (97.40%), Eclipse 284/298 (95.30%), checked
  Eclipse 272/286 (95.10%), and combined 359/375 (95.73%).
- V22 recovers 15 V11 errors and breaks none of V11's correct annotations.
- The independent synthetic suite remains difficult: V11 118/127 (92.91%),
  V22 120/127 (94.49%). This result is kept separate from historical data.
- CodeMapper Data A/B are public, but their labels are arbitrary character
  regions rather than a complete old-line-to-new-line relation. Directly
  reporting them as line-tracking accuracy would change the evaluation task.
- ML is not adopted: 33 historical file pairs already influenced deterministic
  feature/threshold design, while the independent suite has only nine generated
  families. A grouped train/validation/test study would be too small to support
  a credible reliability model without leakage.
- Fair post-refactor runtime medians are V11 12.5309 s and V22 14.7242 s over
  all 33 pairs. V22 pays a 17.5% runtime premium for the retained refinements.
- Raw-candidate voting on Eclipse ranges from 251/298 for equal voting to
  257/298 for the context heuristic. Weighting alone remains well below V22's
  284/298 because it cannot recover candidates the judges never generate.
