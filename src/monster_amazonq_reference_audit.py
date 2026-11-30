#!/usr/bin/env python3
"""Diagnose AMAZONQ atlas fit; no engine recolor or transparency rule implied.
Compare standard variants and an empirical hybrid on the same 16 cells.
The atlas was used to discover geometry and hybrid, so this is not an
independent engine validation. Alpha is compared as a binary silhouette.
"""
import argparse
import csv
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image
from monster_background_audit import recolor
from monster_residual_palette_audit import read_frame, tiles


def overlay(mask, indices, layer, dx, dy, exclude=None):
    """Overlay literal equipment indices, clipping to the base canvas."""
    mask, indices = mask.copy(), indices.copy()
    if layer is None:
        return mask, indices
    lm, li = layer
    if lm.shape != mask.shape:
        raise ValueError('layer dimensions differ from base')
    if exclude is not None:
        lm = lm & (li != exclude)
    y, x = np.where(lm)
    yy, xx = y + dy, x + dx
    valid = (yy >= 0) & (xx >= 0) & (yy < mask.shape[0]) & (xx < mask.shape[1])
    mask[yy[valid], xx[valid]] = True
    indices[yy[valid], xx[valid]] = li[y[valid], x[valid]]
    return mask, indices


def score(mask, indices, target, rgb):
    tm = target[:, :, 3] > 0
    common = mask & tm
    diff = np.abs(rgb[indices[common]] - target[common, :3].astype(np.int16))
    return (int((tm & ~mask).sum()), int((mask & ~tm).sum()),
            int(common.sum()), int(np.any(diff, axis=1).sum()), int(diff.sum()))


def geometry_search(mask, indices, layer, target, rgb, radius):
    """Rank no layer and same-index layer shifts by mask error, RGB, distance."""
    initial = score(mask, indices, target, rgb)
    best = (initial[0]+initial[1], initial[4], 0, 0, 0, 0)
    if layer is not None and layer[0].any():
        for dy in range(-radius, radius+1):
            for dx in range(-radius, radius+1):
                m, idx = overlay(mask, indices, layer, dx, dy)
                s = score(m, idx, target, rgb)
                best = min(best, (s[0]+s[1], s[4], abs(dx)+abs(dy), 1, dx, dy))
    return best[3:]


def audit(probe, palette, references, report, summary, radius):
    b = palette.read_bytes()
    if len(b) != 768 or max(b) > 63:
        raise ValueError('expected 768-byte VGA palette')
    rgb = np.frombuffer(b, np.uint8).reshape(256, 3).astype(np.int16)*4
    d = probe / 'AMAZON' / 'diagnostic'
    with zipfile.ZipFile(references) as z:
        ref = np.asarray(Image.open(z.open('amazonq.png')).convert('RGBA'))
    frames = [read_frame(d, i) for i in range(16)]
    if any(f is None for f in frames):
        raise ValueError('missing base frame')
    cells = tiles(ref, frames[0][0].shape)
    if len(cells) != 16:
        raise ValueError('expected sixteen cells')
    layers = [read_frame(d, i+17) for i in range(16)]
    luts = {f'variant-{v}': recolor(d, v) for v in range(8)}
    hybrid = luts['variant-3'].copy()
    hybrid[66:71] = luts['variant-2'][66:71]
    luts['hybrid'] = hybrid
    # PlotType37 on a zero background at neutral lighting, base only.
    for lut in luts.values():
        lut[lut == 255] = 0
    geometry = [geometry_search(m, hybrid[idx], layer, t, rgb, radius)
                for (m, idx), layer, t in zip(frames, layers, cells)]
    modes = list(luts) + ['hybrid-frame3-exception']
    totals = {mode: np.zeros(7, dtype=np.int64) for mode in modes}
    with report.open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['mode','cell','layer_frame','dx','dy','excluded_layer_index',
                    'mask_missing','mask_extra','common_pixels','rgb_mismatch_pixels',
                    'rgb_absolute_error','rgb_mae'])
        for mode in modes:
            lut = hybrid if mode == 'hybrid-frame3-exception' else luts[mode]
            for i, ((m, idx), layer, t, (use, dx, dy)) in enumerate(zip(frames, layers, cells, geometry)):
                exclude = 69 if mode == 'hybrid-frame3-exception' and i == 3 else None
                mm, ii = overlay(m, lut[idx], layer if use else None, dx, dy, exclude)
                missing, extra, n, mismatch, error = score(mm, ii, t, rgb)
                totals[mode] += [missing, extra, n, mismatch, error,
                                 int(missing+extra == 0), int(missing+extra+mismatch == 0)]
                w.writerow([mode,i,i+17 if use else -1,dx,dy,'' if exclude is None else exclude,
                            missing,extra,n,mismatch,error,f'{error/(3*n):.9f}' if n else ''])
    with summary.open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['mode','mask_missing','mask_extra','common_pixels','rgb_mismatch_pixels',
                    'rgb_absolute_error','exact_masks','exact_rgb_and_mask','rgb_mae'])
        for mode, values in totals.items():
            w.writerow([mode,*values,f'{values[4]/(3*values[2]):.9f}' if values[2] else ''])
            print(mode, values.tolist(), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('probe','palette','references','report','summary'):
        p.add_argument(name, type=Path)
    p.add_argument('--radius', type=int, default=12)
    a = p.parse_args()
    if not 0 <= a.radius <= 32:
        p.error('radius must be between 0 and 32')
    audit(a.probe, a.palette, a.references, a.report, a.summary, a.radius)


if __name__ == '__main__':
    main()
