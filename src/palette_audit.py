#!/usr/bin/env python3
"""Inventory VGA palettes and compare them to the PLAYFLD.CPS baseline."""
import argparse
import csv
import hashlib
from pathlib import Path


def palette(path):
    data = path.read_bytes()
    if path.suffix.upper() == '.CPS':
        if len(data) < 778 or int.from_bytes(data[8:10], 'little') != 768:
            raise ValueError('no 768-byte CPS palette')
        data = data[10:778]
    if len(data) != 768 or max(data) > 63:
        raise ValueError('not a single 256-color VGA palette')
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    paths = sorted(x for x in args.root.rglob('*') if x.is_file() and (x.suffix.upper() == '.PAL' or x.name.upper() == 'PLAYFLD.CPS'))
    bases = {palette(x) for x in paths if x.name.upper() == 'PLAYFLD.CPS'}
    base = next(iter(bases)) if len(bases) == 1 else None
    with args.output.open('x', encoding='utf-8', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['resource','file_bytes','palette_sha256','changed_colors_vs_playfld','changed_indices','status'])
        for x in paths:
            try:
                data = palette(x)
            except ValueError as e:
                w.writerow([x.relative_to(args.root), x.stat().st_size, '', '', '', str(e)])
                continue
            changed = [i for i in range(256) if data[3*i:3*i+3] != base[3*i:3*i+3]] if base is not None else None
            w.writerow([x.relative_to(args.root), x.stat().st_size, hashlib.sha256(data).hexdigest(), len(changed) if changed is not None else '', ','.join(map(str,changed)) if changed is not None else '', 'valid VGA palette'])


if __name__ == '__main__':
    main()
