#!/usr/bin/env python3
"""Compare compact matrices to the zero-padded ScummVM recolor layout.

Run on directories produced by lol-monster-probe. Column 8 is diagnostic
only: drawMonster selects flags & 7, so its eighth generated table is unused.
"""
import argparse
import csv
from pathlib import Path
import numpy as np


def audit(directory):
    d = directory / 'diagnostic'
    width, height = map(int, (d / 'matrix-size.txt').read_text().split())
    compact = np.frombuffer((d / 'matrix.bin').read_bytes(), dtype=np.uint8).reshape(height, width)
    # Equivalent to the first nine columns of a cleared 320-byte-stride page.
    page = np.zeros((64, 320), dtype=np.uint8)
    page[:min(height, 64), :min(width, 320)] = compact[:64, :320]
    locals_ = [np.frombuffer((d / f'local-{i}.bin').read_bytes(), dtype=np.uint8) for i in range(16)]
    for v in range(9):
        expected = np.arange(256, dtype=np.uint8)
        if v:
            for c in range(256):
                rows = np.flatnonzero(page[:, 0] == c)
                if len(rows) and page[rows[0], v]:
                    expected[c] = page[rows[0], v]
        actual = np.arange(256, dtype=np.uint8)
        if 0 < v < min(width, 8):
            seen = set()
            for row in compact[:64]:
                c = int(row[0])
                if c not in seen and row[v]:
                    actual[c] = row[v]
                seen.add(c)
        changed = sum(int(np.count_nonzero(expected[local] != local)) for local in locals_)
        diff = int(np.count_nonzero(expected != actual)) if v < 8 else ''
        local_diff = sum(int(np.count_nonzero(expected[local] != actual[local])) for local in locals_) if v < 8 else ''
        yield [directory.name, width, height, v, 'runtime' if v < 8 else 'unused-table',
               'base' if v == 0 else 'present' if v < width else 'zero-padded',
               len(locals_), sum(map(len, locals_)), changed, diff, local_diff]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('probe', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    directories = sorted(d for d in a.probe.iterdir() if (d / 'diagnostic/matrix.bin').is_file())
    if not directories:
        p.error('no probe matrices found')
    rows = [row for d in directories for row in audit(d)]
    with a.output.open('w', newline='') as out:
        w = csv.writer(out, delimiter='\t', lineterminator='\n')
        w.writerow(['monster','width','height','column','scope','cell_source','frames','local_entries',
                    'changed_local_entries','global_lut_differences','local_differences'])
        w.writerows(rows)
    if any(row[-2] or row[-1] for row in rows if row[4] == 'runtime'):
        raise SystemExit('Runtime matrix mismatch')
    print(f'PASS: {len(directories)} matrices; {sum(r[4] == "runtime" for r in rows)} runtime tables')


if __name__ == '__main__':
    main()
