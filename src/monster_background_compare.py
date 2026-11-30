#!/usr/bin/env python3
"""Paired RGB comparison of zero-background and ordinary monster exports.

Compare the same candidate pools (level, variant, base frame, optional single
layer) on exact silhouette matches in the first 16 reference cells. Report
best RGB errors for both modes and the new error on the old winning candidate.
A row with no matching silhouette is explicitly marked, not treated as zero.
"""
import argparse
import csv
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ALIASES = {'swampcitw': 'swampcit', 'wraitht': 'wraith', 'aparitint': 'aparitin',
           'tcabalt': 'tcabal', 'amazonq': 'amazon'}


def candidates(before, after, name, size):
    for folder in sorted(before.glob('*/' + name.upper())):
        other = after / folder.relative_to(before)
        variants = [folder, *sorted(folder.glob('variant-*'))]
        for variant in variants:
            dest = other / variant.relative_to(folder)
            for i in range(16):
                frame = variant / f'frame-{i}.png'
                if not frame.exists():
                    continue
                a = Image.open(frame).convert('RGBA')
                b = Image.open(dest / frame.name).convert('RGBA')
                if a.size != size or b.size != size:
                    continue
                for layer in range(4):
                    x, y = a.copy(), b.copy()
                    if layer:
                        f = f'frame-{17 + 16*(layer-1) + i}.png'
                        if not (folder / f).exists():
                            continue
                        la = Image.open(folder / f).convert('RGBA')
                        lb = Image.open(other / f).convert('RGBA')
                        if la.size != size or lb.size != size:
                            continue
                        x.alpha_composite(la)
                        y.alpha_composite(lb)
                    xa, ya = np.asarray(x), np.asarray(y)
                    mask = xa[:, :, 3] > 0
                    if not np.array_equal(mask, ya[:, :, 3] > 0):
                        raise ValueError(f'changed mask: {frame}, layer {layer}')
                    if mask.any():
                        yield xa, ya, mask


def compare(before, after, references, output):
    with zipfile.ZipFile(references) as z, output.open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['reference', 'status', 'matched_cells', 'pixels', 'old_exact_cells',
                    'new_exact_cells', 'old_best_mae', 'new_on_old_winner_mae', 'new_best_mae'])
        for n in sorted(z.namelist()):
            if not n.lower().endswith('.png'):
                continue
            key = ALIASES.get(Path(n).stem, Path(n).stem)
            ref = Image.open(z.open(n)).convert('RGBA')
            # Determine grid dimensions from matching resource frame zero(s).
            sizes = set()
            for p in before.glob('*/' + key.upper() + '/frame-0.png'):
                with Image.open(p) as im:
                    if ref.width % im.width == 0 and ref.height % im.height == 0:
                        sizes.add(im.size)
            if len(sizes) != 1:
                w.writerow([n, 'missing-or-ambiguous-grid', 0, 0, 0, 0, '', '', ''])
                continue
            cw, ch = next(iter(sizes))
            cells = []
            for i in range(min(16, (ref.width//cw)*(ref.height//ch))):
                x, y = i%(ref.width//cw)*cw, i//(ref.width//cw)*ch
                r = np.asarray(ref.crop((x, y, x+cw, y+ch)))
                m = r[:, :, 3] > 0
                if m.any():
                    cells.append((m, r[m, :3].astype(np.int16)))
            best = [None] * len(cells)
            for a, b, m in candidates(before, after, key, (cw,ch)):
                for i, (mask, target) in enumerate(cells):
                    if not np.array_equal(m, mask):
                        continue
                    old = int(np.abs(a[m,:3].astype(np.int16)-target).sum())
                    new = int(np.abs(b[m,:3].astype(np.int16)-target).sum())
                    previous = best[i]
                    if previous is None:
                        best[i] = (old, new, new, int(m.sum()))
                    else:
                        # Resolve baseline ties by best new error, explicitly.
                        old_pair = min((old, new), previous[:2])
                        best[i] = (*old_pair, min(new, previous[2]), previous[3])
            rows = [v for v in best if v is not None]
            if not rows:
                w.writerow([n, 'no-exact-mask', 0, 0, 0, 0, '', '', ''])
                continue
            old, fixed, new, pixels = map(sum, zip(*rows))
            w.writerow([n, 'matched', len(rows), pixels, sum(v[0]==0 for v in rows),
                        sum(v[2]==0 for v in rows), f'{old/(3*pixels):.6f}',
                        f'{fixed/(3*pixels):.6f}', f'{new/(3*pixels):.6f}'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('before', 'after', 'references', 'output'):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    compare(a.before, a.after, a.references, a.output)


if __name__ == '__main__':
    main()
