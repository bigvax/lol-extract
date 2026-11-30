#!/usr/bin/env python3
"""Reproduce the first 16 WRAITH reference cells using an empirical profile.
The geometry and index-13 exclusion were discovered on this same atlas;
only the colour/alpha profile is fitted on cells 0..3, then checked on
cells 4..15. This is NOT an implementation of the game's TLC blending.
"""
import argparse
import csv
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from monster_residual_palette_audit import read_frame, tiles


def compose(d, i):
    mask, idx = read_frame(d,i)
    mask, idx = mask.copy(), idx.copy()
    layer = i+17 if i < 13 else -1
    dx, dy = (-3,10) if 10 <= i < 13 else (0,0)
    if layer >= 0:
        lm, li = read_frame(d,layer)
        if lm.shape != mask.shape:
            raise ValueError('unexpected layer size')
        ys, xs = np.where(lm)
        y, x = ys+dy, xs+dx
        h, w = mask.shape
        ok = (y>=0)&(x>=0)&(y<h)&(x<w)
        mask[y[ok],x[ok]] = True
        idx[y[ok],x[ok]] = li[ys[ok],xs[ok]]
    excluded = int((mask & (idx==13)).sum())
    mask &= idx!=13
    return mask, idx, layer, dx, dy, excluded


def audit(probe, palette, references, output, profile_path):
    d = probe/'WRAITH'/'diagnostic'
    b = palette.read_bytes()
    if len(b)!=768 or max(b)>63:
        raise ValueError('expected 768-byte VGA palette')
    rgb = np.frombuffer(b,dtype=np.uint8).reshape(256,3).copy()*4
    with zipfile.ZipFile(references) as z:
        ref = np.asarray(Image.open(z.open('wraitht.png')).convert('RGBA'))
    cells = tiles(ref,read_frame(d,0)[0].shape)
    if len(cells)!=16:
        raise ValueError('expected sixteen cells')
    observed = {}
    for i,t in enumerate(cells[:4]):
        m,idx,*_ = compose(d,i)
        if not np.array_equal(m,t[:,:,3]>0):
            raise ValueError(f'training mask mismatch: {i}')
        for c in np.unique(idx[m]):
            colors = np.unique(t[m&(idx==c)],axis=0)
            if len(colors)!=1 or (int(c) in observed and not np.array_equal(observed[int(c)],colors[0])):
                raise ValueError(f'nonconstant reference colour: {c}')
            observed[int(c)] = colors[0]
    profile = np.column_stack((rgb,np.full(256,255,dtype=np.uint8)))
    for c,value in observed.items():
        profile[c] = value
    profile[13,3] = 0
    with profile_path.open('w',newline='') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(['index','native_r','native_g','native_b','reference_r','reference_g','reference_b','alpha','provenance'])
        for c in sorted(set(observed)|{13}):
            w.writerow([c,*rgb[c],*profile[c], 'geometry hypothesis' if c==13 else 'cells 0-3'])
    with output.open('w',newline='') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(['cell','partition','layer_frame','dx','dy','excluded_index13','mask_missing','mask_extra','matched_pixels','native_rgb_mae','profile_rgb_mae','profile_alpha_mismatch','profile_rgba_mismatch','unseen_index_pixels'])
        for i,t in enumerate(cells):
            m,idx,layer,dx,dy,excluded = compose(d,i)
            target=t[:,:,3]>0
            common=m&target
            native=int(np.abs(rgb[idx[common]].astype(np.int16)-t[common,:3]).sum())
            actual=profile[idx[common]]
            expected=t[common]
            diff=np.abs(actual.astype(np.int16)-expected)
            n=int(common.sum())
            w.writerow([i,'fit' if i<4 else 'holdout',layer,dx,dy,excluded,int((~m&target).sum()),int((m&~target).sum()),n,f'{native/(3*n):.6f}',f'{diff[:,:3].sum()/(3*n):.6f}',int((diff[:,3]!=0).sum()),int((diff!=0).any(axis=1).sum()),int((~np.isin(idx[common],list(observed))).sum())])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('probe','palette','references','output','profile'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    audit(a.probe,a.palette,a.references,a.output,a.profile)

if __name__=='__main__':
    main()
