# Dataset evaluation

Produced by `python3 -m src.main.bug_introducing --score-dataset dataset/mappings`.

# Line-tracking score against the project dataset

The tracker pairs lines with the same normalized text and can follow reordered lines.
Gold rows whose text changed are listed separately because this tracker does not pair edited lines.

| File | Positive gold | Correct | Wrong | Missing | Same text correct | Changed text correct | Deletions correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ValidAnagram | 10 | 6 | 0 | 4 | 6/6 | 0/4 | 0/0 |
| calculator | 14 | 11 | 2 | 1 | 11/13 | 0/1 | 0/0 |
| counter | 12 | 8 | 3 | 1 | 8/11 | 0/1 | 0/0 |
| mincostclimbingstairs | 17 | 12 | 0 | 5 | 12/15 | 0/2 | 3/5 |
| perfectsquares | 19 | 13 | 0 | 6 | 13/13 | 0/6 | 0/0 |
| **Total** | 72 | 50 | 5 | 17 | 50/58 | 0/14 | 3/5 |
