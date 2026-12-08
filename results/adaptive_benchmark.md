# ML Adaptive Ensemble Comparative Evaluation

Repeated runs: **3**. Runtimes are medians over repeated totals. Git subprocesses and movement processing are included; ML inference overhead is reported separately.

A mapping is counted against positive old-to-new annotations. Deletions are reported separately. Unmatched lines are unresolved, not confirmed deletions; therefore false confirmed-deletion predictions are zero.
Candidate oracle is a per-old-line upper bound: it uses ground truth only to select among judge candidates and ignores global one-to-one conflicts.

| Evaluation | Method | Evaluated | Correct | Incorrect | Accuracy | Accepted | Precision | Coverage | Unresolved old | False deletions | Candidate recall | Median ms | ML overhead ms | GT deletions | Deleted unresolved |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Held-out synthetic test | Python difflib baseline | 359 | 351 | 0 | 97.77% | 351 | 100.00% | 97.77% | 9 | 0 | 99.72% | 1.296 | 0.000 | 1 | 1 |
| Held-out synthetic test | Myers-Line | 359 | 358 | 0 | 99.72% | 358 | 100.00% | 99.72% | 2 | 0 | 99.72% | 94.365 | 0.000 | 1 | 1 |
| Held-out synthetic test | Minimal-Line | 359 | 358 | 0 | 99.72% | 358 | 100.00% | 99.72% | 2 | 0 | 99.72% | 90.641 | 0.000 | 1 | 1 |
| Held-out synthetic test | Patience-Line | 359 | 358 | 0 | 99.72% | 358 | 100.00% | 99.72% | 2 | 0 | 99.72% | 87.598 | 0.000 | 1 | 1 |
| Held-out synthetic test | Histogram-Line | 359 | 358 | 0 | 99.72% | 358 | 100.00% | 99.72% | 2 | 0 | 99.72% | 89.463 | 0.000 | 1 | 1 |
| Held-out synthetic test | Myers-Token | 359 | 271 | 1 | 75.49% | 272 | 99.63% | 75.49% | 88 | 0 | 99.72% | 94.140 | 0.000 | 1 | 1 |
| Held-out synthetic test | Minimal-Token | 359 | 271 | 1 | 75.49% | 272 | 99.63% | 75.49% | 88 | 0 | 99.72% | 97.329 | 0.000 | 1 | 1 |
| Held-out synthetic test | Patience-Token | 359 | 271 | 1 | 75.49% | 272 | 99.63% | 75.49% | 88 | 0 | 99.72% | 104.987 | 0.000 | 1 | 1 |
| Held-out synthetic test | Histogram-Token | 359 | 271 | 1 | 75.49% | 272 | 99.63% | 75.49% | 88 | 0 | 99.72% | 96.226 | 0.000 | 1 | 1 |
| Held-out synthetic test | Strict majority (8) | 359 | 271 | 0 | 75.49% | 271 | 100.00% | 75.49% | 89 | 0 | 99.72% | 784.007 | 0.000 | 1 | 1 |
| Held-out synthetic test | Equal active-voter weight | 359 | 357 | 0 | 99.44% | 357 | 100.00% | 99.44% | 3 | 0 | 99.72% | 785.849 | 0.000 | 1 | 1 |
| Held-out synthetic test | Static training-accuracy weight | 359 | 357 | 0 | 99.44% | 357 | 100.00% | 99.44% | 3 | 0 | 99.72% | 785.712 | 0.000 | 1 | 1 |
| Held-out synthetic test | ML per-line adaptive weight | 359 | 357 | 0 | 99.44% | 357 | 100.00% | 99.44% | 3 | 0 | 99.72% | 1202.151 | 422.537 | 1 | 1 |
| Held-out synthetic test | Candidate oracle upper bound | 359 | 358 | 0 | 99.72% | 358 | 100.00% | 99.72% | 2 | 0 | 99.72% | 779.914 | 0.000 | 1 | 1 |
| Group XML dataset | Python difflib baseline | 72 | 43 | 6 | 59.72% | 49 | 87.76% | 59.72% | 28 | 0 | 95.83% | 0.715 | 0.000 | 5 | 3 |
| Group XML dataset | Myers-Line | 72 | 64 | 4 | 88.89% | 68 | 94.12% | 88.89% | 9 | 0 | 95.83% | 77.136 | 0.000 | 5 | 4 |
| Group XML dataset | Minimal-Line | 72 | 64 | 4 | 88.89% | 68 | 94.12% | 88.89% | 9 | 0 | 95.83% | 77.236 | 0.000 | 5 | 4 |
| Group XML dataset | Patience-Line | 72 | 63 | 4 | 87.50% | 67 | 94.03% | 87.50% | 10 | 0 | 95.83% | 75.630 | 0.000 | 5 | 4 |
| Group XML dataset | Histogram-Line | 72 | 63 | 4 | 87.50% | 67 | 94.03% | 87.50% | 10 | 0 | 95.83% | 76.468 | 0.000 | 5 | 4 |
| Group XML dataset | Myers-Token | 72 | 49 | 22 | 68.06% | 71 | 69.01% | 68.06% | 6 | 0 | 95.83% | 75.442 | 0.000 | 5 | 3 |
| Group XML dataset | Minimal-Token | 72 | 49 | 22 | 68.06% | 71 | 69.01% | 68.06% | 6 | 0 | 95.83% | 81.913 | 0.000 | 5 | 3 |
| Group XML dataset | Patience-Token | 72 | 63 | 7 | 87.50% | 70 | 90.00% | 87.50% | 7 | 0 | 95.83% | 78.518 | 0.000 | 5 | 3 |
| Group XML dataset | Histogram-Token | 72 | 63 | 7 | 87.50% | 70 | 90.00% | 87.50% | 7 | 0 | 95.83% | 81.123 | 0.000 | 5 | 3 |
| Group XML dataset | Strict majority (8) | 72 | 60 | 3 | 83.33% | 63 | 95.24% | 83.33% | 14 | 0 | 95.83% | 625.612 | 0.000 | 5 | 5 |
| Group XML dataset | Equal active-voter weight | 72 | 63 | 4 | 87.50% | 67 | 94.03% | 87.50% | 10 | 0 | 95.83% | 625.794 | 0.000 | 5 | 5 |
| Group XML dataset | Static training-accuracy weight | 72 | 63 | 8 | 87.50% | 71 | 88.73% | 87.50% | 6 | 0 | 95.83% | 625.107 | 0.000 | 5 | 3 |
| Group XML dataset | ML per-line adaptive weight | 72 | 61 | 8 | 84.72% | 69 | 88.41% | 84.72% | 8 | 0 | 95.83% | 713.219 | 93.906 | 5 | 3 |
| Group XML dataset | Candidate oracle upper bound | 72 | 69 | 0 | 95.83% | 69 | 100.00% | 95.83% | 8 | 0 | 95.83% | 624.098 | 0.000 | 5 | 5 |

