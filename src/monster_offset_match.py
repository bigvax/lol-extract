#!/usr/bin/env python3
"""Audit same-frame decoration translations; diagnostic only."""
import argparse,csv,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('exported',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);p.add_argument('--radius',type=int,default=4);a=p.parse_args()
 if not 0<=a.radius<=16:p.error('radius must be 0..16')
 with zipfile.ZipFile(a.references) as z,a.output.open('w') as f:
  w=csv.writer(f,delimiter='\t');w.writerow(['reference','cell','base_iou','unshifted_iou','best_iou','slot','dx','dy'])
  for name in z.namelist():
   if Path(name).stem.lower()!='molder':continue
   ref=Image.open(z.open(name)).convert('RGBA');folder=a.exported/'LEVEL17/MOLDER'
   frames={int(x.stem.split('-')[1]):np.asarray(Image.open(x).convert('RGBA'))[:,:,3]>0 for x in folder.glob('frame-*.png')}
   h,c=frames[0].shape
   if ref.width%c or ref.height%h:raise ValueError('reference grid mismatch')
   cols=ref.width//c
   for i in range(16):
    x=i%cols*c;y=i//cols*h;r=np.asarray(ref.crop((x,y,x+c,y+h)))[:,:,3]>0;b=frames[i]
    def score(m):return np.count_nonzero(m&r)/max(1,np.count_nonzero(m|r))
    base=score(b);best=(base,0,0,0);unshifted=base
    for slot in range(1,5):
     layer=frames.get(17+16*(slot-1)+i)
     if layer is None:continue
     unshifted=max(unshifted,score(b|layer))
     for dy in range(-a.radius,a.radius+1):
      for dx in range(-a.radius,a.radius+1):
       shifted=np.zeros_like(layer);x0=max(0,dx);x1=min(c,c+dx);y0=max(0,dy);y1=min(h,h+dy)
       shifted[y0:y1,x0:x1]=layer[y0-dy:y1-dy,x0-dx:x1-dx]
       s=score(b|shifted)
       if (s,-abs(dx)-abs(dy))>(best[0],-abs(best[2])-abs(best[3])):best=(s,slot,dx,dy)
    w.writerow([Path(name).stem,i,f'{base:.4f}',f'{unshifted:.4f}',f'{best[0]:.4f}',*best[1:]])
if __name__=='__main__':main()
