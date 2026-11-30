#!/usr/bin/env python3
"""Rank native level lighting and display brightness on exact silhouette matches.
Probe PNGs must come from lol-monster-probe; indices are pre-remap.
"""
import argparse,csv,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('probe',type=Path);p.add_argument('resources',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 levels={'flspider':[8,9],'avianwrm':[15],'amazon':[18],'amazonq':[18]}
 lighting={r['level']:r for r in csv.DictReader((a.resources/'level-palettes/lighting.tsv').open(),delimiter='\t')}
 with zipfile.ZipFile(a.references) as z,a.output.open('w') as out:
  w=csv.writer(out,delimiter='\t');w.writerow(['reference','rank','level','light','brightness','scale','variant','frames','pixels','rgb_mae'])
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
    for level in levels[name]:
     key=f'LEVEL{level}'; b=(a.resources/'level-palettes'/f'{key}.PAL').read_bytes()
     pal=np.frombuffer(b,dtype=np.uint8).reshape(256,3).astype(np.int32)
     color=int(lighting[key]['special_color']); weight=int(lighting[key]['weight'])
     for light in range(8):
      overlay=np.arange(256)
      if light!=7:
       wgt=(max(0,100-light*weight)*255//100)>>1
       for c in range(1,128):
        target=pal[c]-((pal[c]-pal[color])*wgt>>7)
        dist=((pal[1:128]-target)**2).sum(axis=1);dist[c-1]=32768
        exact=np.flatnonzero(dist==0)
        overlay[c]=1+(exact[0] if len(exact) else np.flatnonzero(dist==dist.min())[-1])
      for brightness in range(8):
       display=pal.copy();display[:128]=display[:128]*(8-brightness)//8
       for scale in ('shift2','full255','replicate'):
        rgb=display*4 if scale=='shift2' else display*255//63 if scale=='full255' else (display<<2)|(display&3)
        best={}
        for cell,i,idx,r in pairs:
         err=int(np.abs(rgb[overlay[lut[idx]]]-r).sum());val=(err,len(idx))
         if cell not in best or val[0]<best[cell][0]:best[cell]=val
        n=sum(val[1] for val in best.values());rows.append((sum(val[0] for val in best.values())/(3*n),key,light,brightness,scale,v,len(best),n))
   for rank,(mae,key,light,brightness,scale,v,n,pixels) in enumerate(sorted(rows),1):w.writerow([name,rank,key,light,brightness,scale,v,n,pixels,f'{mae:.6f}'])
if __name__=='__main__':main()
