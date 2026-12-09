#!/usr/bin/env python3
"""
Score an ldiff-style line tracker against the answer-key XML files.

NOTE: this is a re-implementation of the approach described for Canfora et al.'s
ldiff (Unix diff + similarity of changed lines + move detection), not the
original tool. Results depend on the similarity rule and threshold below, so
state them in your report.

Steps (per old file -> new file):
  1. Unix diff. Lines it leaves unchanged are paired in order (same as score_diff.py).
  2. Changed hunks (diff 'c' blocks): every deleted line is compared with every
     added line IN THE SAME HUNK. A pair's score is
         0.5 * content  +  0.5 * context
     content = Levenshtein similarity of the two lines (whitespace-normalised)
     context = average Levenshtein similarity of the neighbouring lines
               (2 before, 2 after) in the old and new file
     Pairs scoring >= THRESHOLD are matched, best score first, each line at most once.
  3. Moves: old lines still unmatched (from any hunk, including pure deletes) are
     compared with new lines still unmatched (including pure adds) using the same score.
  4. Old lines still unmatched map to -1.
Blank lines are never matched in steps 2-3.
For speed, a pair only gets the full score if its character-bigram Dice similarity
is >= 0.3 and it is among the 5 closest new lines for that old line.

Usage (same folder layout as score_diff.py, which must sit next to this file):
  python ../score_ldiff.py .
  python ../score_ldiff.py . --only asdf --verbose
  python ../score_ldiff.py . --threshold 0.6
"""
import argparse
import glob
import os
import re
import subprocess
import sys

from score_diff import HUNK, count_lines, parse_key

# ---------------------------------------------------------------- similarity
def norm(s):
    return " ".join(s.split())


_LEV_CACHE = {}


def lev_sim(a, b):
    """1 - Levenshtein distance / longer length. Two empty strings give 1.0."""
    if a == b:
        return 1.0
    key = (a, b) if a <= b else (b, a)
    hit = _LEV_CACHE.get(key)
    if hit is None:
        hit = _LEV_CACHE[key] = _lev_sim(a, b)
    return hit


def _lev_sim(a, b):
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if la == 0 or lb == 0:
        return 0.0
    if la < lb:
        a, b, la, lb = b, a, lb, la
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        ca = a[i - 1]
        for j in range(1, lb + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1,
                         prev[j - 1] + (ca != b[j - 1]))
        prev = cur
    return 1.0 - prev[lb] / la


def bigrams(s):
    return {s[k:k + 2] for k in range(len(s) - 1)} or {s}


def dice(a, b):
    """Set-based similarity of two bigram sets (cheap pre-filter, as in IR)."""
    return 2 * len(a & b) / (len(a) + len(b))


def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().split("\n")[: count_lines(path)]


# ------------------------------------------------------------------- tracker
TOP_K = 5


