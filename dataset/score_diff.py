#!/usr/bin/env python3
"""
Score Unix `diff` as a line-mapping tool against the answer-key XML files.

For every <NAME>.xml in the folder:
  - each <VERSION NUMBER="N"> compares <NAME>_1.java (old) with <NAME>_N.java (new)
  - VERSION 1 is skipped: it would compare the file with itself
  - versions with CHECKED="FALSE" are skipped unless --include-unchecked is given
  - <!-- commented out --> LOCATION lines are ignored
  - the answer key says where each old line should end up (NEW, or -1 = deleted);
    any <ALT NEW=".."/> inside a LOCATION is also accepted as correct

How diff is turned into a line mapping:
  1. Run `diff old new` (plain "normal" output).
  2. Every hunk header (5c5, 7,9c7, 11a10, 3,4d2 ...) crosses out the old lines
     it covers (for a and c hunks: old 'a' covers nothing) and the new lines it
     covers (for d hunks: new covers nothing).
  3. The old lines and new lines left over are paired up in order.
  4. A crossed-out old line maps to -1.   <- the rule to state in the report

Usage:
  python3 score_diff.py /path/to/eclipseTest
  python3 score_diff.py /path/to/eclipseTest --verbose      # per-line table
  python3 score_diff.py /path/to/eclipseTest --only asdf    # one file
"""
import argparse
import glob
import os
import re
import subprocess
import sys

HUNK = re.compile(r"^(\d+)(?:,(\d+))?([acd])(\d+)(?:,(\d+))?$")


def count_lines(path):
    """Number of lines in a file, counting a last line with no newline."""
    with open(path, "rb") as f:
        data = f.read()
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


def diff_mapping(old_path, new_path):
    """Return {old_line: new_line or -1} for every old line, using Unix diff."""
    n_old, n_new = count_lines(old_path), count_lines(new_path)
    res = subprocess.run(["diff", old_path, new_path],
                         capture_output=True, text=True, errors="replace")
    if res.returncode not in (0, 1):
        raise RuntimeError(f"diff failed on {old_path}: {res.stderr.strip()}")

    old_out, new_out = set(), set()
    for line in res.stdout.splitlines():
        m = HUNK.match(line)
        if not m:
            continue  # '< text', '> text', '---', '\ No newline...'
        a1, a2, kind, b1, b2 = m.groups()
        a1, a2 = int(a1), int(a2 or a1)
        b1, b2 = int(b1), int(b2 or b1)
        if kind in ("c", "d"):
            old_out.update(range(a1, a2 + 1))
        if kind in ("c", "a"):
            new_out.update(range(b1, b2 + 1))

    old_left = [i for i in range(1, n_old + 1) if i not in old_out]
    new_left = [i for i in range(1, n_new + 1) if i not in new_out]
    assert len(old_left) == len(new_left), "diff pairing is unbalanced"

    mapping = {i: -1 for i in range(1, n_old + 1)}
    mapping.update(zip(old_left, new_left))
    return mapping


def parse_key(xml_path, include_unchecked=False):
    """Return {version_number: [(orig, new), ...]} from an answer-key file."""
    with open(xml_path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)  # drop commented lines
    versions = {}
    for m in re.finditer(r"<VERSION\s+([^>]*)>(.*?)</VERSION>", text, flags=re.S):
        attrs, body = m.groups()
        num = int(re.search(r'NUMBER="(\d+)"', attrs).group(1))
        checked = re.search(r'CHECKED="(\w+)"', attrs)
        if checked and checked.group(1).upper() != "TRUE" and not include_unchecked:
            continue
        locs = []
        for m2 in re.finditer(
                r'<LOCATION\s+ORIG="(-?\d+)"\s+NEW="(-?\d+)"\s*(?:/>|>(.*?)</LOCATION>)',
                body, flags=re.S):
            o, n, inner = m2.groups()
            alts = {int(a) for a in re.findall(r'<ALT\s+NEW="(-?\d+)"', inner or "")}
            locs.append((int(o), {int(n)} | alts))
        versions[num] = locs
    return versions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--only", help="score just this file stem, e.g. asdf")
    ap.add_argument("--include-unchecked", action="store_true")
    args = ap.parse_args()

    total_ok = total_n = 0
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
            mp = diff_mapping(old_path, new_path)
            ok = 0
            for orig, expected_set in locs:
                got = mp.get(orig, -1)
                good = got in expected_set
                expected = min(expected_set) if len(expected_set) == 1 else sorted(expected_set)
                ok += good
                if args.verbose:
                    print(f"    old {orig:>5d}  expected {str(expected):>9s}  "
                          f"diff {got:>5d}  {'OK' if good else 'WRONG'}")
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