## Synthetic performance by mutation category

| Evaluation | Method | Category | Lines | Correct | Incorrect | Accuracy |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Held-out synthetic test | Python difflib baseline | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Python difflib baseline | modified | 4 | 1 | 0 | 25.00% |
| Held-out synthetic test | Python difflib baseline | moved | 5 | 0 | 0 | 0.00% |
| Held-out synthetic test | Python difflib baseline | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | Myers-Line | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Myers-Line | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | Myers-Line | moved | 5 | 4 | 0 | 80.00% |
| Held-out synthetic test | Myers-Line | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | Minimal-Line | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Minimal-Line | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | Minimal-Line | moved | 5 | 4 | 0 | 80.00% |
| Held-out synthetic test | Minimal-Line | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | Patience-Line | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Patience-Line | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | Patience-Line | moved | 5 | 4 | 0 | 80.00% |
| Held-out synthetic test | Patience-Line | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | Histogram-Line | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Histogram-Line | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | Histogram-Line | moved | 5 | 4 | 0 | 80.00% |
| Held-out synthetic test | Histogram-Line | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | Myers-Token | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Myers-Token | modified | 4 | 2 | 0 | 50.00% |
| Held-out synthetic test | Myers-Token | moved | 5 | 3 | 1 | 60.00% |
| Held-out synthetic test | Myers-Token | unchanged | 348 | 264 | 0 | 75.86% |
| Held-out synthetic test | Minimal-Token | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Minimal-Token | modified | 4 | 2 | 0 | 50.00% |
| Held-out synthetic test | Minimal-Token | moved | 5 | 3 | 1 | 60.00% |
| Held-out synthetic test | Minimal-Token | unchanged | 348 | 264 | 0 | 75.86% |
| Held-out synthetic test | Patience-Token | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Patience-Token | modified | 4 | 2 | 0 | 50.00% |
| Held-out synthetic test | Patience-Token | moved | 5 | 3 | 1 | 60.00% |
| Held-out synthetic test | Patience-Token | unchanged | 348 | 264 | 0 | 75.86% |
| Held-out synthetic test | Histogram-Token | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Histogram-Token | modified | 4 | 2 | 0 | 50.00% |
| Held-out synthetic test | Histogram-Token | moved | 5 | 3 | 1 | 60.00% |
| Held-out synthetic test | Histogram-Token | unchanged | 348 | 264 | 0 | 75.86% |
| Held-out synthetic test | Strict majority (8) | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Strict majority (8) | modified | 4 | 2 | 0 | 50.00% |
| Held-out synthetic test | Strict majority (8) | moved | 5 | 3 | 0 | 60.00% |
| Held-out synthetic test | Strict majority (8) | unchanged | 348 | 264 | 0 | 75.86% |
| Held-out synthetic test | Equal active-voter weight | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Equal active-voter weight | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | Equal active-voter weight | moved | 5 | 3 | 0 | 60.00% |
| Held-out synthetic test | Equal active-voter weight | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | Static training-accuracy weight | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Static training-accuracy weight | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | Static training-accuracy weight | moved | 5 | 3 | 0 | 60.00% |
| Held-out synthetic test | Static training-accuracy weight | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | ML per-line adaptive weight | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | ML per-line adaptive weight | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | ML per-line adaptive weight | moved | 5 | 3 | 0 | 60.00% |
| Held-out synthetic test | ML per-line adaptive weight | unchanged | 348 | 348 | 0 | 100.00% |
| Held-out synthetic test | Candidate oracle upper bound | duplicated | 2 | 2 | 0 | 100.00% |
| Held-out synthetic test | Candidate oracle upper bound | modified | 4 | 4 | 0 | 100.00% |
| Held-out synthetic test | Candidate oracle upper bound | moved | 5 | 4 | 0 | 80.00% |
| Held-out synthetic test | Candidate oracle upper bound | unchanged | 348 | 348 | 0 | 100.00% |

