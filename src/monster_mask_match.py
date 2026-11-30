#!/usr/bin/env python3
"""MOLDER alpha-mask audit; compare union, missing and extra pixels."""
import argparse,csv,itertools,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('exported',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 folder=a.exported/'LEVEL17/MOLDER'
 frames={int(x.stem.split('-')[1]):np.asarray(Image.open(x).convert('RGBA'))[:,:,3] for x in folder.glob('frame-*.png')}
 h,w=frames[0].shape
 with zipfile.ZipFile(a.references) as z:
  name=next(n for n in z.namelist() if Path(n).stem.lower()=='molder')
  ref=np.asarray(Image.open(z.open(name)).convert('RGBA'))[:,:,3]
 if ref.shape[0]%h or ref.shape[1]%w:raise ValueError('reference grid mismatch')
 cols=ref.shape[1]//w
 with a.output.open('w') as f:
  out=csv.writer(f,delimiter='\t');out.writerow(['cell','reference_pixels','base_missing','base_extra','slot1_missing','slot1_extra','best_missing','best_extra','best_slots','best_iou','reference_alpha_values'])
  for i in range(16):
   y,x=divmod(i,cols);r0=ref[y*h:(y+1)*h,x*w:(x+1)*w];r=r0>0;b=frames[i]>0
   layers={s:frames[17+16*(s-1)+i]>0 for s in range(1,5) if 17+16*(s-1)+i in frames}
   def counts(m):return int(np.count_nonzero(r&~m)),int(np.count_nonzero(m&~r))
   def score(m):return np.count_nonzero(r&m)/max(1,np.count_nonzero(r|m))
   candidates=[]
   for k in range(len(layers)+1):
    for seq in itertools.combinations(layers,k):
     m=b.copy()
     for s in seq:m|=layers[s]
     candidates.append((score(m),-k,seq,m))
   val,_,seq,m=max(candidates,key=lambda c:c[:2]);one=b|layers.get(1,np.zeros_like(b))
   out.writerow([i,int(r.sum()),*counts(b),*counts(one),*counts(m),','.join(map(str,seq)),f'{val:.6f}',','.join(map(str,np.unique(r0)))])
if __name__=='__main__':main()
