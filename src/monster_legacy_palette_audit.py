#!/usr/bin/env python3
"""Compare native local palette lookup with a deliberately limited (<16) lookup.
The latter models one observed WestPak2 branch, not the complete executable.
Use identical silhouette candidates and fixed configurations across cells.
"""
import argparse
import csv
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from monster_residual_palette_audit import palettes, read_frame, tiles
from monster_background_audit import recolor

NAMES = {'bandit':'BANDIT', 'drkcmndr':'DRKCMNDR', 'amazonq':'AMAZON'}


def load_frame(d, i):
    f = read_frame(d, i)
    if f is None:
        return None
    mask, idx = f
    encoded = np.frombuffer((d / f'encoded-{i}.bin').read_bytes(), dtype=np.uint8).reshape(mask.shape)
    local = np.frombuffer((d / f'local-{i}.bin').read_bytes(), dtype=np.uint8)
    limited = idx.copy()
    if len(local):
        assert np.array_equal(local[encoded[mask]], idx[mask]), 'native mapping mismatch'
        use_encoded = mask & (encoded >= 16)
        limited[use_encoded] = encoded[use_encoded]
    else:
        assert np.array_equal(encoded[mask], idx[mask]), 'unmapped index mismatch'
    return mask, idx, limited


def candidates(d, ref):
    shape = load_frame(d, 0)[0].shape
    cells = tiles(ref, shape)
    pairs = {}
    for i in range(16):
        m, idx, limited = load_frame(d, i)
        for j in range(4):
            extra = load_frame(d, 17+16*(j-1)+i) if j else None
            if j and (extra is None or extra[0].shape != shape):
                continue
            layer, li, ll = extra if extra is not None else (np.zeros(shape, dtype=bool), idx, limited)
            union = m | layer
            for cell, t in enumerate(cells):
                if union.any() and np.array_equal(union, t[:,:,3]>0):
                    pairs.setdefault(cell, []).append((i,j,idx[union],limited[union],layer[union],li[union],ll[union],t[union,:3].astype(np.int16)))
    return pairs


def mapped_indices(row, lut, mode, bg):
    _,_,idx,limited,layer,li,ll,_ = row
    mapped = lut[limited if mode=='limited16' else idx].copy()
    if bg == 'zero':
        mapped[mapped==255] = 0
    mapped[layer] = (ll if mode=='limited16' else li)[layer]
    return mapped


def audit(probe, resources, references, output, detail):
    names, rgb = palettes(resources)
    with zipfile.ZipFile(references) as z, output.open('w', newline='') as f, detail.open('w', newline='') as df:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        dw = csv.writer(df, delimiter='\t', lineterminator='\n')
        w.writerow(['reference','mode','rank','palette_aliases','scale','variant','background','cells','pixels','exact_cells','rgb_mae'])
        dw.writerow(['reference','mode','cell','base_frame','layer_slot','mapped_index','target_r','target_g','target_b','pixels','predicted_r','predicted_g','predicted_b','rgb_absolute_error'])
        for name, resource in NAMES.items():
            d = probe/resource/'diagnostic'
            ref = np.asarray(Image.open(z.open(name+'.png')).convert('RGBA'))
            pairs = candidates(d, ref)
            if not pairs:
                raise ValueError(f'no exact masks: {name}')
            pixels = sum(len(rows[0][2]) for rows in pairs.values())
            luts = {}
            for v in range(8):
                luts.setdefault(recolor(d,v).tobytes(),v)
            for mode in ('native','limited16'):
                rows = []
                for b,v in luts.items():
                    lut = np.frombuffer(b,dtype=np.uint8)
                    for bg in ('literal','zero'):
                        total = np.zeros(len(names), dtype=np.int64)
                        exact = np.zeros(len(names), dtype=np.int64)
                        for group in pairs.values():
                            scores = []
                            for row in group:
                                mapped = mapped_indices(row,lut,mode,bg)
                                key,counts = np.unique(np.column_stack((mapped,row[-1])),axis=0,return_counts=True)
                                scores.append(np.abs(rgb[:,key[:,0],:]-key[None,:,1:]).sum(axis=2) @ counts)
                            best = np.min(scores,axis=0)
                            total += best
                            exact += best==0
                        for k,(pal,scale) in enumerate(names):
                            rows.append((int(total[k]),pal,scale,v,bg,int(exact[k]),k))
                rows.sort()
                for rank,(err,pal,scale,v,bg,exact,k) in enumerate(rows,1):
                    w.writerow([name,mode,rank,pal,scale,v,bg,len(pairs),pixels,exact,f'{err/(3*pixels):.6f}'])
                err,pal,scale,v,bg,exact,k=rows[0]
                print(name,mode,len(rows),'best',f'{err/(3*pixels):.6f}',pal,scale,v,bg,flush=True)
                lut=recolor(d,v)
                for cell,group in sorted(pairs.items()):
                    row=min(group,key=lambda r: int(np.abs(rgb[k,mapped_indices(r,lut,mode,bg)]-r[-1]).sum()))
                    mapped=mapped_indices(row,lut,mode,bg)
                    key,counts=np.unique(np.column_stack((mapped,row[-1])),axis=0,return_counts=True)
                    for entry,n in zip(key,counts):
                        c=int(entry[0]); predicted=rgb[k,c]; target=entry[1:]
                        dw.writerow([name,mode,cell,row[0],row[1],c,*target,int(n),*predicted,int(np.abs(predicted-target).sum()*n)])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('probe','resources','references','output','detail'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    audit(a.probe,a.resources,a.references,a.output,a.detail)

if __name__=='__main__': main()
