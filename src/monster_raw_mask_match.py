#!/usr/bin/env python3
"""Compare pre-filter SHP masks with rendered masks for MOLDER."""
import argparse,csv,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def mask(p):
    return np.asarray(Image.open(p).convert('RGBA'))[:,:,3]>0

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('probe',type=Path);p.add_argument('reference',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    with zipfile.ZipFile(a.reference) as z:
        ref=mask(z.open(next(n for n in z.namelist() if Path(n).stem.lower()=='molder')))
    h,w=mask(a.probe/'frame-0.png').shape
    if ref.shape[0]%h or ref.shape[1]%w: raise ValueError('incompatible grid')
    cols=ref.shape[1]//w
    with a.output.open('w') as f:
        out=csv.writer(f,delimiter='\t');out.writerow(['cell','reference','filtered_missing','filtered_extra','raw_missing','raw_extra','restored_zero','restored_255'])
        for i in range(16):
            y,x=divmod(i,cols);r=ref[y*h:(y+1)*h,x*w:(x+1)*w]
            ids=[i,17+i]; filtered=np.zeros_like(r);raw=np.zeros_like(r);zero=np.zeros_like(r);high=np.zeros_like(r)
            for j in ids:
                filtered |= mask(a.probe/f'frame-{j}.png');raw |= mask(a.probe/'diagnostic'/f'raw-{j}.png')
                m=np.asarray(Image.open(a.probe/'diagnostic'/f'mask-{j}.png').convert('RGBA'));zero |= m[:,:,1]>0;high |= m[:,:,0]>0
            out.writerow([i,r.sum(),(r&~filtered).sum(),(filtered&~r).sum(),(r&~raw).sum(),(raw&~r).sum(),(r&~filtered&zero).sum(),(r&~filtered&high).sum()])
if __name__=='__main__':main()
