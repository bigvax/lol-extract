#!/usr/bin/env python3
"""Audit cross-frame decoration candidates for MOLDER (unshifted alpha masks)."""
import argparse,csv,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('exported',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 folder=a.exported/'LEVEL17/MOLDER'
 frames={int(x.stem.split('-')[1]):np.asarray(Image.open(x).convert('RGBA'))[:,:,3]>0 for x in folder.glob('frame-*.png')}
 h,w=frames[0].shape
 with zipfile.ZipFile(a.references) as z:
  name=next(n for n in z.namelist() if Path(n).stem.lower()=='molder');ref=np.asarray(Image.open(z.open(name)).convert('RGBA'))[:,:,3]>0
 assert ref.shape[0]%h==0 and ref.shape[1]%w==0
 cols=ref.shape[1]//w
 with a.output.open('w') as f:
  out=csv.writer(f,delimiter='\t');out.writerow(['cell','baseline_missing','best_missing','best_extra','candidate_frame','baseline_iou','best_iou'])
  for i in range(16):
   y,x=divmod(i,cols);r=ref[y*h:(y+1)*h,x*w:(x+1)*w];b=frames[i]|frames.get(17+i,np.zeros_like(r))
   def score(m):
    missing=int((r&~m).sum());extra=int((m&~r).sum());return (int((r&m).sum())/max(1,int((r|m).sum())),missing,extra)
   baseline=score(b);best=baseline;candidate='none'
   for j,layer in sorted(frames.items()):
    if j<17:continue
    s=score(b|layer)
    if s[0]>best[0]:best=s;candidate=j
   out.writerow([i,baseline[1],best[1],best[2],candidate,f'{baseline[0]:.6f}',f'{best[0]:.6f}'])
if __name__=='__main__':main()
