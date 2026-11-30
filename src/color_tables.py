#!/usr/bin/env python3
"""Audit raw VGA color triples and indexed 256x256 lookup tables."""
import argparse
import csv
import hashlib
from pathlib import Path


def audit(root):
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.name.upper() not in {'MONSTERS.PAL', 'BLEND.TAB', 'BLEND2.TAB'}:
            continue
        b = p.read_bytes()
        row = [p.relative_to(root), len(b), hashlib.sha256(b).hexdigest()]
        if p.suffix.upper() == '.TAB' and len(b) == 65536:
            yield row + ['indexed lookup candidate', len(set(b)), sum(b[i*256+j] == b[j*256+i] for i in range(256) for j in range(256)), sum(b[i*257] == i for i in range(256)), '']
        elif p.suffix.upper() == '.PAL' and b and len(b)%3 == 0 and max(b)<=63:
            yield row + ['VGA RGB triples; grouping unverified', '', '', '', len(b)//3]
        else:
            yield row + ['unrecognized', '', '', '', '']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    a = parser.parse_args()
    if not a.root.is_dir():
        parser.error('root must be a directory')
    with a.output.open('x', encoding='utf-8', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['resource','bytes','sha256','status','distinct_indices','symmetric_cells','identity_diagonal','rgb_triples'])
        w.writerows(audit(a.root))


if __name__ == '__main__':
    main()