def ldiff_mapping(old_path, new_path, threshold=0.5, prefilter=0.3):
    old, new = read_lines(old_path), read_lines(new_path)
    n_old, n_new = len(old), len(new)
    old_n = [norm(x) for x in old]
    new_n = [norm(x) for x in new]

    res = subprocess.run(["diff", old_path, new_path],
                         capture_output=True, text=True, errors="replace")
    if res.returncode not in (0, 1):
        raise RuntimeError(f"diff failed: {res.stderr.strip()}")

    old_out, new_out, hunks = set(), set(), []
    for line in res.stdout.splitlines():
        m = HUNK.match(line)
        if not m:
            continue
        a1, a2, kind, b1, b2 = m.groups()
        a1, a2 = int(a1), int(a2 or a1)
        b1, b2 = int(b1), int(b2 or b1)
        dels = list(range(a1, a2 + 1)) if kind in ("c", "d") else []
        adds = list(range(b1, b2 + 1)) if kind in ("c", "a") else []
        old_out.update(dels)
        new_out.update(adds)
        hunks.append((kind, dels, adds))

    # step 1: unchanged lines, paired in order
    old_left = [i for i in range(1, n_old + 1) if i not in old_out]
    new_left = [i for i in range(1, n_new + 1) if i not in new_out]
    mapping = {i: -1 for i in range(1, n_old + 1)}
    mapping.update(zip(old_left, new_left))

    def context(i, j):
        vals = []
        for k in (-2, -1, 1, 2):
            a, b = i + k, j + k
            if 1 <= a <= n_old and 1 <= b <= n_new:
                vals.append(lev_sim(old_n[a - 1], new_n[b - 1]))
        return sum(vals) / len(vals) if vals else 0.0

    def score(i, j):
        a, b = old_n[i - 1], new_n[j - 1]
        content = lev_sim(a, b)
        return 0.5 * content + 0.5 * context(i, j)

    old_bg = {}
    new_bg = {}

    def match(dels, adds, used_old, used_new):
        cands = []
        for i in dels:
            if not old_n[i - 1]:
                continue
            bi = old_bg.setdefault(i, bigrams(old_n[i - 1]))
            near = []
            for j in adds:
                if not new_n[j - 1]:
                    continue
                bj = new_bg.setdefault(j, bigrams(new_n[j - 1]))
                d = dice(bi, bj)
                if d >= prefilter:
                    near.append((d, j))
            near.sort(reverse=True)
            for d, j in near[:TOP_K]:   # full score only for the best few
                s = score(i, j)
                if s >= threshold:
                    cands.append((s, i, j))
        cands.sort(key=lambda t: (-t[0], t[1], t[2]))
        for s, i, j in cands:
            if i not in used_old and j not in used_new:
                mapping[i] = j
                used_old.add(i)
                used_new.add(j)

    used_old, used_new = set(), set()
    # step 2: inside each changed hunk
    for kind, dels, adds in hunks:
        if kind == "c":
            match(dels, adds, used_old, used_new)
    # step 3: moves across the whole file
    rest_old = [i for i in sorted(old_out) if i not in used_old]
    rest_new = [j for j in sorted(new_out) if j not in used_new]
    match(rest_old, rest_new, used_old, used_new)
    return mapping


# ---------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--include-unchecked", action="store_true")
    ap.add_argument("--threshold", type=float, default=0.5)
    args = ap.parse_args()

    total_ok = total_n = 0
    print(f"ldiff-style tracker, threshold {args.threshold}")
    print(f"{'file':32s} {'ver':>3s} {'correct':>8s} {'total':>6s} {'acc':>8s}")
    print("-" * 62)
    for xml in sorted(glob.glob(os.path.join(args.folder, "*.xml"))):
        stem = os.path.splitext(os.path.basename(xml))[0]
        if args.only and stem != args.only:
            continue
        key = parse_key(xml, args.include_unchecked)
        old_path = os.path.join(args.folder, f"{stem}_1.java")
        for ver, locs in sorted(key.items()):
            if ver == 1:
                continue
            new_path = os.path.join(args.folder, f"{stem}_{ver}.java")
            if not (os.path.exists(old_path) and os.path.exists(new_path)):
                print(f"{stem:32s} {ver:>3d}  (missing {os.path.basename(new_path)})")
                continue
            mp = ldiff_mapping(old_path, new_path, args.threshold)
            ok = 0
            for orig, expected_set in locs:
                got = mp.get(orig, -1)
                good = got in expected_set
                ok += good
                if args.verbose:
                    exp = min(expected_set) if len(expected_set) == 1 else sorted(expected_set)
                    print(f"    old {orig:>5d}  expected {str(exp):>9s}  "
                          f"ldiff {got:>5d}  {'OK' if good else 'WRONG'}")
            n = len(locs)
            total_ok += ok
            total_n += n
            print(f"{stem:32s} {ver:>3d} {ok:>8d} {n:>6d} {100*ok/n:>7.2f}%")
    print("-" * 62)
    if total_n:
        print(f"{'ALL':32s} {'':>3s} {total_ok:>8d} {total_n:>6d} "
              f"{100*total_ok/total_n:>7.2f}%")


if __name__ == "__main__":
    sys.exit(main())
