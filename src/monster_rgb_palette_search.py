#!/usr/bin/env python3
"""Rank palettes and existing remap variants on exact silhouette matches.
Probe PNGs must come from lol-monster-probe; indices are pre-remap.
"""
import argparse,csv,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('probe',type=Path);p.add_argument('resources',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 palettes={}
 for f in sorted(a.resources.rglob('*')):
  if f.suffix.upper() not in ('.PAL','.COL'):continue
  b=f.read_bytes()
  if len(b)==768 and max(b)<=63:palettes.setdefault(b,[]).append(str(f.relative_to(a.resources)))
 with zipfile.ZipFile(a.references) as z,a.output.open('w') as out:
  w=csv.writer(out,delimiter='\t');w.writerow(['reference','rank','palette','scale','variant','frames','pixels','rgb_mae'])
  for name in ['flspider','avianwrm','amazon','amazonq']:
   folder=a.probe/('AMAZON' if name=='amazonq' else name.upper());ref=Image.open(z.open(name+'.png')).convert('RGBA'); pairs=[]
   for i in range(16):
    im=Image.open(folder/'diagnostic'/f'raw-{i}.png').convert('RGBA');cw,ch=im.size;m=np.asarray(im)[:,:,3]>0;idx=np.frombuffer((folder/'diagnostic'/f'indices-{i}.bin').read_bytes(),dtype=np.uint8).reshape(ch,cw)
    if ref.width%cw or ref.height%ch:continue
    for cell in range(min(16,ref.width//cw*(ref.height//ch))):
     x=cell%(ref.width//cw)*cw;y=cell//(ref.width//cw)*ch;r=np.asarray(ref.crop((x,y,x+cw,y+ch)))
     if m.any() and np.array_equal(m,r[:,:,3]>0):pairs.append((cell,i,idx[m],r[m,:3].astype(np.int16)))
   if not pairs:continue
   mw,mh=map(int,(folder/'diagnostic/matrix-size.txt').read_text().split());matrix=np.frombuffer((folder/'diagnostic/matrix.bin').read_bytes(),dtype=np.uint8).reshape(mh,mw)
   rows=[]
   for v in range(min(8,mw)):
    lut=np.arange(256,dtype=np.uint8)
    if v:
     seen=set()
     for row in matrix[:64]:
      c=int(row[0])
      if c not in seen:
       seen.add(c)
       if row[v]:lut[c]=row[v]
    for b,paths in palettes.items():
     pal=np.frombuffer(b,dtype=np.uint8).reshape(256,3).astype(np.int16)
     for scale in ('shift2','full255'):
      rgb=pal*4 if scale=='shift2' else pal*255//63
      best={}
      for cell,i,idx,r in pairs:
       err=int(np.abs(rgb[lut[idx]]-r).sum());val=(err,len(idx))
       if cell not in best or val[0]<best[cell][0]:best[cell]=val
      n=sum(val[1] for val in best.values());rows.append((sum(val[0] for val in best.values())/(3*n),';'.join(paths),scale,v,len(best),n))
   for rank,(mae,path,scale,v,n,pixels) in enumerate(sorted(rows),1):w.writerow([name,rank,path,scale,v,n,pixels,f'{mae:.6f}'])
if __name__=='__main__':main()
