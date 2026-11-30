#!/usr/bin/env python3
"""Rank display-palette brightness on the fixed native matches from the legacy audit.
ScummVM generateBrightnessPalette: only entries 0..127 are scaled. Enumerate
unique factors from brightness 0..8 with lamp modifier disabled or 0,2,4,6.
This is an atlas fit, not proof that the original game used the winning settings.
"""
import argparse
import collections
import csv
from pathlib import Path
import numpy as np
from monster_residual_palette_audit import palettes


def brightness_factors():
    out=collections.defaultdict(list)
    for b in range(9):
        base=(8-b)<<5
        out[base].append(f'{b}:off')
        for modifier in (0,2,4,6):
            f=max(0,256-(((modifier<<5)*(256-base))>>8))
            out[f].append(f'{b}:{modifier}')
    return dict(sorted(out.items()))


def audit(resources,detail,output):
    names,_=palettes(resources)
    groups=collections.defaultdict(collections.Counter)
    with detail.open() as f:
        for r in csv.DictReader(f,delimiter='\t'):
            if r['mode']=='native':
                key=tuple(int(r[k]) for k in ('mapped_index','target_r','target_g','target_b'))
                groups[r['reference']][key]+=int(r['pixels'])
    factors=brightness_factors()
    with output.open('w',newline='') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(['reference','rank','palette_aliases','scale','factor_256','brightness_lamp_aliases','pixels','rgb_mae'])
        for name,group in groups.items():
            key=np.array(list(group),dtype=np.int32)
            counts=np.array(list(group.values()),dtype=np.int64)
            n=int(counts.sum())
            result=[]
            for p,scale in names:
                if scale!='shift2':continue
                pal=np.frombuffer((resources/p.split(';')[0]).read_bytes(),dtype=np.uint8).reshape(256,3).astype(np.int32)
                for factor,aliases in factors.items():
                    display=pal.copy();display[:128]=display[:128]*factor//256
                    for s in ('shift2','full255','replicate'):
                        rgb=display*4 if s=='shift2' else display*255//63 if s=='full255' else (display<<2)|(display&3)
                        e=int(np.abs(rgb[key[:,0]]-key[:,1:]).sum(axis=1)@counts)
                        result.append((e,p,s,factor))
            result.sort()
            for rank,(err,p,s,factor) in enumerate(result,1):
                w.writerow([name,rank,p,s,factor,';'.join(factors[factor]),n,f'{err/(n*3):.6f}'])
            print(name,len(result),'best',result[0],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('resources','detail','output'):p.add_argument(name,type=Path)
    a=p.parse_args()
    audit(a.resources,a.detail,a.output)

if __name__=='__main__':main()
