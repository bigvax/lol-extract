#!/usr/bin/env python3
"""Fixed-configuration residual RGB search after neutral background mapping.
Use first 16 reference cells, exact masks, and optional single same-index
layer. All native 768-byte six-bit PAL/COL files are candidates. A palette
fit is evidence about a reference, not proof of native game usage.
"""
import argparse
import csv
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from monster_background_audit import recolor

NAMES = {'flspider':'FLSPIDER', 'bandit':'BANDIT', 'ratman':'RATMAN',
         'drkcmndr':'DRKCMNDR', 'amazonq':'AMAZON'}


def read_frame(d, i):
    p = d / f'raw-{i}.png'
    if not p.exists():
        return None
    with Image.open(p) as im:
        mask = np.asarray(im.convert('RGBA'))[:, :, 3] > 0
    idx = np.frombuffer((d / f'indices-{i}.bin').read_bytes(), dtype=np.uint8).reshape(mask.shape)
    return mask, idx


def tiles(ref, shape):
    h, w = shape
    if ref.shape[0] % h or ref.shape[1] % w:
        raise ValueError('reference grid does not divide by frame dimensions')
    cols = ref.shape[1] // w
    return [ref[i//cols*h:(i//cols+1)*h, i%cols*w:(i%cols+1)*w]
            for i in range(min(16, cols*(ref.shape[0]//h)))]


def palettes(resources):
    groups = {}
    for p in sorted(resources.rglob('*')):
        if not p.is_file() or p.suffix.upper() not in ('.PAL', '.COL'):
            continue
        b = p.read_bytes()
        if len(b) == 768 and max(b) <= 63:
            groups.setdefault(b, []).append(str(p.relative_to(resources)))
    names, colors = [], []
    for b, paths in groups.items():
        rgb = np.frombuffer(b, dtype=np.uint8).reshape(256, 3).astype(np.int16)
        for scale, pal in [('shift2', rgb*4), ('full255', rgb*255//63),
                           ('replicate', (rgb<<2)|(rgb&3))]:
            names.append((';'.join(paths), scale))
            colors.append(pal)
    return names, np.stack(colors)


def audit(probe, resources, references, output):
    names, rgb = palettes(resources)
    with zipfile.ZipFile(references) as z, output.open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['reference','rank','palette_aliases','scale','variant','background','cells','pixels','exact_cells','rgb_mae'])
        for name, resource in NAMES.items():
            d = probe / resource / 'diagnostic'
            ref = np.asarray(Image.open(z.open(name+'.png')).convert('RGBA'))
            shape = read_frame(d, 0)[0].shape
            pairs = {}
            for i in range(16):
                m, idx = read_frame(d,i)
                for j in range(4):
                    extra = read_frame(d, 17+16*(j-1)+i) if j else None
                    if j and (extra is None or extra[0].shape != shape):
                        continue
                    layer, li = extra if extra is not None else (np.zeros(shape,dtype=bool), idx)
                    union = m | layer
                    for cell, t in enumerate(tiles(ref,shape)):
                        if union.any() and np.array_equal(union, t[:,:,3]>0):
                            # Preserve separate base/equipment palette semantics.
                            pairs.setdefault(cell, []).append((idx[union],layer[union],li[union],t[union,:3].astype(np.int16)))
            if not pairs:
                continue
            rows = []
            # Collapse equivalent lookup tables (missing variants are identity).
            luts = {}
            for v in range(8):
                lut = recolor(d,v)
                luts.setdefault(lut.tobytes(),v)
            for b, v in luts.items():
                lut = np.frombuffer(b,dtype=np.uint8)
                for bg in ('literal','zero'):
                    total = np.zeros(len(names), dtype=np.int64)
                    exact = np.zeros(len(names), dtype=np.int64)
                    pixels = 0
                    for candidates in pairs.values():
                        scores = []
                        for idx, layer, li, t in candidates:
                            mapped = lut[idx].copy()
                            if bg == 'zero':
                                mapped[mapped==255] = 0
                            mapped[layer] = li[layer]
                            # Count repeated (index, RGB) pairs rather than evaluating every pixel.
                            key = np.column_stack((mapped,t))
                            key, counts = np.unique(key,axis=0,return_counts=True)
                            diff = np.abs(rgb[:,key[:,0],:] - key[None,:,1:]).sum(axis=2)
                            scores.append(diff @ counts)
                        best = np.min(scores,axis=0)
                        total += best
                        exact += best==0
                        pixels += len(candidates[0][0])
                    for k,(pal,scale) in enumerate(names):
                        rows.append((int(total[k]),pal,scale,v,bg,int(exact[k]),pixels))
            for rank,(err,pal,scale,v,bg,exact,pixels) in enumerate(sorted(rows),1):
                w.writerow([name,rank,pal,scale,v,bg,len(pairs),pixels,exact,f'{err/(3*pixels):.6f}'])
            print(name, len(rows), 'configurations', 'best', sorted(rows)[0], flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('probe','resources','references','output'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    audit(a.probe,a.resources,a.references,a.output)

if __name__=='__main__':
    main()