## Training and validation evidence

- Model-fit training time (sum over eight models): 1.076556 seconds.
- End-to-end training pipeline time: 7.183 seconds.
- Validation-selected minimum candidate weight: 2.0.

| Judge | Train n | Incorrect | Correct | Validation accuracy | Precision | Recall | Brier | Depth |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Histogram-Line | 1114 | 2 | 1112 | 95.74% | 100.00% | 95.74% | 0.0394 | 3 |
| Histogram-Token | 857 | 1 | 856 | 98.33% | 100.00% | 98.33% | 0.0162 | 2 |
| Minimal-Line | 1116 | 5 | 1111 | 98.58% | 100.00% | 98.58% | 0.0137 | 3 |
| Minimal-Token | 857 | 0 | 857 | 100.00% | 100.00% | 100.00% | 0.0000 | 0 |
| Myers-Line | 1116 | 5 | 1111 | 98.58% | 100.00% | 98.58% | 0.0137 | 3 |
| Myers-Token | 857 | 0 | 857 | 100.00% | 100.00% | 100.00% | 0.0000 | 0 |
| Patience-Line | 1114 | 2 | 1112 | 95.74% | 100.00% | 95.74% | 0.0394 | 3 |
| Patience-Token | 857 | 1 | 856 | 98.33% | 100.00% | 98.33% | 0.0162 | 2 |
