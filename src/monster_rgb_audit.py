#!/usr/bin/env python3
"""Compare RGB on identical silhouettes, excluding remap metadata frame 16."""
import argparse,csv,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('exported',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 aliases={'swampcitw':'swampcit','wraitht':'wraith','aparitint':'aparitin','tcabalt':'tcabal','amazonq':'amazon'}
 with zipfile.ZipFile(a.references) as z,a.output.open('w') as f:
  w=csv.writer(f,delimiter='\t');w.writerow(['reference','folder','cell','frame','layer','pixels','exact_rgb_pct','rgb_mae'])
  for n in z.namelist():
   if not n.endswith('.png'):continue
   key=aliases.get(Path(n).stem,Path(n).stem);ref=Image.open(z.open(n)).convert('RGBA')
   for folder in sorted(a.exported.glob('*/'+key.upper())):
    frames={int(x.stem.split('-')[1]):Image.open(x).convert('RGBA') for x in folder.glob('frame-*.png')}
    if 0 not in frames:continue
    cw,ch=frames[0].size
    if ref.width%cw or ref.height%ch:continue
    candidates=[]
    for i in range(16):
     if i not in frames:continue
     for layer in range(4):
      j=17+16*(layer-1)+i
      if layer and (j not in frames or frames[j].size!=(cw,ch)):continue
      im=frames[i].copy()
      if layer:im.alpha_composite(frames[j])
      b=np.asarray(im);candidates.append((i,layer,b,b[:,:,3]>0))
    for cell in range(min(16,(ref.width//cw)*(ref.height//ch))):
     x=cell%(ref.width//cw)*cw;y=cell//(ref.width//cw)*ch;r=np.asarray(ref.crop((x,y,x+cw,y+ch)));m=r[:,:,3]>0
     if not m.any():continue
     matches=[]
     for i,layer,b,bm in candidates:
      if not np.array_equal(m,bm):continue
      d=np.abs(r[m,:3].astype('int16')-b[m,:3].astype('int16'));matches.append((float(d.mean()),-float((d==0).all(axis=1).mean()),i,layer))
     if matches:
      mae,exact,i,layer=min(matches);w.writerow([n,folder.relative_to(a.exported),cell,i,layer,int(m.sum()),f'{-100*exact:.3f}',f'{mae:.4f}'])
if __name__=='__main__':main()
