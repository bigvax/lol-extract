#!/usr/bin/env python3
"""Compare empirical WRAITH RGBA profile against generated floppy FX tables.
The table is for the selected display palette and does not reconstruct a scene.
A TLC slot is a destination-index lookup, NOT an alpha value. Report whether
reference RGB is reachable on any indexed background, ignoring reference alpha.
"""
import argparse
import csv
from pathlib import Path
import numpy as np


def audit(profile,palette,effects,output):
    pal=np.frombuffer(palette.read_bytes(),dtype=np.uint8).reshape(256,3).astype(np.int16)*4
    t1=np.frombuffer((effects/'transparency1.bin').read_bytes(),dtype=np.uint8)
    t2=np.frombuffer((effects/'transparency2.bin').read_bytes(),dtype=np.uint8).reshape(20,256)
    if len(t1)!=256:raise ValueError('invalid transparency table 1')
    with profile.open() as src,output.open('w',newline='') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(['index','reference_alpha','fx_slot','reference_r','reference_g','reference_b','zero_background_index','zero_background_r','zero_background_g','zero_background_b','exact_rgb_backgrounds','minimum_rgb_mae'])
        for r in csv.DictReader(src,delimiter='\t'):
            c=int(r['index']);a=int(r['alpha']);slot=int(t1[c]);target=np.array([int(r['reference_'+k]) for k in 'rgb'],dtype=np.int16)
            if slot&128:
                indices=np.full(256,c,dtype=np.uint8)
            else:
                indices=t2[slot]
            rgb=pal[indices];err=np.abs(rgb-target).sum(axis=1)
            # RGB of an excluded transparent pixel is not evidence.
            w.writerow([c,a,slot if not slot&128 else '',*target,int(indices[0]),*rgb[0],int((err==0).sum()) if a else '',f'{err.min()/3:.6f}' if a else ''])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('profile','palette','effects','output'):p.add_argument(name,type=Path)
    a=p.parse_args()
    audit(a.profile,a.palette,a.effects,a.output)

if __name__=='__main__':main()
