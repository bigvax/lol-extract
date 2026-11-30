#!/usr/bin/env python3
"""Diagnostic search of same-frame equipment permutations against reference cells."""
import argparse,csv,itertools,zipfile
from pathlib import Path
from PIL import Image
from monster_reference_grid import mask,score

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('exported',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 targets={'molder':'MOLDER','bandit':'BANDIT','amazon':'AMAZON','amazonq':'AMAZON','swampcitw':'SWAMPCIT'}
 with zipfile.ZipFile(a.references) as z,a.output.open('w') as f:
  w=csv.writer(f,delimiter='\t');w.writerow(['reference','folder','cell','base_iou','best_iou','frame','layers','rgb_mae'])
  for n in z.namelist():
   key=Path(n).stem
   if key not in targets:continue
   ref=Image.open(z.open(n)).convert('RGBA')
   for folder in sorted(a.exported.glob('*/'+targets[key])):
    frames={int(x.stem.split('-')[1]):Image.open(x).convert('RGBA') for x in folder.glob('frame-*.png')}
    if 0 not in frames:continue
    cw,ch=frames[0].size
    if ref.width%cw or ref.height%ch:continue
    candidates=[]
    for i in range(16):
     if i not in frames:continue
     layers=[s for s in range(1,5) if 17+16*(s-1)+i in frames and frames[17+16*(s-1)+i].size==(cw,ch)]
     for k in range(len(layers)+1):
      for seq in itertools.permutations(layers,k):
       im=frames[i].copy()
       for s in seq:im.alpha_composite(frames[17+16*(s-1)+i])
       candidates.append((i,seq,im,mask(im)))
    cols=ref.width//cw
    for cell in range(min(16,cols*(ref.height//ch))):
     x=cell%cols*cw;y=cell//cols*ch;r=ref.crop((x,y,x+cw,y+ch));m=mask(r)
     if not m.getbbox():continue
     base=max(score(m,b) for i,s,im,b in candidates if not s)
     def rank(c):return score(m,c[3])
     best=max(map(rank,candidates)); ties=[c for c in candidates if rank(c)==best]
     def mae(c):
      pairs=[(u,v) for u,v in zip(r.getdata(),c[2].getdata()) if u[3] and v[3]]
      return sum(sum(abs(u[j]-v[j]) for j in range(3)) for u,v in pairs)/(3*len(pairs)) if pairs else 255
     i,s,im,b=min(ties,key=lambda c:(mae(c),len(c[1])))
     w.writerow([key,str(folder.relative_to(a.exported)),cell,f'{base:.4f}',f'{best:.4f}',i,','.join(map(str,s)),f'{mae((i,s,im,b)):.2f}'])
if __name__=='__main__':main()
