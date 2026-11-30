#!/usr/bin/env python3
import sys,csv
from pathlib import Path
from PIL import Image,ImageDraw
root,out=map(Path,sys.argv[1:3]); out.mkdir(parents=True,exist_ok=True)
with (out/'indices.tsv').open('w') as f:
 w=csv.writer(f,delimiter='\t');w.writerow(['monster','frame','visible','index_0','index_255','other'])
 for d in sorted(root.glob('*/*/diagnostic')):
  name=str(d.parent.relative_to(root)); frames=sorted(d.glob('mask-*.png'),key=lambda p:int(p.stem.split('-')[1])); frames=[p for p in frames if int(p.stem.split('-')[1])<16]
  sheet=Image.new('RGB',(4*150, len(frames)*100),'#ddd'); draw=ImageDraw.Draw(sheet)
  for y,p in enumerate(frames):
   n=int(p.stem.split('-')[1]); mask=Image.open(p).convert('RGBA'); counts=mask.getcolors(mask.width*mask.height); c={k:v for v,k in counts}; zero=c.get((0,255,0,255),0); special=c.get((255,0,0,255),0); other=c.get((0,0,255,255),0);w.writerow([name,n,zero+special+other,zero,special,other]);
   for x,(label,path) in enumerate([('Current',d.parent/f'frame-{n}.png'),('Raw mapped',d/f'raw-{n}.png'),('Mask',p)]):
    im=Image.open(path).convert('RGBA');im.thumbnail((145,78));sheet.paste(im,(x*150+(150-im.width)//2,y*100+18),im);draw.text((x*150+3,y*100+2),f'{n}: {label}',fill='black')
   draw.text((453,y*100+10),f'255: {special}\n0: {zero}\nOther: {other}',fill='black')
  sheet.save(out/(name.replace('/','-')+'.png'))
